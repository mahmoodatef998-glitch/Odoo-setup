import base64
import io

from PIL import Image

from odoo import Command, fields
from odoo.tests import tagged

from .test_x4u_references import X4uReferencesCase


@tagged("post_install", "-at_install")
class TestX4uDesign(X4uReferencesCase):
    """x4u_sale spec §12: the tax invoice and the delivery note in the look of the 4U quotation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        out = io.BytesIO()
        Image.new("RGB", (8, 4), (30, 42, 59)).save(out, "PNG")
        cls.company.write(
            {
                "external_report_layout_id": cls.env.ref("x4u_reports.external_layout_x4u").id,
                "x4u_lh_name": "ACME TRADING (FZC)",
                "x4u_lh_logo": base64.b64encode(out.getvalue()),
            }
        )
        cls.customer.write({"street": "Area 13", "city": "Sharjah", "country_id": cls.env.ref("base.ae").id})
        cls.service = cls.env["product.product"].create(
            {"name": "X4U Test Design Service", "type": "service", "default_code": "SRV-1"}
        )

    def _html(self, report, record):
        return self.env["ir.actions.report"]._render_qweb_html(report, record.ids)[0].decode()

    def _invoice(self, **values):
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.customer.id,
                "invoice_date": fields.Date.to_date("2026-12-09"),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": self.service.id,
                            "name": "[SRV-1] Panel testing\nAt our workshop",
                            "quantity": 2,
                            "price_unit": 1500.0,
                            "tax_ids": [Command.clear()],
                        }
                    )
                ],
                **values,
            }
        )
        invoice.action_post()
        return invoice

    def test_invoice(self):
        invoice = self._invoice()
        invoice.x4u_customer_po = "LPO-77"
        html = self._html("account.report_invoice", invoice)
        for text in ("o_x4u_doc_title", "Bill To", "Area 13, Sharjah", "09/12/2026", "LPO-77", "3,000.00", "SRV-1"):
            self.assertIn(text, html)
        self.assertIn("ACME TRADING (FZC)", html)
        # Odoo's own page is not printed beside it.
        self.assertNotIn('name="invoice_line_table"', html)
        self.assertNotIn('id="informations"', html)
        values = invoice.invoice_line_ids._x4u_print_values()
        self.assertEqual((values["title"], values["code"], values["body"]), ("Panel testing", "SRV-1", ["At our workshop"]))
        self.assertEqual((values["quantity"], values["price"], values["amount"]), ("2", "1,500.00", "3,000.00"))

    def test_invoice_in_dollars_shows_dirhams(self):
        usd = self.env.ref("base.USD")
        usd.active = True
        invoice = self._invoice(currency_id=usd.id)
        values = invoice.invoice_line_ids._x4u_print_values()
        self.assertEqual(float(values["amount_company"].replace(",", "")), abs(invoice.invoice_line_ids.balance))
        self.assertIn(values["amount_company"], self._html("account.report_invoice", invoice))

    def test_credit_note_names_its_invoice(self):
        invoice = self._invoice()
        credit = invoice._reverse_moves([{"invoice_date": invoice.invoice_date}])
        credit.action_post()
        html = self._html("account.report_invoice", credit)
        self.assertIn("Credit Note No.", html)
        self.assertIn("Against Invoice", html)
        self.assertIn(invoice.name, html)

    def test_delivery_note(self):
        picking = self._delivery(origin="S-DESIGN")
        picking.x4u_customer_po = "LPO-78"
        # Odoo's Note of a transfer is internal: never on the customer's paper.
        picking.note = "Internal remark"
        html = self._html("stock.report_deliveryslip", picking)
        for text in ("o_x4u_doc_title", "Deliver To", "S-DESIGN", "LPO-78", self.part.name, "Received By"):
            self.assertIn(text, html)
        self.assertNotIn("Internal remark", html)
        self.assertNotIn('name="stock_move_line_table"', html)
        row = picking._x4u_print_rows()[0]
        self.assertEqual((row["title"], row["delivered"], row["short"]), (self.part.name, "1", False))

    def test_other_company_keeps_the_standard_page(self):
        self.company.external_report_layout_id = self.env.ref("web.external_layout_standard")
        html = self._html("account.report_invoice", self._invoice())
        self.assertIn('name="invoice_line_table"', html)
        self.assertNotIn("o_x4u_doc_title", html)
        html = self._html("stock.report_deliveryslip", self._delivery())
        self.assertIn('name="stock_move_line_table"', html)
        self.assertNotIn("o_x4u_doc_title", html)
