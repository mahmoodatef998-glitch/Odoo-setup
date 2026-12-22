from odoo import _, models
from odoo.exceptions import UserError


class ProductProduct(models.Model):
    _inherit = "product.product"

    def _x4u_check_kept_in_stock(self):
        """Spec §11 (the pilot, 2026-12-22): goods bought are counted in the stock. A product typed straight
        into a PO line was made with Odoo's defaults (Goods, Track Inventory off, category All): it was
        received, but never reached the stock, and its bill waited on Goods Received Not Invoiced."""
        loose = self.filtered(lambda p: p.type == "consu" and not p.is_storable)
        if loose:
            raise UserError(_(
                "%(products)s: tick Track Inventory on the product and choose its category (Generator "
                "Components, Genset Bodies...), so what comes in is counted in the stock and its cost goes "
                "to the inventory. A service (transport, installation) is a Service, not Goods.",
                products=", ".join(loose.mapped("display_name")),
            ))
