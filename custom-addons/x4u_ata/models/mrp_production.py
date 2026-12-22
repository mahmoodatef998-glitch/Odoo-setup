from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

# docs/phase1/business-blueprint.md, answer 29: mechanical, steel and electrical sign, quality checks
# and signs after them, then the factory closes the order.
SECTIONS = [("mechanical", "Mechanical"), ("steel", "Steel"), ("electrical", "Electrical")]
SIGNATURES = SECTIONS + [("quality", "Quality")]


class MrpProduction(models.Model):
    _inherit = "mrp.production"

    x4u_mechanical_user_id = fields.Many2one("res.users", string="Mechanical Signed By", copy=False, readonly=True, tracking=True)
    x4u_mechanical_date = fields.Datetime(string="Mechanical Signed On", copy=False, readonly=True)
    x4u_steel_user_id = fields.Many2one("res.users", string="Steel Signed By", copy=False, readonly=True, tracking=True)
    x4u_steel_date = fields.Datetime(string="Steel Signed On", copy=False, readonly=True)
    x4u_electrical_user_id = fields.Many2one("res.users", string="Electrical Signed By", copy=False, readonly=True, tracking=True)
    x4u_electrical_date = fields.Datetime(string="Electrical Signed On", copy=False, readonly=True)
    x4u_quality_user_id = fields.Many2one("res.users", string="Quality Signed By", copy=False, readonly=True, tracking=True)
    x4u_quality_date = fields.Datetime(string="Quality Signed On", copy=False, readonly=True)
    x4u_needs_signatures = fields.Boolean(compute="_compute_x4u_waiting_for")
    x4u_waiting_for = fields.Char(string="Waiting For", compute="_compute_x4u_waiting_for")

    @api.depends(
        "product_id.categ_id.parent_path", "state",
        "x4u_mechanical_user_id", "x4u_steel_user_id", "x4u_electrical_user_id", "x4u_quality_user_id",
    )
    def _compute_x4u_waiting_for(self):
        finished = self.env.ref("x4u_ata.categ_finished", raise_if_not_found=False)
        for production in self:
            path = (production.product_id.categ_id.parent_path or "").split("/")
            production.x4u_needs_signatures = bool(finished) and str(finished.id) in path
            missing = [label for key, label in SIGNATURES if not production["x4u_%s_user_id" % key]]
            in_production = production.state in ("confirmed", "progress", "to_close")
            production.x4u_waiting_for = ", ".join(missing) if production.x4u_needs_signatures and in_production else False

    def action_x4u_sign(self):
        """Signs for the section in the context, with the person's own login; the order itself stays
        read-only for him."""
        section = self.env.context.get("x4u_section")
        label = dict(SIGNATURES).get(section)
        if not label:
            raise UserError(_("Unknown section."))
        if not self.env.user.has_group("x4u_ata.group_x4u_sign_%s" % section):
            raise AccessError(_("Only the %s section signs here.", label))
        for production in self:
            production.check_access("read")
            if production.state not in ("confirmed", "progress", "to_close"):
                raise UserError(_("%s is not in production.", production.name))
            if production["x4u_%s_user_id" % section]:
                raise UserError(_("%(order)s is already signed for %(section)s.", order=production.name, section=label))
            if any(picking.state not in ("done", "cancel") for picking in production.sudo().picking_ids.filtered(
                lambda picking: picking.picking_type_id == production.sudo().picking_type_id.warehouse_id.pbm_type_id
            )):
                raise UserError(_("%s: the parts are not delivered from the store yet (Pick Components).", production.name))
            if section == "quality":
                missing = [name for key, name in SECTIONS if not production["x4u_%s_user_id" % key]]
                if missing:
                    raise UserError(
                        _("%(order)s: Quality signs after %(sections)s.", order=production.name, sections=", ".join(missing))
                    )
            production.sudo().write(
                {"x4u_%s_user_id" % section: self.env.user.id, "x4u_%s_date" % section: fields.Datetime.now()}
            )

    def action_x4u_clear_signatures(self):
        """The work is done again: every signature goes, the chatter keeps who had signed."""
        if not self.env.user.has_group("mrp.group_mrp_manager"):
            raise AccessError(_("Only the Operation Manager or the General Manager takes the signatures back."))
        if any(production.state == "done" for production in self):
            raise UserError(_("The order is closed."))
        self.write({"x4u_%s_%s" % (key, name): False for key, _label in SIGNATURES for name in ("user_id", "date")})

    def button_mark_done(self):
        for production in self.filtered("x4u_needs_signatures"):
            if production.x4u_waiting_for:
                raise UserError(
                    _("%(order)s cannot be closed yet. Not signed: %(sections)s.",
                      order=production.name, sections=production.x4u_waiting_for)
                )
            if not production.move_raw_ids.filtered(lambda move: move.state != "cancel" and move.product_uom_qty > 0):
                raise UserError(
                    _("%s has no parts, so the panel would have no cost. Add its parts on the Components tab.", production.name)
                )
        return super().button_mark_done()

    def _post_run_manufacture(self, procurements):
        """Every panel of a sale feeds its delivery. Odoo keeps the delivery on one manufacturing order
        (created_production_id), so with one order per panel only the last one would reach it."""
        res = super()._post_run_manufacture(procurements)
        for production, procurement in zip(self, procurements):
            destination = procurement.values.get("move_dest_ids")
            if destination and procurement.values.get("batch_size") == 1:
                finished = production.move_finished_ids.filtered(lambda move: move.product_id == production.product_id)
                finished.move_dest_ids |= destination
        return res

    def _prepare_stock_lot_values(self):
        """The panel's serial: ATA-2026-0001."""
        values = super()._prepare_stock_lot_values()
        if self.x4u_needs_signatures and self.product_id.tracking == "serial":
            values["name"] = self.env["ir.sequence"].next_by_code("x4u.ata.serial")
        return values
