import re

from odoo import Command, _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.osv import expression

from .stock_move import part_role

# Spec v0.8 N1 / v0.9 C1 / v0.10 B1: parts that go in and out by their serial, each valued at its own price.
# x4u_account spec §20 P3 (UAT 2026-11-24): a product of the Generators category too (a ready
# generator bought complete was made in "All" without its serial).
SERIAL_CATEGORIES = (
    "x4u_setup_base.categ_engines", "x4u_setup_base.categ_ckd", "x4u_setup_base.categ_bodies",
    "x4u_setup_base.categ_generators",
)

ALTERNATOR_ROUTES = ("purchase_stock.route_warehouse0_buy", "stock.route_warehouse0_mto")


class ProductProduct(models.Model):
    _inherit = "product.product"

    # The user, 2026-11-26: the full CKD (engine + alternator, one serial) this generator is built from.
    x4u_ckd_product_id = fields.Many2one(
        "product.product", string="CKD", copy=False, readonly=True,
        help="The CKD of this model's engine and alternator, made when the model is ticked Built from CKD.",
    )

    @api.model
    def name_search(self, name="", args=None, operator="ilike", limit=100):
        """Spec v0.16 K2 (the user, 2026-12-09): where a part is chosen for a Job Order (its Components
        tab, Use CKD), the products held in WH/Stock come first in the search."""
        if not self.env.context.get("x4u_stock_first"):
            return super().name_search(name, args, operator, limit)
        in_stock = self._x4u_in_stock_ids()
        domain = args or []
        first = super().name_search(name, expression.AND([domain, [("id", "in", in_stock)]]), operator, limit)
        if limit and len(first) >= limit:
            return first
        rest = super().name_search(
            name, expression.AND([domain, [("id", "not in", in_stock)]]), operator, limit and limit - len(first)
        )
        return first + rest

    @api.model
    def name_create(self, name):
        """Spec v0.20: an alternator that is not in the list yet is made from its name on the CKD line."""
        if not self.env.context.get("x4u_new_alternator"):
            return super().name_create(name)
        name = " ".join(name.split())
        category = self.env.ref("x4u_setup_base.categ_alternators")
        product = self.search(
            [("categ_id", "child_of", category.id), "|", ("name", "=ilike", name), ("default_code", "=ilike", name)], limit=1
        ) or self.create({"name": name})
        return product.id, product.display_name

    @api.model
    def _x4u_in_stock_ids(self):
        """The products with a quantity on hand in the warehouses' stock (WH/Stock and under it)."""
        warehouses = self.env["stock.warehouse"].sudo().search([("company_id", "in", self.env.companies.ids)])
        if not warehouses:
            return []
        groups = self.env["stock.quant"].sudo()._read_group(
            [("location_id", "child_of", warehouses.lot_stock_id.ids), ("quantity", ">", 0)], ["product_id"]
        )
        return [product.id for (product,) in groups]

    @api.model
    def _x4u_ckd_for(self, engine, alternator):
        """The full CKD card of this engine + alternator (CKD-<engine>-<alternator>, category CKD, by
        serial = the engine's, the engine's vendor and routes), made the first time it is needed."""

        def short(product, prefix):
            code = product.default_code or product.name
            return code[len(prefix):] if code.startswith(prefix) else code

        Product = self.sudo()
        code = "CKD-%s-%s" % (short(engine, "ENG-"), short(alternator, "ALT-"))
        ckd = Product.with_context(active_test=False).search([("default_code", "=", code)], limit=1)
        if not ckd:
            seller = engine.seller_ids[:1]
            ckd = Product.create(
                {
                    "name": "CKD %s + %s" % (engine.name, alternator.name),
                    "default_code": code,
                    "categ_id": self.env.ref("x4u_setup_base.categ_ckd").id,
                    "is_storable": True,
                    "tracking": "serial",
                    "purchase_request": engine.purchase_request,
                    "route_ids": [Command.set(engine.route_ids.ids)],
                    "seller_ids": [Command.create({"partner_id": seller.partner_id.id})] if seller else [],
                }
            )
        return ckd

    def _x4u_order_needs(self, exclude_lines=None):
        """Spec v0.15 B1: (what the open Job Orders still need, free in WH/Stock, coming in), in the
        product's unit. The need: Pick Components of open Job Orders not delivered yet, and the ready
        generators still to buy."""
        self.ensure_one()
        product = self.sudo()
        Move = self.env["stock.move"].sudo()
        warehouses = self.env["stock.warehouse"].sudo().search([("company_id", "in", self.env.companies.ids)])
        picks = Move.search(
            [
                ("product_id", "=", product.id),
                ("picking_type_id", "in", warehouses.pbm_type_id.ids),
                ("state", "not in", ("done", "cancel")),
                ("move_dest_ids.raw_material_production_id.x4u_is_job_order", "=", True),
            ]
        )
        need = sum(picks.mapped("product_qty"))
        if product.x4u_is_generator:
            need += self.env["x4u.ready.order"].sudo().search_count([("product_id", "=", product.id), ("state", "=", "waiting")])
        free = sum(product.with_context(location=warehouse.lot_stock_id.id).free_qty for warehouse in warehouses)
        lines = self.env["purchase.order.line"].sudo().search(
            [
                ("product_id", "=", product.id),
                ("state", "in", ("draft", "sent", "to approve", "purchase")),
                ("id", "not in", (exclude_lines or self.env["purchase.order.line"]).ids),
            ]
        )
        incoming = sum(
            max(line.product_uom._compute_quantity(line.product_qty - line.qty_received, product.uom_id), 0.0)
            for line in lines
        )
        # Receipts without a purchase order (bought another way) count too.
        receipts = Move.search(
            [
                ("product_id", "=", product.id),
                ("picking_code", "=", "incoming"),
                ("purchase_line_id", "=", False),
                ("state", "not in", ("draft", "done", "cancel")),
            ]
        )
        incoming += sum(receipts.mapped("product_qty"))
        return need, free, incoming


