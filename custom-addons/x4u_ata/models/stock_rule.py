from odoo import models

from .product_template import finished_values


class StockMove(models.Model):
    _inherit = "stock.move"

    def _prepare_procurement_values(self):
        """Five panels sold are five manufacturing orders: each has its serial, its parts, its cost
        and its signatures."""
        values = super()._prepare_procurement_values()
        if self.product_id.tracking == "serial" and finished_values(self.env, self.product_id.categ_id):
            values["batch_size"] = 1
        return values


class StockRule(models.Model):
    _inherit = "stock.rule"

    def _make_mo_get_domain(self, procurement, bom):
        """One more panel on the order opens its own manufacturing order, never a bigger one."""
        if procurement.values.get("batch_size") == 1:
            return [("id", "=", False)]
        return super()._make_mo_get_domain(procurement, bom)
