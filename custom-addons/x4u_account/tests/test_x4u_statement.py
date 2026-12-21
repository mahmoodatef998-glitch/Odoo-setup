import io
from datetime import date

from openpyxl import load_workbook

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools.safe_eval import safe_eval

from odoo.addons.x4u_account.hooks import _account


@tagged("post_install", "-at_install")
class TestX4uStatement(TransactionCase):
    """Spec §31: the statement of account, open on a day or with the movements of a period."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        Journal = cls.env["account.journal"]
        cls.journal = Journal.search([("type", "=", "general"), *Journal._check_company_domain(cls.company)], limit=1)
        cls.customers, cls.cash = _account(cls.env, cls.company, "133001"), _account(cls.env, cls.company, "131116")
        Account = cls.env["account.account"]
        own = Account._check_company_domain(cls.company)
        cls.suppliers = Account.search([("account_type", "=", "liability_payable"), *own], limit=1)
        cls.income = Account.search([("account_type", "=", "income"), *own], limit=1)
        cls.partner = cls.env["res.partner"].create({"name": "ZQX Statement"})

    def _entry(self, day, debit, credit, amount, due=False, label="zqx"):
        own = {"name": label, "partner_id": self.partner.id, "date_maturity": due}
        move = self.env["account.move"].create({
            "journal_id": self.journal.id, "date": day, "ref": label,
            "line_ids": [
                Command.create({**own, "account_id": debit.id, "debit": amount}),
                Command.create({**own, "account_id": credit.id, "credit": amount}),
            ],
        })
        move.action_post()
        return move.line_ids.filtered("debit"), move.line_ids.filtered("credit")

    def _wizard(self, day, **values):
        return self.env["x4u.statement"].create({"partner_ids": [Command.set(self.partner.ids)], "date_to": day, **values})

    def _history(self):
        """1,000 on 10 July due 10 August, 400 on 1 September due 30 September; 250 paid on 20 August for the first,
        100 paid on 5 September for no invoice."""
        first, _credit = self._entry(date(2026, 7, 10), self.customers, self.income, 1000.0, date(2026, 8, 10), label="inv 1")
        self._entry(date(2026, 9, 1), self.customers, self.income, 400.0, date(2026, 9, 30), label="inv 2")
        _debit, paid = self._entry(date(2026, 8, 20), self.cash, self.customers, 250.0, label="pay 1")
        self._entry(date(2026, 9, 5), self.cash, self.customers, 100.0, label="pay 2")
        (first | paid).reconcile()

    def test_open(self):
        self._history()
        [statement] = self._wizard(date(2026, 9, 15))._x4u_statements()
        self.assertEqual([(r["amount"], r["paid"], r["left"]) for r in statement["bills"]], [(1000, 250, 750), (400, 0, 400)])
        self.assertEqual([(r["days"], r["overdue"]) for r in statement["bills"]], [(67, 36), (14, 0)])
        # The payment without an invoice is in a table of its own; the one allocated is not.
        self.assertEqual([r["left"] for r in statement["credits"]], [-100])
        self.assertEqual([amount for _label, amount in statement["ages"]], [400, 0, 750, 0])
        self.assertEqual((statement["balance"], statement["total_overdue"]), (1050, 650))

        # As it was before the payments: the first invoice open in full, the second not made yet.
        [statement] = self._wizard(date(2026, 8, 15))._x4u_statements()
        self.assertEqual([r["left"] for r in statement["bills"]], [1000])
        self.assertEqual((statement["credits"], statement["balance"], statement["total_overdue"]), ([], 1000, 1000))
        # Due today is not overdue.
        [statement] = self._wizard(date(2026, 8, 10))._x4u_statements()
        self.assertEqual(statement["total_overdue"], 0)
        with self.assertRaises(UserError):
            self._wizard(date(2026, 7, 1))._x4u_statements()

    def test_activity(self):
        self._history()
        wizard = self._wizard(date(2026, 9, 30), kind="activity", date_from=date(2026, 8, 1))
        [statement] = wizard._x4u_statements()
        self.assertEqual(statement["opening"], 1000)
        self.assertEqual(
            [(r["charge"], r["payment"], r["balance"]) for r in statement["movements"]],
            [(0, 250, 750), (400, 0, 1150), (0, 100, 1050)],
        )
        self.assertEqual((statement["closing"], statement["balance"]), (1050, 1050))
        wizard.date_from = False
        with self.assertRaises(UserError):
            wizard._x4u_statements()

    def test_supplier(self):
        self._entry(date(2026, 8, 1), self.income, self.suppliers, 300.0, date(2026, 8, 31), label="bill")
        self._entry(date(2026, 8, 9), self.suppliers, self.cash, 120.0, label="paid")
        [statement] = self._wizard(date(2026, 9, 1), side="supplier")._x4u_statements()
        self.assertEqual((statement["total_bills"], statement["total_credits"], statement["balance"]), (300, 120, 180))

    def test_foreign_currency(self):
        usd = self.env.ref("base.USD")
        usd.active = True
        own = {"currency_id": usd.id, "partner_id": self.partner.id}
        move = self.env["account.move"].create({
            "journal_id": self.journal.id, "date": date(2026, 8, 1),
            "line_ids": [
                Command.create({**own, "account_id": self.customers.id, "debit": 3672.5, "amount_currency": 1000}),
                Command.create({**own, "account_id": self.income.id, "credit": 3672.5, "amount_currency": -1000}),
            ],
        })
        move.action_post()
        self._entry(date(2026, 8, 2), self.customers, self.income, 50.0)
        statements = self._wizard(date(2026, 9, 1))._x4u_statements()
        self.assertEqual([(s["currency"], s["balance"]) for s in statements], [(self.company.currency_id, 50), (usd, 1000)])
        # One running balance, in the currency of the books.
        [statement] = self._wizard(date(2026, 9, 1), kind="activity", date_from=date(2026, 8, 1))._x4u_statements()
        self.assertEqual((statement["currency"], statement["closing"]), (self.company.currency_id, 3722.5))

    def test_pending_cheque(self):
        self._entry(date(2026, 8, 1), self.customers, self.income, 500.0)
        payment = self.env["account.payment"].create({
            "payment_type": "inbound", "partner_type": "customer", "partner_id": self.partner.id, "amount": 200.0,
            "journal_id": self.company.x4u_pdc_received_journal_id.id, "date": date(2026, 8, 5),
            "x4u_cheque_number": "000123", "x4u_cheque_date": date(2026, 10, 1),
        })
        payment.action_post()
        [statement] = self._wizard(date(2026, 9, 1))._x4u_statements()
        self.assertEqual([(c["number"], c["amount"]) for c in statement["cheques"]], [("000123", 200)])
        self.assertEqual((statement["total_cheques"], statement["balance"]), (200, 300))
        # Before it was given.
        [statement] = self._wizard(date(2026, 8, 2))._x4u_statements()
        self.assertEqual((statement["cheques"], statement["balance"]), ([], 500))

    def test_files(self):
        self._history()
        wizard = self._wizard(date(2026, 9, 15))
        self.assertEqual(wizard._x4u_file_name(), "Statement - ZQX Statement - 15-09-2026")
        Report = self.env["ir.actions.report"]
        html = Report._render_qweb_html("x4u_account.x4u_statement_report", wizard.ids)[0].decode()
        for text in ("ZQX Statement", "Payments Not Allocated to an Invoice", "1,050.00", "15/09/2026", "61 - 90 days"):
            self.assertIn(text, html)
        content, kind = Report._render("x4u_account.x4u_statement_xlsx", wizard.ids, data={})
        self.assertEqual(kind, "xlsx")
        rows = load_workbook(io.BytesIO(content)).active.iter_rows(values_only=True)
        self.assertIn(1050, [value for row in rows for value in row])

    def test_open_from_the_ledger(self):
        self._history()
        action = self.env["x4u.statement"].x4u_open({
            "domain": [("partner_id", "=", self.partner.id)], "side": "", "date_from": "2026-08-01", "date_to": "2026-08-31",
        })
        context = action["context"]
        self.assertEqual(context["default_partner_ids"], self.partner.ids)
        self.assertEqual((context["default_side"], context["default_kind"]), ("customer", "activity"))
        wizard = self.env["x4u.statement"].with_context(**context).create({})
        self.assertEqual((wizard.partner_ids, wizard.date_from), (self.partner, date(2026, 8, 1)))
        # From a contact.
        wizard = self.env["x4u.statement"].with_context(active_model="res.partner", active_ids=self.partner.ids).create({})
        self.assertEqual((wizard.partner_ids, wizard.side), (self.partner, "customer"))

    def test_items(self):
        Line = self.env["account.move.line"]
        for name in ("x4u_item_sold_action", "x4u_item_bought_action"):
            action = self.env.ref("x4u_account.%s" % name)
            Line.search(safe_eval(action.domain), limit=1)
            self.assertIn('name="product_id"', Line.get_view(action.view_id.id, "list")["arch"])
