"""The accountants, 2026-12-29 (spec x4u_sale §11): the tax invoice and the delivery note name each other and
carry the same PO number; the tax invoice names its quotation and PI too.

Everything follows the sales order. What was made by hand is linked as well: a delivery note with the order's
number typed in its Source Document, or one chosen on the invoice."""
import re

from odoo import _, api, fields, models
from odoo.osv import expression


def _join(names):
    return ", ".join(dict.fromkeys(name for name in names if name)) or False


class AccountMove(models.Model):
    _inherit = "account.move"

    x4u_delivery_ids = fields.Many2many(
        "stock.picking", string="Delivery Notes", compute="_compute_x4u_delivery_ids",
        inverse="_inverse_x4u_delivery_ids", search="_search_x4u_delivery_ids",
        help="The delivery notes of the sales order, and the ones made by hand with its number in Source Document. "
        "Another delivery note of this customer can be added here.",
    )
    x4u_linked_delivery_ids = fields.Many2many(
        "stock.picking", "x4u_invoice_delivery_rel", "move_id", "picking_id", string="Delivery Notes Added by Hand", copy=False,
    )
    x4u_delivery_names = fields.Char(string="Delivery Note", compute="_compute_x4u_delivery_ids")
    x4u_customer_po = fields.Char(
        string="PO Number", compute="_compute_x4u_references", inverse="_inverse_x4u_customer_po",
        search="_search_x4u_customer_po",
        help="The customer's PO (LPO), from the sales order. Typed here when the order has none; the delivery note shows the same.",
    )
    x4u_customer_po_typed = fields.Char(copy=False)
    x4u_quotation_ref = fields.Char(
        string="Quotation / PI", compute="_compute_x4u_references", inverse="_inverse_x4u_quotation_ref",
        help="The quotation (sales order) and its PI. Typed here on an invoice made without a sales order.",
    )
    x4u_quotation_ref_typed = fields.Char(copy=False)
    x4u_po_from_order = fields.Boolean(compute="_compute_x4u_references")
    x4u_quotation_from_order = fields.Boolean(compute="_compute_x4u_references")

    def _x4u_goods_lines(self):
        """The order lines invoiced here, not the down payments."""
        return self.sudo().invoice_line_ids.sale_line_ids.filtered(lambda line: not line.is_downpayment)

    def _x4u_order_deliveries(self):
        """The delivery notes known from the sales order."""
        self.ensure_one()
        lines = self._x4u_goods_lines()
        pickings = lines.move_ids.picking_id
        for order in lines.order_id:
            pickings |= order._x4u_deliveries_by_hand()
        return pickings.filtered(lambda p: p.picking_type_code == "outgoing" and p.state != "cancel")

    @api.depends("invoice_line_ids.sale_line_ids", "x4u_linked_delivery_ids", "move_type")
    def _compute_x4u_delivery_ids(self):
        for move in self:
            pickings = self.env["stock.picking"]
            if move.move_type in ("out_invoice", "out_refund"):
                linked = move.sudo().x4u_linked_delivery_ids.filtered(lambda p: p.state != "cancel")
                pickings = (move._x4u_order_deliveries() | linked).sorted("id")
            move.x4u_delivery_ids = pickings
            move.x4u_delivery_names = _join(pickings.sudo().mapped("name"))

    def _inverse_x4u_delivery_ids(self):
        for move in self:
            move.x4u_linked_delivery_ids = move.x4u_delivery_ids - move._x4u_order_deliveries()

    @api.model
    def _search_x4u_delivery_ids(self, operator, value):
        """By the delivery note's number."""
        if operator not in ("ilike", "like", "=", "=ilike", "in") or not value:
            return [("id", "=", 0)]
        field = "id" if operator == "in" or isinstance(value, int) else "name"
        pickings = self.env["stock.picking"].sudo().search([(field, operator, value), ("picking_type_code", "=", "outgoing")])
        return [("id", "in", pickings.x4u_invoice_ids.ids)]

    @api.depends(
        "invoice_line_ids.sale_line_ids.order_id.client_order_ref", "invoice_line_ids.sale_line_ids.order_id.x4u_proforma_ids.state",
        "x4u_customer_po_typed", "x4u_quotation_ref_typed", "x4u_delivery_ids", "move_type",
    )
    def _compute_x4u_references(self):
        for move in self:
            po = quotation = False
            if move.move_type in ("out_invoice", "out_refund"):
                orders = move.sudo().invoice_line_ids.sale_line_ids.order_id
                po = _join(orders.mapped("client_order_ref"))
                quotation = _join(
                    name
                    for order in orders
                    for name in [order.name, *order.x4u_proforma_ids.filtered(lambda pi: pi.state != "cancel").mapped("name")]
                )
            move.x4u_po_from_order = bool(po)
            move.x4u_quotation_from_order = bool(quotation)
            move.x4u_customer_po = (
                po or move.x4u_customer_po_typed or _join(move.sudo().x4u_delivery_ids.mapped("x4u_customer_po_typed"))
            )
            move.x4u_quotation_ref = quotation or move.x4u_quotation_ref_typed

    def _inverse_x4u_customer_po(self):
        for move in self.filtered(lambda m: not m.x4u_po_from_order):
            move.x4u_customer_po_typed = move.x4u_customer_po

    def _inverse_x4u_quotation_ref(self):
        for move in self.filtered(lambda m: not m.x4u_quotation_from_order):
            move.x4u_quotation_ref_typed = move.x4u_quotation_ref

    @api.model
    def _search_x4u_customer_po(self, operator, value):
        deliveries = self.env["stock.picking"].sudo().search([("x4u_customer_po_typed", operator, value)]) if value else self.env["stock.picking"]
        return expression.OR([
            [("x4u_customer_po_typed", operator, value)],
            [("invoice_line_ids.sale_line_ids.order_id.client_order_ref", operator, value)],
            [("id", "in", deliveries.x4u_invoice_ids.ids)],
        ])

    def _x4u_link_delivery_by_hand(self):
        """An invoice made by hand for goods delivered first (x4u_account spec §32) finds its delivery note
        when there is no doubt which one it is: one delivery note without an order took these products to the
        customer and is on no other invoice. Otherwise the accountant chooses it on the invoice."""
        for move in self.filtered(lambda m: m.move_type == "out_invoice" and not m.x4u_delivery_ids):
            products = move.invoice_line_ids.filtered(
                lambda line: line.display_type == "product" and line.product_id.is_storable and not line.sale_line_ids
            ).product_id
            if not products:
                continue
            pickings = self.env["stock.picking"].sudo().search([
                ("company_id", "=", move.company_id.id),
                ("state", "=", "done"),
                ("picking_type_code", "=", "outgoing"),
                ("partner_id.commercial_partner_id", "=", move.commercial_partner_id.id),
                ("move_ids.product_id", "in", products.ids),
                ("move_ids.sale_line_id", "=", False),
            ]).filtered(lambda p: not p.x4u_invoice_ids)
            if len(pickings) == 1:
                move.sudo().x4u_linked_delivery_ids = pickings

    def _post(self, soft=True):
        posted = super()._post(soft)
        posted._x4u_link_delivery_by_hand()
        return posted

    def action_x4u_view_deliveries(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("stock.action_picking_tree_all")
        action["domain"] = [("id", "in", self.x4u_delivery_ids.ids)]
        action["context"] = {"create": False}
        return action


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def _x4u_deliveries_by_hand(self):
        """The delivery notes made by hand to this customer with the order's number in Source Document."""
        self.ensure_one()
        if not self.name or self.state != "sale":
            return self.env["stock.picking"]
        pickings = self.env["stock.picking"].sudo().search([
            ("company_id", "=", self.company_id.id),
            ("picking_type_code", "=", "outgoing"),
            ("sale_id", "=", False),
            ("origin", "ilike", self.name),
        ])
        return pickings.filtered(
            lambda p: self.name in p._x4u_origin_names()
            and p.partner_id.commercial_partner_id in (self.partner_id.commercial_partner_id, self.env["res.partner"])
        )


class StockPicking(models.Model):
    _inherit = "stock.picking"

    x4u_invoice_ids = fields.Many2many(
        "account.move", string="Tax Invoices", compute="_compute_x4u_invoice_ids", search="_search_x4u_invoice_ids",
    )
    x4u_linked_invoice_ids = fields.Many2many(
        "account.move", "x4u_invoice_delivery_rel", "picking_id", "move_id", string="Tax Invoices Added by Hand", copy=False,
    )
    x4u_invoice_names = fields.Char(
        string="Tax Invoice", compute="_compute_x4u_invoice_ids", help="The confirmed tax invoice of these goods.",
    )
    x4u_customer_po = fields.Char(
        string="PO Number", compute="_compute_x4u_customer_po", inverse="_inverse_x4u_customer_po", search="_search_x4u_customer_po",
        help="The customer's PO (LPO), from the sales order or the tax invoice. Typed here when they have none.",
    )
    x4u_customer_po_typed = fields.Char(copy=False)
    x4u_po_from_order = fields.Boolean(compute="_compute_x4u_customer_po")

    def _x4u_origin_names(self):
        self.ensure_one()
        return re.split(r"[\s,;/]+", self.origin or "")

    def _x4u_reference_orders(self):
        """The sales orders of a delivery note: its own, or the one typed in Source Document."""
        self.ensure_one()
        picking = self.sudo()
        orders = picking.sale_id | picking.move_ids.sale_line_id.order_id
        if not orders and picking.origin:
            found = self.env["sale.order"].sudo().search([
                ("name", "in", [name for name in picking._x4u_origin_names() if name]),
                ("company_id", "=", picking.company_id.id),
                ("state", "=", "sale"),
            ])
            orders = found.filtered(
                lambda o: picking.partner_id.commercial_partner_id in (o.partner_id.commercial_partner_id, self.env["res.partner"])
            )
        return orders

    @api.depends("move_ids.sale_line_id.invoice_lines.parent_state", "origin", "partner_id", "sale_id", "x4u_linked_invoice_ids.state")
    def _compute_x4u_invoice_ids(self):
        for picking in self:
            invoices = self.env["account.move"]
            if picking.picking_type_code == "outgoing":
                # The invoices of the goods: the advance tax invoice of a down payment is not one of them.
                lines = picking.sudo().move_ids.sale_line_id
                if not lines:
                    lines = picking._x4u_reference_orders().order_line
                invoices = lines.filtered(lambda line: not line.is_downpayment).invoice_lines.move_id
                invoices = (invoices | picking.sudo().x4u_linked_invoice_ids).filtered(
                    lambda m: m.move_type == "out_invoice" and m.state != "cancel"
                ).sorted("id")
            picking.x4u_invoice_ids = invoices
            picking.x4u_invoice_names = _join(invoices.filtered(lambda m: m.state == "posted").mapped("name"))

    @api.model
    def _search_x4u_invoice_ids(self, operator, value):
        """By the invoice's number."""
        if operator not in ("ilike", "like", "=", "=ilike", "in") or not value:
            return [("id", "=", 0)]
        field = "id" if operator == "in" or isinstance(value, int) else "name"
        invoices = self.env["account.move"].sudo().search([(field, operator, value), ("move_type", "=", "out_invoice")])
        return [("id", "in", invoices.x4u_delivery_ids.ids)]

    @api.depends("sale_id.client_order_ref", "origin", "partner_id", "x4u_customer_po_typed", "x4u_invoice_ids.x4u_customer_po_typed")
    def _compute_x4u_customer_po(self):
        for picking in self:
            po = False
            if picking.picking_type_code == "outgoing":
                po = _join(picking._x4u_reference_orders().mapped("client_order_ref")) or _join(
                    picking.sudo().x4u_invoice_ids.mapped("x4u_customer_po_typed")
                )
            picking.x4u_po_from_order = bool(po)
            picking.x4u_customer_po = po or picking.x4u_customer_po_typed

    def _inverse_x4u_customer_po(self):
        for picking in self.filtered(lambda p: not p.x4u_po_from_order):
            picking.x4u_customer_po_typed = picking.x4u_customer_po

    @api.model
    def _search_x4u_customer_po(self, operator, value):
        by_hand = self.browse()
        if value:
            for order in self.env["sale.order"].sudo().search([("client_order_ref", operator, value), ("state", "=", "sale")]):
                by_hand |= order._x4u_deliveries_by_hand()
            invoices = self.env["account.move"].sudo().search([("x4u_customer_po_typed", operator, value)])
            by_hand |= invoices.x4u_delivery_ids
        return expression.OR([
            [("x4u_customer_po_typed", operator, value)],
            [("sale_id.client_order_ref", operator, value)],
            [("move_ids.sale_line_id.order_id.client_order_ref", operator, value)],
            [("id", "in", by_hand.ids)],
        ])

    def action_x4u_view_invoices(self):
        self.ensure_one()
        invoices = self.x4u_invoice_ids
        action = {
            "type": "ir.actions.act_window", "name": _("Tax Invoice"), "res_model": "account.move",
            "view_mode": "list,form", "domain": [("id", "in", invoices.ids)], "context": {"create": False},
        }
        if len(invoices) == 1:
            action.update({"view_mode": "form", "res_id": invoices.id})
        return action
