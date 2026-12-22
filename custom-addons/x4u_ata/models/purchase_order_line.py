from odoo import models


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    def _update_move_date_deadline(self, new_date):
        """As at 4U (x4u_roles): the date of the moves a purchase line feeds is bookkeeping, so the
        Purchasing Officer (Receipts Only) can make an RFQ from a material request."""
        return super(PurchaseOrderLine, self.sudo())._update_move_date_deadline(new_date)
