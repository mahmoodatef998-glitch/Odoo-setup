from collections import defaultdict

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError
from odoo.osv import expression
from odoo.tools import float_compare

from .serial_search import serial_domain
from .stock_move import part_role
from .x4u_job_order_event import SINGLE_EVENTS
from .x4u_job_order_serials import free_lots

JOB_STATES = [
    ("waiting_parts", "Waiting Parts"),
    ("parts_ready", "Parts Ready"),
    ("material_delivered", "Material Delivered"),
    ("finished", "Finished"),
    ("delivered", "Delivered"),
    ("cancelled", "Cancelled"),
]
CLOSED_STATES = ("delivered", "cancelled")

# Stage: (key, label, start events (latest wins), end event) — spec §7.2 and v0.4 (no QC).
STAGES = [
    ("purchasing", "Purchasing", ("material_request",), "rfq_created"),
    ("approval", "Approval", ("rfq_created",), "po_approved"),
    ("supplier", "Supplier delivery", ("po_approved", "po_sent"), "parts_ready"),
    ("warehouse", "Warehouse issue", ("parts_ready",), "material_delivered"),
    ("assembly", "Production", ("material_delivered",), "finished"),
    ("dispatch", "Dispatch", ("finished",), "delivered"),
]
STAGE_KEYS = [stage[0] for stage in STAGES]
PART_ROLES = ("engine", "alternator", "body", "ckd")
# Spec v0.9 C3: a CKD takes the place of these two parts.
CKD_REPLACES = ("engine", "alternator")
# Spec v0.5 A3: the margin counts P&L accounts only. With Anglo-Saxon, Odoo also puts the analytic
# on the cost of sales' balance-sheet side (Goods Delivered Not Invoiced), which would cancel it.
PROFIT_DOMAIN = [("general_account_id.internal_group", "in", ("income", "expense"))]
# Spec v0.12 J3: the serials chosen for a generator on the Serial tab of its Job Order, until its parts
# are delivered; then what was delivered (and changed at Finish).
SERIAL_FIELDS = {
    "x4u_engine_lot_id": ("engine", "ckd"),
    "x4u_body_lot_id": ("body",),
    "x4u_alternator_id": ("alternator",),
}
OPEN_STATES = ("waiting_parts", "parts_ready")


