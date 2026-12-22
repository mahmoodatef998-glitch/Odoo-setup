from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestKeptInStock(TransactionCase):
    """Spec §11 (the pilot, 2026-12-22): CANOPY FOR PERKINS was typed into a PO line, received, and never
    reached the stock. Goods bought are counted in the stock, or the order / receipt says why not."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env["res.partner"].create({"name": "X4U Kept In Stock Vendor", "supplier_rank": 1})
        cls.loose = cls.env["product.product"].create({"name": "X4U Loose Canopy", "type": "consu"})
        cls.part = cls.env["product.product"].create(
            {"name": "X4U Counted Part", "is_storable": True, "categ_id": cls.env.ref("x4u_setup_base.categ_components").id}
        )
        cls.service = cls.env["product.product"].create({"name": "X4U Transport", "type": "service"})

    def _order(self, *products):
        return self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "order_line": [Command.create({"product_id": p.id, "product_qty": 1, "price_unit": 100}) for p in products],
        })

    def test_loose_goods_refused_at_confirm(self):
        order = self._order(self.part, self.loose)
        with self.assertRaisesRegex(UserError, "X4U Loose Canopy: tick Track Inventory"):
            order.button_confirm()
        self.assertEqual(order.state, "draft")

    def test_counted_goods_and_services_pass(self):
        order = self._order(self.part, self.service)
        order.button_confirm()
        self.assertEqual(order.state, "purchase")

    def test_loose_goods_refused_at_receipt(self):
        """A PO confirmed before the rule (PO002 on the pilot) still cannot bring it in uncounted."""
        order = self._order(self.loose)
        with patch.object(type(self.env["product.product"]), "_x4u_check_kept_in_stock", lambda self: None):
            order.button_confirm()  # as before 1.7
        receipt = order.picking_ids
        self.assertTrue(receipt)
        receipt.move_ids.quantity = 1
        receipt.move_ids.picked = True
        receipt.company_id.x4u_receipt_dn_required = False
        with self.assertRaisesRegex(UserError, "Track Inventory"):
            receipt.button_validate()

    def test_new_product_from_the_order_is_counted(self):
        """Create and Edit from the PO line opens the product with Track Inventory on: in All it is
        refused (x4u_account), in a stock category it is saved and counted."""
        product = Form(self.env["product.product"].with_context(default_is_storable=True))
        product.name = "X4U New Canopy"
        product.categ_id = self.env.ref("x4u_setup_base.categ_components")
        product = product.save()
        self.assertTrue(product.is_storable)
        order = self._order(product)
        order.button_confirm()
        self.assertEqual(order.picking_ids.move_ids.product_id, product)
