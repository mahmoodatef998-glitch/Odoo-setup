from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

TEST_TRN = "100000000000003"  # 15 digits, not a real TRN


@tagged("post_install", "-at_install")
class TestX4uTaxInvoice(TransactionCase):
    """Spec §26 (the go-live review, 2026-12-05): "Tax Invoice" on the print, and a stock product
    invoiced only from its sales order."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        # Not "Tax Invoice" in its name: the print shows it in the address.
        cls.customer = cls.env["res.partner"].create({"name": "X4U Test Title Customer"})
        cls.service = cls.env["product.product"].create(
            {"name": "X4U Test Installation", "type": "service", "list_price": 500.0}
        )
        cls.part = cls.env["product.product"].create(
            {
                "name": "X4U Test Stock Filter",
                "type": "consu",
                "is_storable": True,
                "categ_id": cls.env.ref("x4u_setup_base.categ_spare_parts").id,
                "list_price": 120.0,
            }
        )

    def _move(self, product, move_type="out_invoice", **line):
        return self.env["account.move"].create(
            {
                "move_type": move_type,
                "partner_id": self.customer.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": [
                    Command.create(
                        {"product_id": product.id, "quantity": 1, "price_unit": 100.0, "tax_ids": [Command.clear()], **line}
                    )
                ],
            }
        )

    def _title(self, move):
        html = self.env["ir.actions.report"]._render_qweb_html("account.report_invoice", move.ids)[0]
        return html.decode()

    # T1: the title

    def test_tax_invoice_title_with_a_trn(self):
        self.company.vat = TEST_TRN
        invoice = self._move(self.service)
        self.assertIn("Draft Tax Invoice", self._title(invoice))
        invoice.action_post()
        html = self._title(invoice)
        self.assertIn("Tax Invoice", html)
        self.assertNotIn("Draft Tax Invoice", html)
        self.assertNotRegex(html, r">\s*TAX\s*<", "l10n_ae's own TAX is replaced, not added to")
        refund = self._move(self.service, "out_refund")
        refund.action_post()
        self.assertIn("Tax Credit Note", self._title(refund))

    def test_no_tax_invoice_without_a_trn(self):
        """A company that is not VAT registered issues an invoice, not a tax invoice."""
        self.company.vat = False
        invoice = self._move(self.service)
        invoice.action_post()
        html = self._title(invoice)
        self.assertNotIn("Tax Invoice", html)
        self.assertIn("Invoice", html)

    # T2: a stock product only from its sales order

    def test_stock_product_not_on_a_hand_made_invoice(self):
        invoice = self._move(self.part)  # a draft can be made, it is not confirmed
        with self.assertRaisesRegex(UserError, "X4U Test Stock Filter is a stock product"):
            invoice.action_post()
        self.assertEqual(invoice.state, "draft")
        invoice.invoice_line_ids.product_id = self.service
        invoice.action_post()
        self.assertEqual(invoice.state, "posted")

    def test_stock_product_from_its_sales_order(self):
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "order_line": [Command.create({"product_id": self.part.id, "product_uom_qty": 1, "price_unit": 100.0})],
            }
        )
        invoice = self._move(self.part, sale_line_ids=[Command.set(order.order_line.ids)])
        invoice.action_post()
        self.assertEqual(invoice.state, "posted")

    def test_credit_note_and_code_are_not_blocked(self):
        """A credit note (a price reduction, a return) and code that says so are not blocked."""
        refund = self._move(self.part, "out_refund")
        refund.action_post()
        self.assertEqual(refund.state, "posted")
        invoice = self._move(self.part)
        invoice.with_context(x4u_allow_manual_stock_invoice=True).action_post()
        self.assertEqual(invoice.state, "posted")

    # §32: the delivery note first, then the tax invoice, without a sales order

    def _picking(self, qty=1.0, partner=None, back=False):
        """A delivery note typed by hand (``back``: a return of the customer)."""
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.company.id)], limit=1)
        stock, customers = warehouse.lot_stock_id, self.env.ref("stock.stock_location_customers")
        if not back:
            self.env["stock.quant"]._update_available_quantity(self.part, stock, qty)
        source, dest = (customers, stock) if back else (stock, customers)
        picking = self.env["stock.picking"].create(
            {
                "partner_id": (partner or self.customer).id,
                "picking_type_id": (warehouse.in_type_id if back else warehouse.out_type_id).id,
                "location_id": source.id,
                "location_dest_id": dest.id,
                "move_ids": [
                    Command.create(
                        {
                            "name": self.part.name,
                            "product_id": self.part.id,
                            "product_uom_qty": qty,
                            "product_uom": self.part.uom_id.id,
                            "location_id": source.id,
                            "location_dest_id": dest.id,
                        }
                    )
                ],
            }
        )
        picking.action_confirm()
        picking.move_ids.quantity = qty
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        return picking

    def test_delivered_without_an_order_is_invoiced(self):
        self.part.standard_price = 80.0
        delivery = self._picking()
        cost = delivery.move_ids.stock_valuation_layer_ids.account_move_id.line_ids
        self.assertEqual(sum(cost.mapped("debit")), 80.0, "the delivery note posts the cost")
        invoice = self._move(self.part)
        invoice.action_post()
        self.assertEqual(invoice.state, "posted")
        self.assertFalse(invoice.line_ids.filtered(lambda line: line.display_type == "cogs"), "no second cost")

    def test_a_delivery_is_invoiced_once(self):
        self._picking()
        first, second = self._move(self.part), self._move(self.part)
        with self.assertRaisesRegex(UserError, "no delivery note"):
            (first | second).action_post()
        first.action_post()
        with self.assertRaisesRegex(UserError, "no delivery note"):
            second.action_post()
        first._reverse_moves(cancel=True)  # the first invoice was wrong: a new one can be made
        second.action_post()
        self.assertEqual(second.state, "posted")

    def test_a_delivery_to_another_customer_does_not_count(self):
        self._picking(partner=self.env["res.partner"].create({"name": "X4U Test Other Customer"}))
        with self.assertRaisesRegex(UserError, "no delivery note"):
            self._move(self.part).action_post()

    def test_a_delivery_to_the_customers_address_counts(self):
        site = self.env["res.partner"].create({"name": "Site", "type": "delivery", "parent_id": self.customer.id})
        self._picking(partner=site)
        invoice = self._move(self.part)
        invoice.action_post()
        self.assertEqual(invoice.state, "posted")

    def test_what_came_back_is_not_invoiced(self):
        self._picking(2.0)
        self._picking(1.0, back=True)
        invoice = self._move(self.part)
        invoice.invoice_line_ids.quantity = 2
        with self.assertRaisesRegex(UserError, "no delivery note"):
            invoice.action_post()
        invoice.invoice_line_ids.quantity = 1
        invoice.action_post()
        self.assertEqual(invoice.state, "posted")

    def test_a_delivery_of_an_order_does_not_count(self):
        """What an order delivered is invoiced from the order."""
        delivery = self._picking()
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "order_line": [Command.create({"product_id": self.part.id, "product_uom_qty": 1, "price_unit": 100.0})],
            }
        )
        delivery.move_ids.sale_line_id = order.order_line
        with self.assertRaisesRegex(UserError, "no delivery note"):
            self._move(self.part).action_post()