class MrpProduction(models.Model):
    _inherit = "mrp.production"

    x4u_is_job_order = fields.Boolean(
        string="Is Job Order", compute="_compute_x4u_is_job_order", store=True, index=True
    )
    # Spec v0.12 J1 / J2: the order's Job Order (MO020) this generator (MO020/1) belongs to.
    x4u_job_id = fields.Many2one("x4u.job.order", string="Job Order", readonly=True, index="btree_not_null", ondelete="restrict")
    x4u_engine_lot_id = fields.Many2one(
        "stock.lot", string="Engine / CKD Serial", copy=False, tracking=True,
        domain="[('id', 'in', x4u_engine_lot_ids)]",
    )
    x4u_alternator_id = fields.Many2one(
        "x4u.alternator.serial", string="Alternator Serial", copy=False, tracking=True,
        domain="[('id', 'in', x4u_alternator_ids)]",
    )
    x4u_body_lot_id = fields.Many2one(
        "stock.lot", string="Canopy Serial", copy=False, tracking=True, domain="[('id', 'in', x4u_body_lot_ids)]"
    )
    x4u_engine_lot_ids = fields.Many2many("stock.lot", compute="_compute_x4u_serial_choices")
    x4u_alternator_ids = fields.Many2many("x4u.alternator.serial", compute="_compute_x4u_serial_choices")
    x4u_body_lot_ids = fields.Many2many("stock.lot", compute="_compute_x4u_serial_choices")
    x4u_serials_editable = fields.Boolean(compute="_compute_x4u_serial_choices")
    x4u_generator_serial = fields.Char(related="lot_producing_id.name", string="Generator Serial")
    # Spec v0.5 A1: the Job Order's own analytic account, so its revenue, cost of sales and
    # direct costs give its margin (x4u_account spec §15).
    x4u_analytic_account_id = fields.Many2one(
        "account.analytic.account", string="Job Analytic Account", copy=False, readonly=True, index="btree_not_null"
    )
    x4u_currency_id = fields.Many2one(related="company_id.currency_id", string="Company Currency")
    x4u_job_margin = fields.Monetary(
        string="Job Margin", currency_field="x4u_currency_id", compute="_compute_x4u_job_margin",
        help="Revenue less cost of sales and direct costs posted on this Job Order's analytic account.",
    )
    x4u_job_state = fields.Selection(
        JOB_STATES,
        string="Job Status",
        copy=False,
        index=True,
        tracking=True,
        readonly=True,
        group_expand="_read_group_x4u_job_state",
    )
    x4u_event_ids = fields.One2many("x4u.job.order.event", "production_id", string="Timeline")
    x4u_sale_order_id = fields.Many2one(
        "sale.order", string="Sales Order", compute="_compute_x4u_sale_order", store=True, index=True
    )
    x4u_customer_id = fields.Many2one(
        related="x4u_sale_order_id.partner_id", string="Customer", store=True, index=True
    )
    x4u_generator_id = fields.Many2one(related="lot_producing_id.x4u_generator_id", string="Generator Card")
    x4u_request_count = fields.Integer(compute="_compute_x4u_documents", string="Material Requests")
    x4u_engine_status = fields.Char(compute="_compute_x4u_parts", string="Engine")
    x4u_alternator_status = fields.Char(compute="_compute_x4u_parts", string="Alternator")
    x4u_body_status = fields.Char(compute="_compute_x4u_parts", string="Body")
    x4u_ckd_status = fields.Char(compute="_compute_x4u_parts", string="CKD")
    # Spec v0.9 C3: a CKD (engine + alternator on one serial) instead of the engine and the alternator.
    x4u_uses_ckd = fields.Boolean(compute="_compute_x4u_switch", string="Uses CKD")
    x4u_can_switch_parts = fields.Boolean(compute="_compute_x4u_switch")
    # Spec v0.11 D1: the other generators of the same order waiting for their parts.
    x4u_order_open_jobs = fields.Integer(compute="_compute_x4u_order_open_jobs")
    # Spec v0.10 S1: one search box finds the Job Order by any serial of it or of its parts.
    x4u_serial_search = fields.Char(
        string="Serial", compute="_compute_x4u_serial_search", search="_search_x4u_serial",
        help="The generator's serial, or the serial of the engine, CKD, body or alternator delivered for it.",
    )
    x4u_alternator_serial_ids = fields.One2many("x4u.alternator.serial", "production_id", string="Alternator Serials")
    # Found by the customer's PO (the LPO of its sales order) and by the purchase order of its parts
    # (the user, 2026-11-19).
    x4u_customer_po = fields.Char(related="x4u_sale_order_id.client_order_ref", string="Customer PO")
    x4u_purchase_search = fields.Char(
        string="Purchase Order", compute="_compute_x4u_serial_search", search="_search_x4u_purchase",
        help="The purchase order that buys a part of this generator.",
    )
    # Spec v0.9 P1: the PI numbers of the sales order, to find the Job Order by them.
    x4u_proforma_names = fields.Char(
        string="PI", compute="_compute_x4u_proforma_names", store=True, index="trigram",
        help="The proforma invoices (PI) of the sales order, one per payment received.",
    )
    x4u_days_purchasing = fields.Float(compute="_compute_x4u_durations", store=True, aggregator="avg", string="Purchasing (days)")
    x4u_days_approval = fields.Float(compute="_compute_x4u_durations", store=True, aggregator="avg", string="Approval (days)")
    x4u_days_supplier = fields.Float(compute="_compute_x4u_durations", store=True, aggregator="avg", string="Supplier delivery (days)")
    x4u_days_warehouse = fields.Float(compute="_compute_x4u_durations", store=True, aggregator="avg", string="Warehouse issue (days)")
    x4u_days_assembly = fields.Float(compute="_compute_x4u_durations", store=True, aggregator="avg", string="Production (days)")
    x4u_days_dispatch = fields.Float(compute="_compute_x4u_durations", store=True, aggregator="avg", string="Dispatch (days)")
    x4u_days_total = fields.Float(compute="_compute_x4u_durations", store=True, aggregator="avg", string="Total (days)")
    x4u_delay_stage = fields.Selection(
        [(key, label) for key, label, _starts, _end in STAGES],
        string="Delay At",
        compute="_compute_x4u_durations",
        store=True,
        index=True,
    )
    x4u_delay_days = fields.Float(compute="_compute_x4u_durations", store=True, string="Delay (days)")
    x4u_material_flag = fields.Selection(
        [("missing", "Missing Parts"), ("ready", "Materials Ready")],
        string="Materials",
        compute="_compute_x4u_material_flag",
        store=True,
        index=True,
        help="Red: WH/Stock is short of a part this Job Order still needs. Green: every part is in "
        "stock or delivered. Other Job Orders are not counted: the first one delivered takes the parts.",
    )

    # ------------------------------------------------------------------
    # The serials of the Serial tab (spec v0.12 J3)
    # ------------------------------------------------------------------
    def _x4u_part_moves(self, roles):
        """The raw move of the part and its Pick Components move still to do."""
        self.ensure_one()
        raw = self.move_raw_ids.filtered(lambda m: m.state != "cancel" and m.x4u_role in roles)[:1]
        pick = raw.move_orig_ids.filtered(lambda m: m.state not in ("done", "cancel"))[:1]
        return raw, pick

    def _x4u_free_serials(self, field):
        """What can be chosen for this generator: in WH/Stock and not chosen for another one."""
        self.ensure_one()
        raw, pick = self._x4u_part_moves(SERIAL_FIELDS[field])
        others = self.sudo().search(
            [("id", "!=", self._origin.id or 0), (field, "!=", False), ("x4u_job_state", "in", OPEN_STATES)]
        ).mapped(field)
        if field == "x4u_alternator_id":
            if not raw:
                return self.env["x4u.alternator.serial"]
            serials = self.env["x4u.alternator.serial"].sudo().search(
                [("product_id", "=", raw.product_id.id), ("state", "=", "in_stock")]
            )
            return serials - others
        if not pick or pick.has_tracking != "serial":
            return self.env["stock.lot"]
        return free_lots(self.env, pick) - others

    @api.depends("x4u_job_state", "move_raw_ids.state", "move_raw_ids.product_id", "move_raw_ids.move_orig_ids.state")
    @api.depends_context("uid")
    def _compute_x4u_serial_choices(self):
        for production in self:
            editable = production.x4u_is_job_order and production.x4u_job_state in OPEN_STATES
            # The Operation Manager or the General Manager chooses them; the others see them.
            production.x4u_serials_editable = editable and self.env.user.has_group("mrp.group_mrp_user")
            for field in SERIAL_FIELDS:
                choices = production._x4u_free_serials(field) if editable else production[field].browse()
                production[field + "s" if field != "x4u_alternator_id" else "x4u_alternator_ids"] = choices | production[field]

    def _x4u_check_serials(self, vals):
        """J3: chosen until the parts are delivered, from what is free in stock, for one generator."""
        for production in self:
            if not production.x4u_is_job_order or production.x4u_job_state not in OPEN_STATES:
                raise UserError(
                    _("%s: its parts are delivered, a serial changes at Finish Job Order.", production.name)
                )
            for field in SERIAL_FIELDS.keys() & vals.keys():
                value = production[field].browse(vals[field])
                if value and value not in production._x4u_free_serials(field):
                    raise UserError(
                        _(
                            "%(serial)s can't go in %(job)s: it is not in stock, not this part, or chosen for another generator.",
                            serial=value.name,
                            job=production.name,
                        )
                    )

    def write(self, vals):
        if SERIAL_FIELDS.keys() & vals.keys() and not self.env.context.get("x4u_serial_sync"):
            self._x4u_check_serials(vals)
        if "move_raw_ids" not in vals:
            return super().write(vals)
        # Spec v0.16 K1: a part added by hand on the Components tab of an open Job Order is requested
        # like the parts of the bill of materials (only what the stock does not cover, F3).
        jobs = self.filtered(lambda p: p.x4u_is_job_order and p.x4u_job_state in OPEN_STATES)
        before = {production: production.move_raw_ids for production in jobs}
        res = super().write(vals)
        for production in jobs:
            added = (production.move_raw_ids - before[production]).filtered(lambda m: m.state != "cancel")
            if added:
                production.sudo().message_post(
                    body=_("Part added: %s.", ", ".join(added.product_id.mapped("display_name")))
                )
            production.sudo()._x4u_after_parts_change(added)
        return res

    def _get_product_catalog_domain(self):
        # Spec v0.16 K3: the Catalog of the Components tab offers parts, not generators.
        return expression.AND([super()._get_product_catalog_domain(), [("x4u_is_generator", "=", False)]])

    def x4u_set_serials(self, **values):
        """What was delivered or fitted, written by the system (no J3 check)."""
        self.with_context(x4u_serial_sync=True).sudo().write(values)

    def action_x4u_open(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "res_model": self._name, "res_id": self.id, "view_mode": "form"}

    def action_x4u_open_job(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "res_model": "x4u.job.order", "res_id": self.x4u_job_id.id, "view_mode": "form"}

    @api.model
    def _read_group_x4u_job_state(self, values, domain):
        return [key for key, _label in JOB_STATES if key != "cancelled"]

    @api.depends("x4u_job_state")
    def _compute_x4u_material_flag(self):
        """The flag on every Job Order (spec v0.4 V2), until the generator is made. It follows the
        state, which follows the stock (spec v0.8 F4)."""
        flags = {"waiting_parts": "missing", "parts_ready": "ready", "material_delivered": "ready"}
        for production in self:
            production.x4u_material_flag = flags.get(production.x4u_job_state, False)

    @api.depends("product_id.x4u_is_generator")
    def _compute_x4u_is_job_order(self):
        for production in self:
            production.x4u_is_job_order = production.product_id.x4u_is_generator

    @api.depends("sale_line_id.order_id", "procurement_group_id.sale_id")
    def _compute_x4u_sale_order(self):
        # sale_line_id is there from creation; the group's sale only after confirmation.
        for production in self:
            production.x4u_sale_order_id = production.sale_line_id.order_id or production.procurement_group_id.sale_id

    def _compute_x4u_serial_search(self):
        self.x4u_serial_search = self.x4u_purchase_search = False

    def _search_x4u_purchase(self, operator, value):
        return serial_domain(self._x4u_ids_by_purchase, operator, value)

    @api.model
    def _x4u_ids_by_purchase(self, operator, value):
        """The generators whose parts the purchase orders of that number buy (before or after the receipt)."""
        lines = self.env["purchase.order.line"].sudo().search([("order_id.name", operator, value)])
        moves = lines.move_dest_ids | lines.move_ids.move_dest_ids
        return self.sudo()._x4u_from_moves(moves).ids

    def _search_x4u_serial(self, operator, value):
        return serial_domain(self._x4u_ids_by_serial, operator, value)

    @api.model
    def _x4u_ids_by_serial(self, operator, value):
        """Read with sudo: Sales and Purchasing look Job Orders up without stock rights."""
        lots = self.env["stock.lot"].sudo().search([("name", operator, value)])
        productions = self.sudo().search([("lot_producing_id", "in", lots.ids)])
        moves = self.env["stock.move.line"].sudo().search([("lot_id", "in", lots.ids)]).move_id
        productions |= moves.raw_material_production_id | moves.move_dest_ids.raw_material_production_id
        productions |= self.env["x4u.alternator.serial"].sudo().search([("name", operator, value)]).production_id
        return productions.ids

    @api.depends("x4u_sale_order_id.x4u_proforma_ids.name", "x4u_sale_order_id.x4u_proforma_ids.state")
    def _compute_x4u_proforma_names(self):
        for production in self:
            proformas = production.x4u_sale_order_id.sudo().x4u_proforma_ids.filtered(lambda pi: pi.state != "cancel")
            production.x4u_proforma_names = ", ".join(proformas.sorted("id").mapped("name")) or False

    @api.depends("x4u_job_state", "move_raw_ids.state", "move_raw_ids.product_id", "move_raw_ids.move_orig_ids.state")
    def _compute_x4u_switch(self):
        for production in self:
            raw = production.move_raw_ids.filtered(lambda m: m.state != "cancel")
            production.x4u_uses_ckd = any(move.x4u_role == "ckd" for move in raw)
            production.x4u_can_switch_parts = bool(
                production.x4u_is_job_order
                and production.x4u_job_state in ("waiting_parts", "parts_ready")
                and not production._x4u_switch_blocked()
            )

    def _x4u_switch_moves(self):
        """The raw moves Use CKD / Use Engine + Alternator replaces, and their Pick Components."""
        self.ensure_one()
        roles = ("ckd",) if self.x4u_uses_ckd else CKD_REPLACES
        raw = self.move_raw_ids.filtered(lambda m: m.state != "cancel" and m.x4u_role in roles)
        return raw, raw.move_orig_ids.filtered(lambda m: m.state != "cancel")

    def _x4u_switch_blocked(self):
        """Nothing of the parts to replace is delivered to the factory yet (spec v0.9 C3)."""
        raw, picks = self._x4u_switch_moves()
        return any(move.state == "done" or move.picked or move.quantity for move in raw | picks)

    def _compute_x4u_documents(self):
        for production in self:
            production.x4u_request_count = len(production._x4u_purchase_requests())

    @api.depends("move_raw_ids.state")
    def _compute_x4u_parts(self):
        labels = dict(self.env["stock.move"]._fields["x4u_part_status"]._description_selection(self.env))
        for production in self:
            for role in PART_ROLES:
                move = production.move_raw_ids.filtered(lambda m, r=role: m.x4u_role == r)[:1]
                text = False
                if move:
                    text = labels.get(move.x4u_part_status) or ""
                    if move.x4u_purchase_id:
                        text = "%s · %s" % (move.x4u_purchase_id.sudo().name, text)
                        if move.x4u_part_status in ("rfq", "ordered") and move.x4u_expected_date:
                            text += " · %s" % move.x4u_expected_date.strftime("%d/%m")
                production["x4u_%s_status" % role] = text

    @api.depends("x4u_event_ids.date", "x4u_event_ids.event_type", "x4u_job_state")
    def _compute_x4u_durations(self):
        params = self.env["ir.config_parameter"].sudo()
        targets = {key: float(params.get_param("x4u_job_order.target_%s_days" % key) or 0.0) for key in STAGE_KEYS}
        now = fields.Datetime.now()
        for production in self:
            events = production.x4u_event_ids
            dates = {}
            for event in events:
                dates.setdefault(event.event_type, []).append(event.date)

            def first(types):
                found = [d for t in types for d in dates.get(t, [])]
                return min(found) if found else None

            def last(types):
                found = [d for t in types for d in dates.get(t, [])]
                return max(found) if found else None

            delay_stage, delay_days = False, 0.0
            closed = production.x4u_job_state in CLOSED_STATES
            for index, (key, _label, starts, end) in enumerate(STAGES):
                start = last(starts)
                finish = (first if end in SINGLE_EVENTS else last)((end,))
                done = bool(start and finish and finish >= start)
                production["x4u_days_" + key] = round((finish - start).total_seconds() / 86400, 2) if done else 0.0
                if delay_stage or not targets[key] or not start:
                    continue
                if done:
                    elapsed = (finish - start).total_seconds() / 86400
                else:
                    later_started = any(last(stage[2]) for stage in STAGES[index + 1:])
                    if closed or later_started:
                        continue
                    elapsed = (now - start).total_seconds() / 86400
                if elapsed > targets[key]:
                    delay_stage, delay_days = key, round(elapsed - targets[key], 1)
            opened = first(("order_opened", "job_order_created"))
            delivered = first(("delivered",))
            production.x4u_days_total = (
                round((delivered - opened).total_seconds() / 86400, 2) if opened and delivered else 0.0
            )
            production.x4u_delay_stage = delay_stage
            production.x4u_delay_days = delay_days

    # ------------------------------------------------------------------
    # Links to the documents of the Job Order
    # ------------------------------------------------------------------
    def _x4u_component_moves(self):
        """Moves that bring each part to the factory (Pick Components), or the raw moves."""
        pick_moves = self.move_raw_ids.move_orig_ids.filtered(lambda m: m.state != "cancel")
        return pick_moves or self.move_raw_ids

    def _x4u_purchase_requests(self):
        lines = self.env["purchase.request.line"].sudo().search(
            [("move_dest_ids", "in", self._x4u_component_moves().ids)]
        )
        return lines.request_id

    @api.model
    def _x4u_from_moves(self, moves):
        """Job Orders that the given moves feed, following the move chain."""
        productions = self.browse()
        for _depth in range(3):
            if not moves:
                break
            productions |= moves.raw_material_production_id
            moves = moves.move_dest_ids
        return productions.filtered("x4u_is_job_order")

    # ------------------------------------------------------------------
    # Timeline
    # ------------------------------------------------------------------
    def _x4u_log(self, event_type, document=None, detail=None, date=None):
        """Record one step of the Job Order (idempotent per step / document)."""
        Event = self.env["x4u.job.order.event"].sudo()
        for production in self.filtered("x4u_is_job_order"):
            existing = production.sudo().x4u_event_ids.filtered(lambda e: e.event_type == event_type)
            if event_type in SINGLE_EVENTS and existing:
                continue
            if document and existing.filtered(lambda e: e.document == document and e.detail == (detail or False)):
                continue
            Event.create(
                {
                    "production_id": production.id,
                    "event_type": event_type,
                    "date": date or fields.Datetime.now(),
                    "user_id": self.env.user.id,
                    "document": "%s,%s" % (document._name, document.id) if document else False,
                    "detail": detail or False,
                }
            )

    def _x4u_notify(self, role, summary):
        """Activity for the person in charge of this step (Settings › 4U Job Orders)."""
        user_id = int(self.env["ir.config_parameter"].sudo().get_param("x4u_job_order.%s_user_id" % role) or 0)
        if user_id:
            for production in self:
                production.sudo().activity_schedule("mail.mail_activity_data_todo", user_id=user_id, summary=summary)

    def _x4u_set_state(self, state):
        self.filtered("x4u_is_job_order").sudo().write({"x4u_job_state": state})

    def _x4u_parts_in_stock(self):
        """Spec v0.8 F4: WH/Stock holds every part this Job Order still has to get. Nothing is
        reserved, and the other Job Orders are not counted: the first one delivered takes them."""
        self.ensure_one()
        needed = defaultdict(float)
        for move in self._x4u_pick_components().move_ids.filtered(lambda m: m.state not in ("done", "cancel")):
            needed[move.product_id, move.location_id] += move.product_uom._compute_quantity(
                move.product_uom_qty - move.quantity, move.product_id.uom_id
            )
        if not needed:
            return False
        return all(
            float_compare(product.sudo().with_context(location=location.id).free_qty, qty, precision_rounding=product.uom_id.rounding)
            >= 0
            for (product, location), qty in needed.items()
        )

    def _x4u_refresh_parts(self):
        """Waiting Parts / Parts Ready follow the stock both ways (spec v0.8 F4). No to-do for the
        Storekeeper: you choose which Job Order gets the parts."""
        for production in self.filtered(lambda p: p.x4u_job_state in ("waiting_parts", "parts_ready")):
            ready = production._x4u_parts_in_stock()
            if ready and production.x4u_job_state == "waiting_parts":
                production._x4u_set_state("parts_ready")
                production._x4u_log("parts_ready")
            elif not ready and production.x4u_job_state == "parts_ready":
                production._x4u_set_state("waiting_parts")

    @api.model
    def _x4u_refresh_parts_for(self, products):
        """The open Job Orders that need these parts, after stock came in or went out."""
        if products:
            self.sudo().search(
                [
                    ("x4u_is_job_order", "=", True),
                    ("x4u_job_state", "in", ("waiting_parts", "parts_ready")),
                    ("move_raw_ids.product_id", "in", products.ids),
                ]
            )._x4u_refresh_parts()

    # ------------------------------------------------------------------
    # Serial and generator card
    # ------------------------------------------------------------------
    def _x4u_assign_serial(self):
        """The generator serial is the Job Order number (spec §6 S1)."""
        for production in self:
            if production.product_id.tracking != "serial" or production.lot_producing_id:
                continue
            production.lot_producing_id = self.env["stock.lot"].create(
                {
                    "name": production.name,
                    "product_id": production.product_id.id,
                    "company_id": production.company_id.id,
                }
            )

    def _prepare_stock_lot_values(self):
        """Odoo names the serial of a backorder (MO005-002) after the last serial + 1,
        which is the next Job Order's number (MO006). Keep the Job Order number."""
        if self.x4u_is_job_order:
            self.ensure_one()
            return {"product_id": self.product_id.id, "name": self.name}
        return super()._prepare_stock_lot_values()

    def action_generate_serial(self):
        res = super().action_generate_serial()
        self.filtered("x4u_is_job_order")._x4u_fill_generator_card()
        return res

    def _x4u_fill_generator_card(self):
        """Card gets the sale, the customer and the chosen variant (spec §6 S2)."""
        enclosure_attr = self.env.ref("x4u_setup_base.attr_enclosure", raise_if_not_found=False)
        alternator_attr = self.env.ref("x4u_setup_base.attr_alternator", raise_if_not_found=False)
        for production in self:
            card = production.lot_producing_id.sudo().x4u_generator_id
            if not card:
                continue
            vals = {}
            sale = production.x4u_sale_order_id
            if sale:
                vals.update(sale_order_id=sale.id, customer_id=sale.partner_id.commercial_partner_id.id)
            for ptav in production.product_id.product_template_attribute_value_ids:
                value = ptav.product_attribute_value_id
                if value.attribute_id == enclosure_attr:
                    vals["x4u_enclosure"] = value.name
                elif value.attribute_id == alternator_attr:
                    brand = self.env["x4u.generator.brand"].sudo().search([("name", "=ilike", value.name)], limit=1)
                    if brand:
                        vals["alternator_brand_id"] = brand.id
            alternator = production.move_raw_ids.filtered(lambda m: m.x4u_role == "alternator")[:1].product_id
            if alternator:
                vals["alternator_model"] = alternator.default_code or alternator.name
            if vals:
                card.write(vals)

    # ------------------------------------------------------------------
    # Workflow hooks
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        """Spec v0.12 J1 / J2: a generator goes in the Job Order of its sales order and takes its
        number: MO020/1, MO020/2. One opened by hand gets a Job Order of its own."""
        Job = self.env["x4u.job.order"].sudo()
        counters = {}
        for vals in vals_list:
            product = self.env["product.product"].browse(vals.get("product_id"))
            if not product.x4u_is_generator or (vals.get("name") and vals["name"] != _("New")):
                continue
            if not vals.get("x4u_job_id"):
                company_id = vals.get("company_id") or self.env.company.id
                picking_type = self.env["stock.picking.type"].browse(
                    vals.get("picking_type_id") or self._get_default_picking_type_id(company_id)
                )
                vals["x4u_job_id"] = Job.create({"name": Job._x4u_next_name(picking_type), "company_id": company_id}).id
            job = Job.browse(vals["x4u_job_id"])
            if job.id not in counters:
                counters[job.id] = len(job.with_context(active_test=False).production_ids)
            counters[job.id] += 1
            vals["name"] = "%s/%s" % (job.name, counters[job.id])
        productions = super().create(vals_list)
        for production in productions.filtered("x4u_is_job_order"):
            production._x4u_log("job_order_created", document=production)
        productions._x4u_job_analytic()
        return productions

    # ------------------------------------------------------------------
    # Profitability (spec v0.5 A1-A4)
    # ------------------------------------------------------------------
    def _x4u_job_analytic(self, backfill=False):
        """Each Job Order gets its analytic account (code = its number, name = the customer), and the
        sales line it comes from carries it: the invoice line, and with Anglo-Saxon the cost of sales
        line, get it from there. A backorder keeps its Job Order's number, so it keeps the account."""
        jobs = self.filtered(lambda p: p.x4u_is_job_order and p.state != "cancel")
        if not jobs:
            return
        plan = self.env.ref("x4u_job_order.analytic_plan_job_orders", raise_if_not_found=False)
        if not plan:
            return
        Account = self.env["account.analytic.account"].sudo()
        for production in jobs.sudo():
            partner = production.x4u_customer_id.commercial_partner_id
            account = production.x4u_analytic_account_id
            if not account and production.x4u_job_id:
                # Spec v0.12 J7: one account for the order's Job Order.
                account = production.x4u_job_id._x4u_analytic()
                production.x4u_analytic_account_id = account
            if not account:
                account = Account.search(
                    [("plan_id", "=", plan.id), ("code", "=", production.name),
                     ("company_id", "in", (production.company_id.id, False))],
                    limit=1,
                ) or Account.create(
                    {
                        "name": partner.name or production.product_id.display_name,
                        "code": production.name,
                        "plan_id": plan.id,
                        "company_id": production.company_id.id,
                        "partner_id": partner.id,
                    }
                )
                production.x4u_analytic_account_id = account
            if partner and not account.partner_id:
                account.write({"partner_id": partner.id, "name": partner.name})
        lines = self.env["sale.order.line"]
        for production in jobs:
            lines |= production._x4u_sale_line()
        lines._x4u_set_job_distribution(plan, backfill=backfill)

    def _x4u_sale_line(self):
        """The sales line this Job Order makes the generator for. Odoo fills `sale_line_id` only on
        some MOs; a make-to-order MO is found from its generator's move to the customer."""
        self.ensure_one()
        if self.sale_line_id:
            return self.sale_line_id
        moves = self.move_finished_ids.filtered(lambda move: move.product_id == self.product_id)
        for _depth in range(4):
            moves = moves.move_dest_ids
            if not moves:
                break
            if moves.sale_line_id:
                return moves.sale_line_id[:1]
        return self.x4u_sale_order_id.order_line.filtered(
            lambda line: line.product_id == self.product_id and not line.display_type
        )[:1]

    def _compute_x4u_job_margin(self):
        accounts = self.x4u_analytic_account_id
        margins = {}
        if accounts:
            for account, amount in self.env["account.analytic.line"].sudo()._read_group(
                [("account_id", "in", accounts.ids), *PROFIT_DOMAIN], ["account_id"], ["amount:sum"]
            ):
                margins[account.id] = amount
        for production in self:
            production.x4u_job_margin = margins.get(production.x4u_analytic_account_id.id, 0.0)

    def action_x4u_open_profitability(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("x4u_job_order.action_x4u_job_profitability")
        action["domain"] = [("account_id", "=", self.x4u_analytic_account_id.id), *PROFIT_DOMAIN]
        action["display_name"] = _("Profitability of %s", self.name)
        return action

    def action_confirm(self):
        res = super().action_confirm()
        for production in self.filtered(lambda p: p.x4u_is_job_order and p.state not in ("draft", "cancel")):
            production._x4u_assign_serial()
            production._x4u_fill_generator_card()
            if not production.x4u_job_state:
                production._x4u_set_state("waiting_parts")
            requests = production._x4u_purchase_requests()
            # The only approval is the GM's on the purchase order (spec §5 P6).
            requests.filtered(lambda r: r.state in ("draft", "to_approve")).sudo().button_approved()
            for request in requests:
                production._x4u_log("material_request", document=request, date=request.create_date)
            if requests:
                production._x4u_notify("purchase", _("Order the material for %s", production.name))
            production._x4u_refresh_parts()
        return res

    def pre_button_mark_done(self):
        res = super().pre_button_mark_done()
        # Odoo has set the quantities to consume by now; check before any backorder wizard.
        self._x4u_check_parts_in_factory()
        return res

    def _x4u_check_parts_in_factory(self):
        """A Job Order is produced only from parts that are in the factory: the
        Storekeeper delivers them first with Pick Components. Added 2026-10-27, after a
        test consumed parts that were never delivered and left WH/Pre-Production negative."""
        jobs = self.filtered("x4u_is_job_order")
        needed = defaultdict(float)
        for move in jobs.move_raw_ids:
            if move.state in ("done", "cancel") or not move.product_id.is_storable:
                continue
            qty = max(move.quantity, move.should_consume_qty)
            needed[move.product_id, move.location_id] += move.product_uom._compute_quantity(qty, move.product_id.uom_id)
        missing = []
        for (product, location), qty in needed.items():
            there = product.sudo().with_context(location=location.id).qty_available
            if float_compare(qty, there, precision_rounding=product.uom_id.rounding) > 0:
                missing.append(
                    _(
                        "- %(part)s: %(needed)s needed, %(there)s in %(location)s",
                        part=product.display_name,
                        needed="%g %s" % (qty, product.uom_id.name),
                        there="%g" % there,
                        location=location.display_name,
                    )
                )
        if not missing:
            return
        message = _(
            "%(jobs)s can't be produced yet: its parts are not in the factory.\n%(parts)s",
            jobs=", ".join(jobs.mapped("name")),
            parts="\n".join(missing),
        )
        if jobs._x4u_pick_components():
            message += "\n" + _("The Storekeeper delivers them first with Deliver Materials on the Job Order.")
        raise UserError(message)

    def _x4u_pick_components(self):
        """Pick Components transfers of these Job Orders that are not done yet. Searched,
        not read from picking_ids: a partial delivery makes a backorder in the same call."""
        if not self.procurement_group_id:
            return self.env["stock.picking"]
        return self.env["stock.picking"].search(
            [
                ("group_id", "in", self.procurement_group_id.ids),
                ("picking_type_id", "in", self.picking_type_id.warehouse_id.pbm_type_id.ids),
                ("state", "not in", ("done", "cancel")),
            ]
        )

    def button_mark_done(self):
        res = super().button_mark_done()
        finished = self.filtered(lambda p: p.x4u_is_job_order and p.state == "done")
        for production in finished:
            production._x4u_set_state("finished")
            production._x4u_log("finished", document=production, date=production.date_finished)
        finished._x4u_card_parts()
        finished._x4u_ask_final_invoice()
        # Spec v0.14 H5: the order's figures, now that this generator has its value.
        finished.x4u_job_id._x4u_refresh_profitability()
        return res

    def _x4u_card_parts(self, moves=None):
        """Spec v0.8 N5: the generator card links the engine fitted in it, or the CKD (its serial is
        the engine's, v0.9 C6), and the body (v0.10 B3), by their serials. At Deliver Materials for a
        Job Order of one generator (the Pick Components moves just done); when it is made, from what
        it consumed."""
        for production in self:
            card = production.lot_producing_id.sudo().x4u_generator_id
            if not card:
                continue
            source = moves if moves is not None else production.move_raw_ids.filtered(lambda m: m.state == "done")
            vals = {}
            engine = source.filtered(lambda m: m.x4u_role in ("engine", "ckd")).move_line_ids.lot_id
            if len(engine) == 1:
                vals.update(x4u_engine_lot_id=engine.id, engine_serial=engine.name)
                production.x4u_set_serials(x4u_engine_lot_id=engine.id)
                production._x4u_serial_from_engine(engine)
            body = source.filtered(lambda m: m.x4u_role == "body").move_line_ids.lot_id
            if len(body) == 1:
                vals.update(x4u_body_lot_id=body.id, x4u_body_serial=body.name)
                production.x4u_set_serials(x4u_body_lot_id=body.id)
            if vals:
                card.write(vals)

    def _x4u_serial_from_engine(self, engine):
        """Spec v0.12 J9: the generator's serial is its engine's (a CKD has the engine's serial).
        Another generator of the same model that still wears it (serials swapped at Finish) takes
        its own Job Order number back until its own engine is known."""
        self.ensure_one()
        lot = self.lot_producing_id.sudo()
        if not lot or not engine or lot.name == engine.name:
            return
        Lot = self.env["stock.lot"].sudo()
        for other in Lot.search([("product_id", "=", lot.product_id.id), ("name", "=", engine.name), ("id", "!=", lot.id)]):
            holder = self.sudo().search([("lot_producing_id", "=", other.id)], limit=1)
            if not holder or holder.state in ("done", "cancel"):
                raise UserError(_("Generator serial %s is already used by another generator.", engine.name))
            other.name = holder.name
        lot.name = engine.name

    def _x4u_ask_final_invoice(self):
        """x4u_sale spec §6 S10: every generator of an order paid before delivery is ready,
        so the Accountant issues the tax invoice and collects the balance."""
        orders = self.sudo().x4u_sale_order_id.filtered(
            lambda o: o.x4u_pay_before_delivery and not o.x4u_final_invoice_paid
        )
        for order in orders:
            jobs = self.sudo().search(
                [("x4u_sale_order_id", "=", order.id), ("x4u_is_job_order", "=", True), ("x4u_job_state", "!=", "cancelled")]
            )
            if jobs and all(job.x4u_job_state in ("finished", "delivered") for job in jobs):
                order._x4u_notify_accountant(
                    _("Generator ready: issue the tax invoice of %s and collect the balance before delivery", order.name)
                )

    def _cal_price(self, consumed_moves):
        """Generator value = what its parts cost + the overhead rate (spec v0.4 V5).

        Odoo adds the extra unit cost to the parts consumed, for FIFO / AVCO products.
        """
        for production in self.filtered("x4u_is_job_order"):
            finished = production.move_finished_ids.filtered(
                lambda m, p=production: m.product_id == p.product_id and m.state not in ("done", "cancel") and m.quantity > 0
            )
            quantity = sum(move.product_uom._compute_quantity(move.quantity, move.product_id.uom_id) for move in finished)
            if quantity:
                parts = -sum(consumed_moves.sudo().stock_valuation_layer_ids.mapped("value"))
                # Spec v0.14 H1: the rate of its Job Order (the Accountant's), else the general one.
                job = production.x4u_job_id
                rate = job.overhead_percent if job else float(
                    self.env["ir.config_parameter"].sudo().get_param("x4u_job_order.overhead_percent") or 0.0
                )
                production.extra_cost = parts * rate / 100 / quantity
        return super()._cal_price(consumed_moves)

    # ------------------------------------------------------------------
    # The two buttons of a Job Order (spec v0.4 V3 / V4)
    # ------------------------------------------------------------------
    def action_x4u_deliver_materials(self):
        """Storekeeper: what each part needs and has in stock, then deliver it."""
        self.ensure_one()
        moves = self._x4u_pick_components().move_ids.filtered(lambda m: m.state not in ("done", "cancel"))
        if not moves:
            raise UserError(_("%s has no material left to deliver.", self.name))
        Wizard = self.env["x4u.job.order.deliver"]
        wizard = Wizard.create(
            {
                "production_id": self.id,
                "line_ids": [Command.create(values) for values in Wizard._x4u_line_values(moves)],
            }
        )
        wizard._x4u_fill_chosen()
        return {
            "type": "ir.actions.act_window",
            "name": _("Deliver Materials · %s", self.name),
            "res_model": wizard._name,
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }

    # ------------------------------------------------------------------
    # CKD or engine + alternator (spec v0.9 C3-C4), chosen by hand on each Job Order
    # ------------------------------------------------------------------
    def _x4u_check_switch(self):
        self.ensure_one()
        if not self.env.user.has_group("mrp.group_mrp_user"):
            raise UserError(_("Only the Operation Manager or the General Manager changes the parts of a Job Order."))
        if not self.x4u_can_switch_parts:
            raise UserError(
                _("%s: the parts change only before Deliver Materials (Waiting Parts or Parts Ready).", self.name)
            )

    def action_x4u_use_ckd(self):
        """Operation Manager: pick the CKD that replaces the engine and the alternator."""
        self.ensure_one()
        self._x4u_check_switch()
        # A new screen: saved once the CKD is chosen (it is required).
        return {
            "type": "ir.actions.act_window",
            "name": _("Use CKD · %s", self.name),
            "res_model": "x4u.job.order.ckd",
            "view_mode": "form",
            "target": "new",
            "context": {"default_production_id": self.id},
        }

    def action_x4u_use_parts(self):
        """Operation Manager: back to the engine and the alternator of the bill of materials."""
        self.ensure_one()
        self._x4u_check_switch()
        self._x4u_switch_parts()
        return True

    def _x4u_switch_parts(self, ckd=None):
        """The CKD replaces the engine and the alternator (or the other way, without `ckd`). The
        new parts are requested like at the confirmation (only what the stock does not cover, F3);
        the old ones leave their material request unless Purchasing already put them on an RFQ,
        in which case they come in free in stock for any other Job Order (F1)."""
        self.ensure_one()
        production = self.sudo()
        if ckd and not part_role(self.env, ckd) == "ckd":
            raise UserError(_("%s is not a CKD (category CKD).", ckd.display_name))
        raw = production._x4u_switch_moves()[0]
        Move = self.env["stock.move"].sudo()
        if ckd:
            values = [production._get_move_raw_values(ckd, production.product_qty, ckd.uom_id)]
        else:
            values = [
                vals
                for vals in production._get_moves_raw_values()
                if part_role(self.env, self.env["product.product"].browse(vals["product_id"])) in CKD_REPLACES
            ]
            if not values:
                raise UserError(_("The bill of materials of %s has no engine or alternator.", production.product_id.display_name))
        # Added and confirmed before the old parts are cancelled: Odoo cancels a manufacturing order
        # whose components are all cancelled.
        new_moves = Move.create(values)
        production._autoconfirm_production()
        removed = raw.product_id
        notes = production._x4u_cancel_parts(raw)
        raw.unlink()
        body = _(
            "Parts: %(new)s instead of %(old)s.",
            new=", ".join(new_moves.product_id.mapped("display_name")),
            old=", ".join(removed.mapped("display_name")) or "-",
        )
        production.message_post(body=" ".join(filter(None, [body, notes])))
        production._x4u_after_parts_change(new_moves)

    def _x4u_cancel_parts(self, raw):
        """Parts taken off this Job Order before Deliver Materials (spec v0.9 C4, v0.16 K1), with
        their Pick Components moves. Their lines in the material request close, unless Purchasing
        already put them on an RFQ: those come in free in stock for any other Job Order (F1). A
        serial chosen for them on the Serial tab is let go. Returns what the chatter says about it."""
        self.ensure_one()
        picks = raw.move_orig_ids.filtered(lambda m: m.state != "cancel")
        lines = picks._x4u_request_lines().filtered(lambda line: not line.cancelled)
        ordered = lines.filtered("purchase_lines")
        (lines - ordered).do_cancel()
        pickings = picks.picking_id
        # skip_mo_check: Odoo cancels a manufacturing order once all its components are cancelled,
        # and the part that replaces this one may be added after.
        (raw | picks).with_context(skip_mo_check=True)._action_cancel()
        picks.unlink()
        # A Pick Components backorder that held only these parts is left empty.
        pickings.filtered(lambda picking: not picking.move_ids).unlink()
        kept = (self.move_raw_ids - raw).filtered(lambda m: m.state != "cancel").product_id
        let_go = {field: False for field in SERIAL_FIELDS if self[field] and self[field].product_id not in kept}
        if let_go:
            self.x4u_set_serials(**let_go)
        notes = []
        if lines - ordered:
            notes.append(_("Closed in the material request: %s.", ", ".join((lines - ordered).request_id.mapped("name"))))
        if ordered:
            notes.append(
                _(
                    "Already ordered (%s): they come in free in stock for another Job Order.",
                    ", ".join(ordered.purchase_lines.order_id.mapped("name")),
                )
            )
        return " ".join(notes)

    def _x4u_after_parts_change(self, new_moves):
        """The material request of the parts added (approved, on the timeline, a to-do for
        Purchasing if something is to buy), and the flag that follows the stock (F4)."""
        self.ensure_one()
        requests = self._x4u_purchase_requests()
        requests.filtered(lambda r: r.state in ("draft", "to_approve")).button_approved()
        for request in requests:
            self._x4u_log("material_request", document=request, date=request.create_date)
        if new_moves.move_orig_ids._x4u_request_lines():
            self._x4u_notify("purchase", _("Order the material for %s", self.name))
        self._x4u_refresh_parts()

    def _x4u_check_remove(self, parts):
        self.ensure_one()
        if not self.env.user.has_group("mrp.group_mrp_user"):
            raise UserError(_("Only the Operation Manager or the General Manager changes the parts of a Job Order."))
        picks = parts.move_orig_ids.filtered(lambda m: m.state != "cancel")
        sent = (parts | picks).filtered(lambda m: m.state == "done" or m.picked or m.quantity)
        if sent or self.x4u_job_state not in OPEN_STATES:
            raise UserError(
                _(
                    "%(job)s: %(parts)s is already delivered to the factory, so it stays. A part changes "
                    "only before Deliver Materials.",
                    job=self.name,
                    parts=", ".join((sent.product_id or parts.product_id).mapped("display_name")),
                )
            )

    @api.model
    def _x4u_remove_parts(self, moves):
        """Spec v0.16 K1 (the user, 2026-12-09): a part deleted on the Components tab of an open Job
        Order, e.g. the canopy of the bill of materials, to fit another one from stock. Odoo refuses to
        delete a part linked to its Pick Components move ("linked to another operation"); both go here,
        before Deliver Materials. Returns the Job Orders changed."""
        parts = moves.filtered(
            lambda m: m.state not in ("draft", "cancel") and m.raw_material_production_id.x4u_is_job_order
        )
        productions = parts.raw_material_production_id
        for production in productions:
            removed = parts.filtered(lambda m, p=production: m.raw_material_production_id == p)
            production._x4u_check_remove(removed)
            notes = production.sudo()._x4u_cancel_parts(removed.sudo())
            body = _("Part removed: %s.", ", ".join(removed.product_id.mapped("display_name")))
            production.sudo().message_post(body=" ".join(filter(None, [body, notes])))
        return productions

    def _x4u_check_finish(self):
        self.ensure_one()
        if self.x4u_job_state != "material_delivered":
            raise UserError(_("%s is finished after the Storekeeper delivers all its materials.", self.name))

    def action_x4u_finish(self):
        """Operation Manager: the generator is made and goes to stock as a finished good. For one
        generator with parts by serial, the serials fitted are confirmed first (spec v0.11 D2)."""
        self.ensure_one()
        self._x4u_check_finish()
        serial_parts = self.move_raw_ids.filtered(
            lambda m: m.state not in ("done", "cancel") and m.x4u_role in ("engine", "ckd", "alternator", "body")
        )
        if self.product_qty == 1 and serial_parts:
            return self.env["x4u.job.order.finish"]._x4u_action(self)
        return self._x4u_finish()

    def _x4u_finish(self):
        self._x4u_check_finish()
        self._x4u_reserve_delivered_parts()
        if self.x4u_uses_ckd:
            # Spec v0.9 C3: the CKD replaced the engine and the alternator of the bill of materials on
            # purpose; Odoo's "consumption differs from the BoM" warning would only stop the finish.
            return self.with_context(skip_consumption=True).button_mark_done()
        return self.button_mark_done()

    # ------------------------------------------------------------------
    # Several generators of one order (spec v0.11 D1-D2)
    # ------------------------------------------------------------------
    def _x4u_open_to_deliver(self):
        return self.filtered(lambda p: p.x4u_is_job_order and p.x4u_job_state in ("waiting_parts", "parts_ready"))

    @api.depends("x4u_sale_order_id", "x4u_job_state")
    def _compute_x4u_order_open_jobs(self):
        for production in self:
            count = 0
            if production.x4u_sale_order_id:
                count = self.sudo().search_count(
                    [
                        ("x4u_sale_order_id", "=", production.x4u_sale_order_id.id),
                        ("x4u_is_job_order", "=", True),
                        ("x4u_job_state", "in", ("waiting_parts", "parts_ready")),
                    ]
                )
            production.x4u_order_open_jobs = count

    def action_x4u_deliver_all(self):
        """Storekeeper: Deliver Materials of the Job Orders selected in the list, a line per generator."""
        jobs = self._x4u_open_to_deliver()
        if not jobs:
            raise UserError(_("Select Job Orders that wait for their parts (Waiting Parts or Parts Ready)."))
        return self.env["x4u.job.order.deliver.all"]._x4u_action(jobs)

    def action_x4u_deliver_order(self):
        """Storekeeper: Deliver Materials of every generator of this Job Order's sales order."""
        self.ensure_one()
        jobs = self.search([("x4u_sale_order_id", "=", self.x4u_sale_order_id.id), ("x4u_is_job_order", "=", True)])
        return jobs.action_x4u_deliver_all()

    def _x4u_reserve_lot(self, move, lot):
        quant = self.env["stock.quant"].sudo()._gather(move.product_id, move.location_id, lot_id=lot, strict=False).filtered(
            lambda q: q.quantity > q.reserved_quantity
        )[:1]
        if not quant:
            raise UserError(_("%s is not in the factory.", lot.name))
        move.move_line_ids = [Command.create(move._prepare_move_line_vals(quantity=1, reserved_quant=quant))]

    def _x4u_fit_lot(self, move, lot):
        """Spec v0.11 D2: the factory fitted `lot` in this generator. The Job Order it was delivered to
        takes this one's unit instead. Returns that Job Order."""
        self.ensure_one()
        move = move.sudo()
        current = move.move_line_ids.lot_id[:1]
        if lot == current:
            return self.browse()
        if lot.product_id != move.product_id:
            raise UserError(_("%(lot)s is not a serial of %(part)s.", lot=lot.name, part=move.product_id.display_name))
        theirs = self.env["stock.move.line"].sudo().search(
            [
                ("lot_id", "=", lot.id),
                ("move_id", "!=", move.id),
                ("move_id.raw_material_production_id", "!=", False),
                ("move_id.state", "not in", ("done", "cancel")),
            ]
        )
        their_moves = theirs.move_id
        (move.move_line_ids | theirs).unlink()
        self._x4u_reserve_lot(move, lot)
        if current:
            for their_move in their_moves:
                self._x4u_reserve_lot(their_move, current)
        others = their_moves.raw_material_production_id
        self.sudo().message_post(
            body=_(
                "Fitted %(new)s instead of %(old)s%(swap)s.",
                new=lot.name,
                old=current.name or "-",
                swap=_(" (%(job)s takes %(old)s)", job=", ".join(others.mapped("name")), old=current.name) if others and current else "",
            )
        )
        for other in others:
            other.sudo().message_post(
                body=_("%(new)s instead of %(old)s: %(job)s was fitted with %(old)s.", new=current.name or "-", old=lot.name, job=self.name)
            )
        return others

    def _x4u_fit_alternator(self, serial):
        """Spec v0.11 D2: the alternator serial fitted in this generator; the one written before goes to
        the Job Order the new one came from, or back to the list (in stock)."""
        self.ensure_one()
        Serial = self.env["x4u.alternator.serial"].sudo()
        serial = serial.sudo()
        mine = Serial.search([("production_id", "=", self.id)])
        if serial in mine:
            return self.browse()
        other = serial.production_id
        serial.write({"state": "fitted", "production_id": self.id})
        self.x4u_set_serials(x4u_alternator_id=serial.id)
        if mine:
            if other and other.state not in ("done", "cancel"):
                mine.write({"production_id": other.id})
                other.x4u_set_serials(x4u_alternator_id=mine[:1].id)
            else:
                mine.write({"state": "in_stock", "production_id": False})
        elif other:
            other.x4u_set_serials(x4u_alternator_id=False)
        # The cards of both generators show their alternator serials again.
        (serial | mine)._x4u_write_on_card()
        return other

    def _x4u_reserve_delivered_parts(self, all_parts=False):
        """The Job Order consumes what Pick Components brought to the factory, engines by their
        serial. A reservation made before engines had serials (spec v0.8) holds none: Odoo then
        refused to finish ("Lot/Serial number is mandatory"). Such reservations are made again;
        with all_parts, every part's (the upgrade, spec v0.8.1)."""
        moves = self.move_raw_ids.filtered(lambda m: m.state not in ("done", "cancel"))
        if all_parts:
            stale = moves.move_line_ids
        else:
            stale = moves.filtered(lambda m: m.has_tracking != "none").move_line_ids.filtered(lambda line: not line.lot_id)
        if stale:
            # Unlinked, not unreserved: Odoo does not unreserve a move already marked picked.
            moves = stale.move_id
            stale.unlink()
            moves.write({"picked": False})
            moves._action_assign()

    def action_cancel(self):
        res = super().action_cancel()
        self.filtered(lambda p: p.state == "cancel")._x4u_set_state("cancelled")
        return res

    @api.model
    def _cron_x4u_update_delays(self):
        """Ongoing stages get longer every day: refresh "Delay At" daily."""
        open_jobs = self.search([("x4u_is_job_order", "=", True), ("x4u_job_state", "not in", CLOSED_STATES)])
        self.env.add_to_compute(self._fields["x4u_delay_stage"], open_jobs)
        open_jobs.flush_recordset(["x4u_delay_stage", "x4u_delay_days"])

    # ------------------------------------------------------------------
    # Smart buttons
    # ------------------------------------------------------------------
    def action_x4u_open_requests(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("purchase_request.purchase_request_form_action")
        action["domain"] = [("id", "in", self._x4u_purchase_requests().ids)]
        action["context"] = {"create": False}
        return action

    def action_x4u_open_sale(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "sale.order",
            "res_id": self.x4u_sale_order_id.id,
            "view_mode": "form",
        }

    def action_x4u_open_generator(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "x4u.generator",
            "res_id": self.x4u_generator_id.id,
            "view_mode": "form",
        }
