from odoo import Command, api, models


def finished_values(env, category):
    """A finished product (panel, ATS, load bank) is made to order and kept by its serial: Focus sold
    it without ever receiving it, so its stock went below zero there."""
    finished = env.ref("x4u_ata.categ_finished", raise_if_not_found=False)
    if not finished or str(finished.id) not in (category.parent_path or "").split("/"):
        return {}
    routes = env.ref("mrp.route_warehouse0_manufacture") + env.ref("stock.route_warehouse0_mto")
    return {
        "type": "consu", "is_storable": True, "tracking": "serial", "purchase_ok": False,
        "route_ids": [Command.set(routes.ids)],
    }


class ProductTemplate(models.Model):
    _inherit = "product.template"

    @api.onchange("categ_id")
    def _onchange_x4u_finished(self):
        if not self._origin.id:
            self.update(finished_values(self.env, self.categ_id))

    @api.model_create_multi
    def create(self, vals_list):
        Category = self.env["product.category"]
        return super().create([{**finished_values(self.env, Category.browse(v.get("categ_id"))), **v} for v in vals_list])


class ProductProduct(models.Model):
    _inherit = "product.product"

    @api.onchange("categ_id")
    def _onchange_x4u_finished(self):
        if not self._origin.id:
            self.update(finished_values(self.env, self.categ_id))

    @api.model_create_multi
    def create(self, vals_list):
        # Odoo makes the template itself, with every default already filled in: so before it. A variant
        # of an existing template keeps the template's own values.
        Category = self.env["product.category"]
        return super().create(
            [
                v if v.get("product_tmpl_id") else {**finished_values(self.env, Category.browse(v.get("categ_id"))), **v}
                for v in vals_list
            ]
        )
