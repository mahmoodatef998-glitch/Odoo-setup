from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.osv import expression
from odoo.tools import float_compare

# Spec §0.19 (the user, 2026-12-22): a generator is made and bought for; a material leaves the stock.
SALE_TYPES = [("generator", "Generator Order"), ("direct", "Direct Sale")]


class SaleOrder(models.Model):
    _inherit = "sale.order"

    x4u_sale_type = fields.Selection(
        SALE_TYPES, string="Sale Type", default="generator", required=True, tracking=True,
        help="Generator Order: the customer PO, the Accountant's check, then the Job Order and the purchases. "
        "Direct Sale: a material in stock (engine, CKD, genset body...) sold as it is - Confirm Direct Sale, "
        "the Storekeeper delivers it, the Accountant makes the tax invoice.",
    )

    @api.constrains("x4u_sale_type", "order_line")
    def _check_x4u_direct_lines(self):
        for order in self.filtered(lambda o: o.x4u_sale_type == "direct"):
            generators = order.order_line.filtered("x4u_is_generator")
            if generators:
                raise ValidationError(
                    _(
                        "%s: a generator is sold with a Generator Order. A Direct Sale is for materials in stock only.",
                        ", ".join(generators.product_id.mapped("display_name")),
                    )
                )

    # The default template (Generator Supply) prints a generator's terms: 50% in advance, 12 months'
    # warranty. A Direct Sale starts without a template; one chosen by hand stays.
    @api.depends("x4u_sale_type")
    def _compute_sale_order_template_id(self):
        direct = self.filtered(lambda o: o.x4u_sale_type == "direct")
        direct.sale_order_template_id = False
        return super(SaleOrder, self - direct)._compute_sale_order_template_id()

    @api.depends("sale_order_template_id")
    def _compute_note(self):
        # Odoo leaves the terms of a template that was removed.
        self.filtered(lambda o: o.x4u_sale_type == "direct").note = False
        return super()._compute_note()

    @api.onchange("x4u_sale_type")
    def _onchange_x4u_sale_type(self):
        if self.x4u_sale_type == "direct":
            self.sale_order_option_ids = [Command.clear()]

    @api.onchange("sale_order_template_id")
    def _onchange_sale_order_template_id(self):
        """A template without lines (Generator Supply) brings its options and terms; Odoo would also
        empty the order's lines, here when a Direct Sale is turned back into a Generator Order."""
        template = self.sale_order_template_id
        if template and not template.sale_order_template_line_ids:
            self.sale_order_option_ids = [Command.clear()] + [
                Command.create(option._prepare_option_line_values()) for option in template.sale_order_template_option_ids
            ]
            return
        return super()._onchange_sale_order_template_id()

    def write(self, vals):
        if "x4u_sale_type" in vals:
            started = self.filtered(
                lambda o: o.x4u_sale_type != vals["x4u_sale_type"] and o.x4u_stage not in ("quotation", "cancel")
            )
            if started:
                raise UserError(
                    _("%s: the Sale Type is chosen while it is a quotation.", ", ".join(started.mapped("name")))
                )
        return super().write(vals)

    def _get_product_catalog_domain(self):
        """The Catalog of a Direct Sale: what is in stock, ticked Sales or not (like the lines)."""
        if self.x4u_sale_type != "direct":
            return super()._get_product_catalog_domain()
        return expression.AND(
            [
                [("company_id", "in", [self.company_id.id, False]), ("x4u_is_generator", "=", False)],
                [
                    "|",
                    "&", ("type", "=", "service"), ("sale_ok", "=", True),
                    "&", ("is_storable", "=", True), ("qty_available", ">", 0),
                ],
            ]
        )

    def _x4u_direct_problems(self):
        """What a Direct Sale needs: a price on each line, and the goods free in the stock."""
        self.ensure_one()
        lines = self.order_line.filtered(lambda line: not line.display_type and not line.is_downpayment)
        if not lines:
            return [_("at least one line")]
        problems = []
        # A catalog part has no sales price: Odoo proposes 1.00, never the price of an engine.
        unpriced = lines.filtered(
            lambda line: self.currency_id.is_zero(line.price_unit)
            or (line.price_unit == 1.0 and line.product_id.sudo().standard_price > 1.0)
        )
        if unpriced:
            problems.append(_("the price of %s", ", ".join(unpriced.product_id.mapped("display_name"))))
        location = self.warehouse_id.sudo().lot_stock_id
        storable = lines.filtered(lambda line: line.product_id.is_storable)
        for product in storable.product_id:
            wanted = sum(
                line.product_uom._compute_quantity(line.product_uom_qty, product.uom_id)
                for line in storable.filtered(lambda line, p=product: line.product_id == p)
            )
            free = product.sudo().with_context(location=location.id).free_qty
            if float_compare(wanted, free, precision_rounding=product.uom_id.rounding) > 0:
                problems.append(
                    _(
                        "%(product)s in stock: %(wanted)s sold, %(free)s free",
                        product=product.display_name, wanted="%g" % wanted, free="%g" % max(free, 0.0),
                    )
                )
        return problems

    def action_confirm(self):
        for order in self.filtered(lambda o: o.x4u_sale_type == "direct"):
            problems = order._x4u_direct_problems()
            if problems:
                raise UserError(
                    _("%(order)s is a Direct Sale and needs:\n- %(list)s", order=order.name, list="\n- ".join(problems))
                )
        return super().action_confirm()

    def action_x4u_confirm_direct(self):
        """One click by the Salesperson: the delivery is reserved from the stock. No Job Order, no
        customer PO, no check by the Accountant; the Accountant is told to make the tax invoice.
        Terms paid before delivery still hold the delivery until the payment is recorded."""
        if not (self.env.user.has_group("sales_team.group_sale_salesman") or self._x4u_is_accountant()):
            raise AccessError(_("A Direct Sale is confirmed by Sales or the Accountant."))
        self.check_access("write")
        for order in self:
            if order.x4u_sale_type != "direct" or order.state not in ("draft", "sent") or order.x4u_stage != "quotation":
                raise UserError(_("%s is not a Direct Sale to confirm.", order.name))
            # x4u_sale lets only the Accountant confirm, after the customer PO: not for this type.
            order.sudo().action_confirm()
        self._x4u_notify_accountant_each(
            lambda o: _("Direct sale %s: create its tax invoice once it is delivered", o.name)
        )
        return True
