from odoo import Command
from odoo.tests import tagged

from .common import X4uJobOrderCommon


@tagged("post_install", "-at_install")
class TestPartSale(X4uJobOrderCommon):
    """Spec §0.18 (the user, 2026-12-22): an engine sold on its own leaves from stock; it is bought
    only when it is not there."""

    def _sell_part(self, product, quantity=1, **line):
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "warehouse_id": self.warehouse.id,
                "order_line": [
                    Command.create({"product_id": product.id, "product_uom_qty": quantity, "price_unit": 1000, **line})
                ],
            }
        )
        order.action_confirm()
        return order

    def _requested(self, product):
        lines = self.env["purchase.request.line"].search([("product_id", "=", product.id), ("cancelled", "=", False)])
        return sum(lines.mapped("product_qty"))

    def test_in_stock_leaves_from_stock(self):
        self._stock(self.engine, 1)
        lot = self._lots(self.engine)
        order = self._sell_part(self.engine)
        self.assertEqual(self._requested(self.engine), 0, "nothing is bought")
        self.assertFalse(order.x4u_job_ids, "no Job Order for a part")
        picking = order.picking_ids
        self.assertEqual(picking.state, "assigned")
        self.assertEqual(picking.move_line_ids.lot_id, lot)
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(self.engine.qty_available, 0)

    def test_not_in_stock_is_bought(self):
        order = self._sell_part(self.engine)
        self.assertEqual(self._requested(self.engine), 1)
        self.assertEqual(order.picking_ids.state, "confirmed")
        self._stock(self.engine, 1)
        order.picking_ids.action_assign()
        self.assertEqual(order.picking_ids.state, "assigned", "the delivery takes it when it comes in")

    def test_only_the_missing_is_bought(self):
        self._stock(self.engine, 1)
        self._sell_part(self.engine, quantity=3)
        self.assertEqual(self._requested(self.engine), 2)

    def test_part_of_a_job_order_is_bought_again(self):
        self._stock(self.engine, 1)
        _order, production = self._sell()
        self.assertEqual(self._requested(self.engine), 0, "the Job Order counts on the one in stock")
        self._sell_part(self.engine)
        self.assertEqual(self._requested(self.engine), 1, "sold: another one is bought for the Job Order")
        self.assertTrue(production)

    def test_generator_keeps_its_job_order(self):
        order, production = self._sell()
        self.assertTrue(production)
        move = order.picking_ids.move_ids
        self.assertEqual(move.procure_method, "make_to_order")

    def test_chosen_route_stays(self):
        order = self._sell_part(self.engine, route_id=self.env.ref("stock.route_warehouse0_mto").id)
        self.assertEqual(order.picking_ids.move_ids.procure_method, "make_to_order")
