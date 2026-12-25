from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, tagged

from .common import X4uJobOrderCommon


@tagged("post_install", "-at_install")
class TestDirectSale(X4uJobOrderCommon):
    """Spec §0.19 (the user, 2026-12-22): a material in stock is sold directly, a generator is not."""

    def _direct(self, product=None, quantity=1, price=1000, user=None, **values):
        return (
            self.env["sale.order"]
            .with_user(user or self.salesman)
            .create(
                {
                    "partner_id": self.customer.id,
                    "warehouse_id": self.warehouse.id,
                    "x4u_sale_type": "direct",
                    "order_line": [
                        Command.create(
                            {"product_id": (product or self.engine).id, "product_uom_qty": quantity, "price_unit": price}
                        )
                    ],
                    **values,
                }
            )
        )

    def _requests(self, product):
        return self.env["purchase.request.line"].search([("product_id", "=", product.id), ("cancelled", "=", False)])

    def test_salesperson_sells_from_stock(self):
        self._stock(self.engine, 1)
        lot = self._lots(self.engine)
        order = self._direct()
        order.action_x4u_confirm_direct()
        self.assertEqual(order.state, "sale")
        self.assertEqual(order.x4u_stage, "confirmed")
        self.assertFalse(order.sudo().x4u_job_ids, "no Job Order")
        self.assertFalse(order.sudo().mrp_production_ids)
        self.assertFalse(self._requests(self.engine), "nothing is bought")
        self.assertFalse(order.sudo().x4u_proforma_ids, "no PI")
        picking = order.sudo().picking_ids
        self.assertEqual(picking.state, "assigned")
        self.assertEqual(picking.move_line_ids.lot_id, lot)
        picking.move_ids.picked = True
        picking.with_user(self.storekeeper).button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(self.engine.qty_available, 0)
        self.assertEqual(order.sudo().invoice_status, "to invoice")
        order.sudo().action_x4u_create_tax_invoice()
        self.assertEqual(order.sudo().invoice_ids.state, "posted")

    def test_not_in_stock_is_refused(self):
        self._stock(self.engine, 1)
        order = self._direct(quantity=2)
        with self.assertRaisesRegex(UserError, "2 sold, 1 free"):
            order.action_x4u_confirm_direct()
        self.assertEqual(order.state, "draft")
        self.assertFalse(self._requests(self.engine))

    def test_two_lines_of_one_product_are_added_up(self):
        self._stock(self.engine, 1)
        line = {"product_id": self.engine.id, "product_uom_qty": 1, "price_unit": 1000}
        order = self._direct(order_line=[Command.create(line), Command.create(line)])
        with self.assertRaisesRegex(UserError, "2 sold, 1 free"):
            order.action_x4u_confirm_direct()

    def test_sold_once_only(self):
        self._stock(self.engine, 1)
        self._direct().action_x4u_confirm_direct()
        with self.assertRaisesRegex(UserError, "1 sold, 0 free"):
            self._direct().action_x4u_confirm_direct()

    def test_price_is_needed(self):
        self._stock(self.engine, 1)
        with self.assertRaisesRegex(UserError, "the price of"):
            self._direct(price=0).action_x4u_confirm_direct()
        self._lots(self.engine).sudo().standard_price = 50000
        self.engine.sudo().standard_price = 50000
        with self.assertRaisesRegex(UserError, "the price of"):
            self._direct(price=1).action_x4u_confirm_direct()

    def test_no_generator(self):
        with self.assertRaises(ValidationError):
            self._direct(self.variant)

    def test_type_is_chosen_on_the_quotation(self):
        self._stock(self.engine, 1)
        order = self._direct(x4u_sale_type="generator")
        with self.assertRaises(UserError):
            order.action_x4u_confirm_direct()
        order.x4u_sale_type = "direct"
        order.action_x4u_confirm_direct()
        with self.assertRaises(UserError):
            order.x4u_sale_type = "generator"

    def test_who_confirms(self):
        self._stock(self.engine, 1)
        order = self._direct()
        with self.assertRaises(AccessError):
            order.with_user(self.storekeeper).action_x4u_confirm_direct()
        with self.assertRaises(AccessError):
            # Odoo's Confirm stays the Accountant's.
            order.action_confirm()

    def test_paid_before_delivery_waits_for_the_payment(self):
        self._stock(self.engine, 1)
        term = self.env["account.payment.term"].create({"name": "X4U Test Before", "x4u_pay_before_delivery": True})
        order = self._direct(payment_term_id=term.id)
        order.action_x4u_confirm_direct()
        picking = order.sudo().picking_ids
        self.assertEqual(picking.state, "assigned")
        picking.move_ids.picked = True
        with self.assertRaisesRegex(UserError, "paid before delivery"):
            picking.button_validate()

    def test_job_order_part_is_bought_again(self):
        self._stock(self.engine, 1)
        self._sell()
        self.assertFalse(self._requests(self.engine), "the Job Order counts on the one in stock")
        order = self._direct()
        order.action_x4u_confirm_direct()
        self.assertEqual(order.sudo().picking_ids.state, "assigned")
        self.assertEqual(sum(self._requests(self.engine).mapped("product_qty")), 1, "another one for the Job Order")

    def test_generator_order_is_unchanged(self):
        order, production = self._sell()
        self.assertEqual(order.x4u_sale_type, "generator")
        self.assertTrue(production)

    def test_form(self):
        self._stock(self.engine, 1)
        self.engine.product_tmpl_id.sale_ok = False
        form = Form(self.env["sale.order"].with_user(self.salesman).with_context(default_x4u_sale_type="direct"))
        form.partner_id = self.customer
        with form.order_line.new() as line:
            line.product_id = self.engine
            line.price_unit = 1000
        order = form.save()
        self.assertEqual(order.x4u_sale_type, "direct")
        order.action_x4u_confirm_direct()
        self.assertEqual(order.state, "sale")
        catalog = self.env["product.product"].search(self._direct()._get_product_catalog_domain())
        self.assertNotIn(self.variant, catalog)

    def test_no_generator_terms(self):
        template = self.env["sale.order.template"].create(
            {
                "name": "X4U Test Generator Supply",
                "note": "<p>12 months warranty</p>",
                "sale_order_template_option_ids": [Command.create({"product_id": self.body_open.id})],
            }
        )
        self.env.company.sale_order_template_id = template
        form = Form(self.env["sale.order"].with_user(self.salesman))
        form.partner_id = self.customer
        with form.order_line.new() as line:
            line.product_id = self.engine
            line.price_unit = 1000
        self.assertIn("warranty", str(form.note))
        form.x4u_sale_type = "direct"
        order = form.save()
        self.assertFalse(order.sale_order_template_id)
        self.assertFalse(order.note)
        self.assertFalse(order.sale_order_option_ids)
        self.assertEqual(order.order_line.product_id, self.engine)
        with Form(order) as form:
            form.x4u_sale_type = "generator"
        self.assertEqual(order.sale_order_template_id, template)
        self.assertIn("warranty", str(order.note))
        self.assertEqual(order.sale_order_option_ids.product_id, self.body_open)
        self.assertEqual(order.order_line.product_id, self.engine, "the lines stay")
        self.assertFalse(self._direct().note)
