import io
import json
import zipfile
from unittest.mock import patch

from odoo import Command, http
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools.misc import xlsxwriter
from odoo.tools.pdf import PdfFileReader

from odoo.addons.x4u_account.models import x4u_list_download

COLUMNS = [
    {"name": "date"},
    {"name": "account_id"},
    {"name": "partner_id"},
    {"name": "name", "label": "Label"},
    {"name": "debit", "sum": True},
    {"name": "credit", "sum": True},
]


@tagged("post_install", "-at_install")
class TestX4uListDownload(HttpCase):
    """Spec §29: a list that is a report, in PDF or Excel as it is on the screen."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.accountant = new_test_user(cls.env, "x4u_dl_accountant", groups="account.group_account_invoice")
        cls.employee = new_test_user(cls.env, "x4u_dl_employee", groups="base.group_user")
        cls.partner = cls.env["res.partner"].create({"name": "X4U DL مورد"})
        accounts = cls.env["account.account"].search(
            [("company_ids", "in", cls.env.company.id), ("account_type", "=", "expense")], limit=2
        )
        journal = cls.env["account.journal"].search(
            [("type", "=", "general"), ("company_id", "=", cls.env.company.id)], limit=1
        )
        cls.moves = cls.env["account.move"].create([
            {
                "journal_id": journal.id,
                "date": "2026-11-%02d" % day,
                "line_ids": [
                    Command.create({
                        "account_id": accounts[0].id, "partner_id": cls.partner.id, "name": label, "debit": amount,
                    }),
                    Command.create({
                        "account_id": accounts[1].id, "partner_id": cls.partner.id, "name": label, "credit": amount,
                    }),
                ],
            }
            for day, label, amount in ((5, "=1+1", 1250.5), (20, "دفعة", 0.1), (21, "Third", 0.2))
        ])

    def _params(self, **values):
        return {
            "model": "account.move.line",
            "title": "General Ledger",
            "domain": [("move_id", "in", self.moves.ids)],
            "columns": COLUMNS,
            "groupby": ["account_id"],
            **values,
        }

    def _table(self, user=None, **values):
        return self.env["x4u.list.download"].with_user(user or self.accountant)._x4u_table(self._params(**values))

    def test_groups_and_totals(self):
        table = self._table()
        self.assertEqual(table["count"], 6)
        groups = [row for row in table["rows"] if not row["line"]]
        self.assertEqual([group["count"] for group in groups], [3, 3])
        self.assertEqual(sorted(group["cells"][4]["text"] for group in groups), ["0.00", "1,250.80"])
        self.assertEqual([table["total"][4]["value"], table["total"][5]["value"]], [1250.8, 1250.8])
        self.assertEqual(table["lead"], 4)

    def test_totals_only_and_selected_lines(self):
        table = self._table(totals=True)
        self.assertEqual([row["line"] for row in table["rows"]], [False, False])
        self.assertEqual(table["total"][4]["text"], "1,250.80")
        line = self.moves[0].line_ids.filtered("debit")
        table = self._table(ids=line.ids, groupby=[])
        self.assertEqual(table["count"], 1)
        self.assertEqual(table["rows"][0]["cells"][0]["text"], "05/11/2026")

    def test_selected_groups(self):
        """Spec §29 D8: the box of a group sends its domain, without the lines unticked one by one."""
        account, other = self.moves.line_ids.account_id
        out = self.moves[0].line_ids.filtered(lambda line: line.account_id == account)
        whole = [("move_id", "in", self.moves.ids)]
        table = self._table(domain=[
            "|", "&", "&", *whole, ("account_id", "=", account.id), ("id", "not in", out.ids),
            "&", *whole, ("account_id", "=", other.id),
        ])
        self.assertEqual(table["count"], 5)
        self.assertEqual([row["count"] for row in table["rows"] if not row["line"]], [2, 3])

    def test_rights(self):
        Download = self.env["x4u.list.download"]
        with self.assertRaises(AccessError):
            self._table(user=self.employee)
        # A model that is not a report, also for the Administrator.
        with self.assertRaises(AccessError):
            self._table(user=self.env.ref("base.user_admin"), model="res.users", columns=[{"name": "login"}])
        self.assertIn("account.move.line", Download.with_user(self.accountant)._x4u_allowed_models())
        self.assertNotIn("account.move.line", Download.with_user(self.employee)._x4u_allowed_models())

    def test_unknown_columns(self):
        table = self._table(columns=COLUMNS + [{"name": "not_a_field"}], groupby=["not_a_field"])
        self.assertEqual(len(table["columns"]), len(COLUMNS))
        with self.assertRaises(UserError):
            self._table(columns=[{"name": "not_a_field"}])

    def test_excel(self):
        table = self._table()
        output = io.BytesIO()
        with xlsxwriter.Workbook(output, {"in_memory": True}) as workbook:
            self.env["x4u.list.download"]._x4u_xlsx(workbook, table)
        with zipfile.ZipFile(output) as book:
            sheet = book.read("xl/worksheets/sheet1.xml").decode()
            strings = book.read("xl/sharedStrings.xml").decode()
        # A label that starts with "=" is a text, never a formula.
        self.assertIn("=1+1", strings)
        self.assertNotIn("<f>", sheet)
        self.assertIn("<v>1250.5</v>", sheet)
        self.assertIn("دفعة", strings)

    def test_pdf_in_parts(self):
        """A long list is printed in parts, its pages numbered as one file."""
        Download = self.env["x4u.list.download"].with_user(self.accountant)
        with patch.object(x4u_list_download, "PDF_PART_ROWS", 4):
            content = Download._x4u_pdf(self._table())
        pages = PdfFileReader(io.BytesIO(content), strict=False).pages
        self.assertEqual(len(pages), 2)
        for number, page in enumerate(pages, start=1):
            footer = page["/Contents"][-1].get_object().get_data().decode("latin-1")
            self.assertIn("(Page %s of 2)" % number, footer)
            self.assertIn("(6 lines)", footer)

    def test_pdf_limit(self):
        with patch.object(x4u_list_download, "PDF_MAX_LINES", 5):
            with self.assertRaises(UserError):
                self._table(file_type="pdf")
            self.assertEqual(self._table(file_type="xlsx")["count"], 6)
            self.assertEqual(self._table(file_type="pdf", totals=True)["count"], 6)

    def test_download(self):
        """What the button sends, and the file it gets."""
        self.authenticate("x4u_dl_accountant", "x4u_dl_accountant")
        for file_type, start in (("pdf", b"%PDF"), ("xlsx", b"PK")):
            response = self.url_open("/x4u_account/list_download", data={
                "csrf_token": http.Request.csrf_token(self),
                "data": json.dumps(self._params(file_type=file_type, title="General / Ledger")),
            })
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.content.startswith(start))
            self.assertIn("General%20Ledger%20", response.headers["Content-Disposition"])
            self.assertTrue(response.headers["Content-Disposition"].endswith("." + file_type))
