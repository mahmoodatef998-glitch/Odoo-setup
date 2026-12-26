import base64
import io

from PIL import Image

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAtaLetterhead(TransactionCase):
    """ATA's own picture is on top of everything it prints, with its TRN in its place."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        out = io.BytesIO()
        Image.new("RGB", (40, 6), (0, 71, 171)).save(out, "PNG")
        cls.company = cls.env.company
        cls.company.write(
            {
                "x4u_lh_header": base64.b64encode(out.getvalue()),
                "x4u_lh_name": "ACME PANELS",
                "x4u_lh_contact": "Tel: 000",
                "vat": "100000000000003",
                "external_report_layout_id": cls.env.ref("x4u_reports.report_layout_x4u").view_id.id,
            }
        )

    def _html(self, report, ids):
        return self.env["ir.actions.report"]._render_qweb_html(report, ids)[0].decode()

    def test_documents(self):
        html = self._html("web.preview_externalreport", self.company.ids)
        self.assertIn("o_ata_head", html)
        self.assertRegex(html, r"TRN : *100000000000003")
        self.assertNotIn("Tel: 000", html, "the picture has the contacts")
        self.company.x4u_lh_header = False
        html = self._html("web.preview_externalreport", self.company.ids)
        self.assertNotIn("o_ata_head", html)
        self.assertIn("Tel: 000", html)

    def test_plain_layout_and_accounting_reports(self):
        instance = self.env["mis.report.instance"].search([], limit=1)
        self.assertIn("o_ata_head", self._html("mis_builder.report_mis_report_instance", instance.ids))
        wizard = self.env["trial.balance.report.wizard"].create({"date_from": "2026-01-01", "date_to": "2026-12-31"})
        action = wizard._print_report("qweb-pdf")
        html = self.env["ir.actions.report"]._render_qweb_html(action["report_name"], wizard.ids, data=action["data"])[0]
        self.assertIn("o_ata_head", html.decode())

    def test_lists(self):
        table = {"title": "T", "company": self.company, "filters": [], "printed_on": "today"}
        html = str(self.env["ir.qweb"]._render("x4u_account.x4u_list_document_head", {"table": table}))
        self.assertIn("o_ata_head", html)

    def test_report_names(self):
        """No report of ATA is called 4U, and the Monthly P&L of the year is not made twice."""
        from odoo.addons.x4u_account.hooks import _budget_report, _monthly_pl

        Instance = self.env["mis.report.instance"]
        first = _monthly_pl(self.env, self.company)
        _budget_report(self.env, self.company)
        self.assertFalse(Instance.search([("name", "=like", "4U %")]))
        self.assertTrue(first.name.startswith("ATA Monthly P&L"))
        count = Instance.search_count([])
        self.assertEqual(_monthly_pl(self.env, self.company), first)
        _budget_report(self.env, self.company)
        self.assertEqual(Instance.search_count([]), count)
