from odoo import api, models


class StockWarehouse(models.Model):
    _inherit = "stock.warehouse"

    @api.model_create_multi
    def create(self, vals_list):
        warehouses = super().create(vals_list)
        warehouses._x4u_part_sale_rule()
        return warehouses

    def _x4u_part_sale_rule(self):
        """Spec §0.18: the delivery rule of the parts sold on their own: like Replenish on Order, but
        what is in stock is taken first and only the rest is bought."""
        route = self.env.ref("x4u_job_order.route_part_sale", raise_if_not_found=False)
        if not route:
            return
        for warehouse in self.sudo():
            order_rule = warehouse.mto_pull_id
            if not order_rule or route.rule_ids.filtered(lambda r, w=warehouse: r.picking_type_id.warehouse_id == w):
                continue
            order_rule.copy(
                {"name": "%s: part sale" % warehouse.code, "route_id": route.id, "procure_method": "mts_else_mto", "active": True}
            )