class ProductTemplate(models.Model):
    _inherit = "product.template"

    @api.model
    def default_get(self, fields_list):
        """Spec v0.20: an alternator made from the CKD line is set up like the others: in stock,
        bought, and asked for by the Job Orders that use it."""
        values = super().default_get(fields_list)
        if self.env.context.get("x4u_new_alternator"):
            routes = [self.env.ref(xmlid, raise_if_not_found=False) for xmlid in ALTERNATOR_ROUTES]
            alternator = {
                "categ_id": self.env.ref("x4u_setup_base.categ_alternators").id,
                "type": "consu",
                "is_storable": True,
                "purchase_ok": True,
                "sale_ok": False,
                "purchase_request": True,
                "route_ids": [Command.set([route.id for route in routes if route])],
            }
            values.update({name: value for name, value in alternator.items() if name in fields_list})
        return values

    def _x4u_clean_alternators(self, xmlids=("x4u_setup_base.categ_alternators",)):
        """The user, 2026-12-28 (spec v0.21): a name pasted from Excel brings a tab or spaces at its end,
        and they went into the code of its CKD too."""
        categories = self.env["product.category"].browse(
            [category.id for category in (self.env.ref(xmlid, raise_if_not_found=False) for xmlid in xmlids) if category]
        )
        paths = tuple(category.parent_path for category in categories if category.parent_path)
        for template in self:
            if not paths or not (template.categ_id.parent_path or "").startswith(paths):
                continue
            clean = {
                name: " ".join(template[name].split())
                for name in ("name", "default_code")
                if template[name] and template[name] != " ".join(template[name].split())
            }
            if clean:
                template.write(clean)

    @api.model
    def _x4u_rename_canopies(self):
        """The user, 2026-12-22: "Silent Canopy" is in every generator's name too, so a search for it
        found them all. A canopy (category Genset Bodies) is called a Genset Body: "Silent Canopy 4U-P900"
        becomes "Genset Body 4U-P900", "CANOPY FOR PERKINS" "GENSET BODY FOR PERKINS", "Canopy Body 100 kVA" "Genset Body 100 kVA"."""
        bodies = self.env.ref("x4u_setup_base.categ_bodies")
        canopies = self.with_context(active_test=False, lang="en_US").search(
            [("categ_id", "child_of", bodies.id), ("name", "ilike", "canopy")]
        )

        def body(match):
            return "GENSET BODY" if match.group(0).isupper() else "Genset Body"

        for template in canopies:
            template.name = re.sub(r"(?i)(silent\s+)?canopy(\s+body)?", body, template.name)
        return canopies

    # The user, 2026-11-26: a model built from a full CKD - its Job Orders take the CKD instead of the
    # engine and the alternator by themselves; the Operation Manager can still switch back.
    x4u_built_from_ckd = fields.Boolean(
        string="Built from CKD", copy=False,
        help="Its Job Orders use the CKD (engine + alternator on one serial) instead of a separate engine and "
        "alternator. Ticking it makes the CKD card of each alternator variant.",
    )
    x4u_ckd_product_ids = fields.Many2many(
        "product.product", string="CKD Parts", compute="_compute_x4u_ckd_product_ids",
    )

    # The user, 2026-11-26: find a product by any of its serials, and see on the product how many
    # serials it has in stock and which (an alternator's are its Alternator Serials).
    x4u_serial_search = fields.Char(
        string="Serial Number", compute="_compute_x4u_serials", search="_search_x4u_serial",
        help="Find the product that has this serial (engine, CKD, body, generator or alternator).",
    )
    x4u_has_serials = fields.Boolean(compute="_compute_x4u_serials")
    x4u_serial_count = fields.Integer(string="Serials in Stock", compute="_compute_x4u_serials")
    x4u_serial_lot_ids = fields.Many2many("stock.lot", string="Serials", compute="_compute_x4u_serials")
    x4u_serial_alternator_ids = fields.Many2many(
        "x4u.alternator.serial", string="Alternator Serials", compute="_compute_x4u_serials"
    )

    @api.depends("tracking", "categ_id", "product_variant_ids")
    def _compute_x4u_serials(self):
        Lot = self.env["stock.lot"]
        Alternator = self.env["x4u.alternator.serial"]
        for template in self:
            variants = template.product_variant_ids
            is_alternator = bool(variants) and part_role(self.env, variants[:1]) == "alternator"
            template.x4u_serial_search = False
            template.x4u_has_serials = template.tracking == "serial" or is_alternator
            lots = Lot.search([("product_id", "in", variants.ids)]) if template.tracking == "serial" and variants else Lot
            alternators = Alternator.search([("product_id", "in", variants.ids)]) if is_alternator else Alternator
            # In stock first, the oldest first.
            template.x4u_serial_lot_ids = lots.sorted(lambda lot: (lot.product_qty <= 0, lot.id))
            template.x4u_serial_alternator_ids = alternators.sorted(lambda s: (s.state != "in_stock", s.id))
            template.x4u_serial_count = len(lots.filtered(lambda lot: lot.product_qty > 0)) + len(
                alternators.filtered(lambda s: s.state == "in_stock")
            )

    def _search_x4u_serial(self, operator, value):
        if operator not in ("ilike", "=", "=ilike", "like"):
            operator = "ilike"
        lots = self.env["stock.lot"].sudo().search([("name", operator, value)])
        alternators = self.env["x4u.alternator.serial"].sudo().search([("name", operator, value)])
        return [("product_variant_ids", "in", (lots.product_id | alternators.product_id).ids)]

    @api.depends("product_variant_ids.x4u_ckd_product_id")
    def _compute_x4u_ckd_product_ids(self):
        for template in self:
            template.x4u_ckd_product_ids = template.product_variant_ids.x4u_ckd_product_id

    def write(self, vals):
        res = super().write(vals)
        if vals.get("x4u_built_from_ckd"):
            self._x4u_make_ckd_products()
        if vals.keys() & {"name", "default_code", "categ_id"}:
            self._x4u_clean_alternators()
        return res

    def _x4u_make_ckd_products(self):
        """The CKD card of each variant: its engine + its alternator from the bill of materials, as
        one product of the CKD category (by serial = the engine's), with the engine's vendor and
        routes. One card per engine + alternator pair, shared by the models that have it."""
        for variant in self.sudo().product_variant_ids:
            bom = self.env["mrp.bom"].sudo()._bom_find(variant, company_id=self.env.company.id).get(variant)
            if not bom:
                continue
            parts = bom.bom_line_ids.filtered(lambda line, v=variant: not line._skip_bom_line(v)).product_id
            engine = parts.filtered(lambda p: part_role(self.env, p) == "engine")[:1]
            alternator = parts.filtered(lambda p: part_role(self.env, p) == "alternator")[:1]
            if not engine or not alternator:
                continue
            variant.x4u_ckd_product_id = self.env["product.product"]._x4u_ckd_for(engine, alternator)

    @api.model
    def _x4u_serial_categories(self):
        return [categ for categ in (self.env.ref(xmlid, raise_if_not_found=False) for xmlid in SERIAL_CATEGORIES) if categ]

    @api.model
    def _x4u_serial_category(self, category):
        """An engine, CKD or genset body category (or one under it)."""
        path = category.parent_path or ""
        return bool(category) and any(path.startswith(categ.parent_path) for categ in self._x4u_serial_categories())

    def _x4u_by_serial(self):
        """An engine, a CKD or a genset body: tracked and valued by its serial."""
        self.ensure_one()
        return self._x4u_serial_category(self.categ_id)

    @api.depends("tracking", "x4u_is_generator", "categ_id")
    def _compute_lot_valuated(self):
        """Each generator keeps its own value (parts + overhead, spec v0.4 V5), and each engine, CKD
        and body what was paid for it (spec v0.8 N1, v0.9 C1, v0.10 B1)."""
        super()._compute_lot_valuated()
        for template in self:
            if template.tracking == "serial" and (template.x4u_is_generator or template._x4u_by_serial()):
                template.lot_valuated = True

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            categ = self.env["product.category"].browse(vals.get("categ_id"))
            # Odoo fills the default "none" in before this point (a product.product create).
            if vals.get("is_storable") and vals.get("tracking", "none") == "none" and self._x4u_serial_category(categ):
                vals["tracking"] = "serial"
        templates = super().create(vals_list)
        templates._x4u_clean_alternators()
        return templates

    @api.onchange("categ_id", "is_storable")
    def _onchange_x4u_engine_serial(self):
        if self.is_storable and self._x4u_by_serial():
            self.tracking = "serial"

    @api.constrains("categ_id", "tracking", "is_storable")
    def _check_x4u_engine_serial(self):
        for template in self:
            if template.is_storable and template.tracking != "serial" and template._x4u_by_serial():
                raise ValidationError(
                    _(
                        "%s is an engine, a CKD, a genset body or a generator: each one is tracked by its serial number "
                        "(Tracking: By Unique Serial Number).",
                        template.display_name,
                    )
                )
