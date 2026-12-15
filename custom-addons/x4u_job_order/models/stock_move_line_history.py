from odoo import _, fields, models
from odoo.osv import expression

STOCK_USAGES = ("internal", "transit")


class StockMoveLine(models.Model):
    """x4u_job_order §0.17: an item's history - every move of a product or a serial with when it
    came in or went out, for which order, from or to whom, and on which invoice or bill
    (Inventory > Reporting > Moves History, the History button of a serial)."""

    _inherit = "stock.move.line"

    x4u_direction = fields.Selection(
        [("in", "In"), ("out", "Out"), ("internal", "Internal")],
        string="Movement",
        compute="_compute_x4u_history",
        help="In: came into the stock (receipt, opening, return from a customer). Out: left it "
        "(delivery, used on a Job Order, scrapped). Internal: moved between stock locations.",
    )
    x4u_order = fields.Char(
        "Order",
        compute="_compute_x4u_history",
        search="_search_x4u_order",
        help="The sales order, purchase order or Job Order of the move, else its source document.",
    )
    x4u_partner_id = fields.Many2one(
        "res.partner", "Customer / Vendor", compute="_compute_x4u_history"
    )
    x4u_invoice = fields.Char(
        "Invoice / Bill",
        compute="_compute_x4u_history",
        help="The posted customer invoices or vendor bills of the move's order line.",
    )

    def _compute_x4u_history(self):
        for line in self:
            move = line.move_id
            src_in = line.location_id.usage in STOCK_USAGES
            dest_in = line.location_dest_id.usage in STOCK_USAGES
            line.x4u_direction = "in" if dest_in and not src_in else "out" if src_in and not dest_in else "internal"
            sale = move.sale_line_id.order_id
            purchase = move.purchase_line_id.order_id
            production = move.raw_material_production_id or move.production_id
            order = sale or purchase or production
            line.x4u_order = order.name or move.origin or line.picking_id.origin or False
            line.x4u_partner_id = line.picking_partner_id or sale.partner_id or purchase.partner_id
            if sale:
                invoices = move.sale_line_id.invoice_lines.move_id
            elif purchase:
                invoices = move.purchase_line_id.invoice_lines.move_id
            else:
                invoices = self.env["account.move"]
            # A vendor bill by the vendor's invoice number, an invoice by its own.
            names = [m.ref if m.is_purchase_document() and m.ref else m.name for m in invoices if m.state == "posted"]
            line.x4u_invoice = ", ".join(names) or False


    ORDER_PATHS = (
        "move_id.sale_line_id.order_id.name",
        "move_id.purchase_line_id.order_id.name",
        "move_id.raw_material_production_id.name",
        "move_id.production_id.name",
        "move_id.origin",
        "picking_id.origin",
    )

    def _search_x4u_order(self, operator, value):
        if operator not in ("ilike", "=", "like", "=ilike"):
            return NotImplemented
        return expression.OR([[(path, operator, value)] for path in self.ORDER_PATHS])


class StockLot(models.Model):
    _inherit = "stock.lot"

    def action_x4u_history(self):
        """The serial's history: every move it made, oldest first."""
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("stock.stock_move_line_action")
        action.update(
            name=_("History of %s", self.name),
            domain=[("lot_id", "=", self.id)],
            context={"search_default_done": 1, "create": 0},
        )
        return action
