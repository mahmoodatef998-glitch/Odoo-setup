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
