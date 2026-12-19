from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools.safe_eval import safe_eval

from odoo.addons.x4u_account.hooks import _account


@tagged("post_install", "-at_install")
class TestX4uLedgerBar(TransactionCase):
    """Spec §30: the parts of the General Ledger (Customers, Suppliers, Bank & Cash, Stock) and the other names."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        Journal = cls.env["account.journal"]
        cls.journal = Journal.search([("type", "=", "general"), *Journal._check_company_domain(company)], limit=1)
        cls.customers, cls.advances = _account(cls.env, company, "133001"), _account(cls.env, company, "216001")
        cls.cash, cls.stock = _account(cls.env, company, "131116"), _account(cls.env, company, "134004")
        Account = cls.env["account.account"]
        cls.suppliers = Account.search(
            [("account_type", "=", "liability_payable"), *Account._check_company_domain(company)], limit=1
        )
        cls.partner = cls.env["res.partner"].create({"name": "ZQX UAE", "x4u_other_names": "ZQX TRADING, QVARNA TRADING"})

    def _entry(self, debit, credit, label, partner=None):
        move = self.env["account.move"].create({
            "journal_id": self.journal.id,
            "date": fields.Date.today(),
            "line_ids": [
                Command.create({"account_id": debit.id, "debit": 10.0, "name": label, "partner_id": partner and partner.id}),
                Command.create({"account_id": credit.id, "credit": 10.0, "name": label, "partner_id": partner and partner.id}),
            ],
        })
        move.action_post()
        return move.line_ids.filtered("debit"), move.line_ids.filtered("credit")

    def test_parts(self):
        bank_side, customer_side = self._entry(self.cash, self.customers, "zqx receipt", self.partner)
        stock_side, supplier_side = self._entry(self.stock, self.suppliers, "zqx bill", self.partner)
        _cash, advance_side = self._entry(self.cash, self.advances, "zqx advance", self.partner)
        ours = (bank_side + customer_side + stock_side + supplier_side + _cash + advance_side).ids
        Line = self.env["account.move.line"]
        wanted = {
            "customers": customer_side + advance_side,
            "suppliers": supplier_side,
            "bank": bank_side + _cash,
            "stock": stock_side,
        }
        for part, lines in wanted.items():
            self.assertEqual(Line.search([("x4u_ledger_part", "=", part), ("id", "in", ours)]), lines.sorted(), part)
        with self.assertRaises(UserError):
            Line.search([("x4u_ledger_part", "=", "other")])

        # The buttons are filters of the General Ledger, each with its part in the context of the search.
        ledger = self.env.ref("x4u_account.x4u_ledger_by_account_action")
        view = Line.get_view(ledger.search_view_id.id, "search")["arch"]
        for name in ("x4u_customers", "x4u_suppliers", "x4u_bank", "x4u_stock", "group_by_partner"):
            self.assertIn('name="%s"' % name, view)
        for xmlid in ("x4u_ledger_by_account", "x4u_customer_accounts", "x4u_vendor_accounts", "x4u_partner_ledger"):
            action = self.env.ref("x4u_account.%s_action" % xmlid)
            self.assertTrue(safe_eval(action.context)["x4u_ledger_bar"], xmlid)

    def test_search_in_part(self):
        """The exact words on a bank line only must not hide the customer's line that has them in another order."""
        other = self.env["res.partner"].create({"name": "WVK BORNAQ"})
        bank_side = self._entry(self.cash, self.stock, "bornaq wvk")[0]
        customer_side = self._entry(self.customers, self.stock, "sale", other)[0]
        ours = ("id", "in", (bank_side + customer_side).ids)
        Line = self.env["account.move.line"]
        self.assertEqual(Line.search([("x4u_search_all", "ilike", "bornaq wvk"), ours]), bank_side)
        part = Line.with_context(x4u_ledger_part="customers")
        domain = [("x4u_search_all", "ilike", "bornaq wvk"), ("x4u_ledger_part", "=", "customers"), ours]
        self.assertEqual(part.search(domain), customer_side)

    def test_other_names(self):
        Partner, Line = self.env["res.partner"], self.env["account.move.line"]
        self.assertIn(self.partner.id, [found[0] for found in Partner.name_search("zqx trading")])
        self.assertIn(self.partner.id, [found[0] for found in Partner.name_search("qvarna")])
        self.assertNotIn(self.partner.id, [found[0] for found in Partner.name_search("zqx factory")])
        self.assertEqual(self.partner.display_name, "ZQX UAE", "the documents keep its name")
        labelled = self._entry(self.cash, self.stock, "from zqx trading")[0]
        invoice = self._entry(self.customers, self.stock, "generator", self.partner)[0]
        ours = ("id", "in", (labelled + invoice).ids)
        self.assertEqual(Line.search([("partner_id", "ilike", "zqx trading"), ours]), invoice, "the Partner filter")
        self.assertEqual(Line.search([("x4u_search_all", "ilike", "zqx trading"), ours]), (labelled + invoice).sorted())
