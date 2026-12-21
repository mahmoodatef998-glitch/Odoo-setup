from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestX4uAccount(TransactionCase):
    """x4u_account spec: the menus and the PDC cheque cycle (issued, cleared, bounced)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Spec §25 R4: Vendor Bills has no default account (the Accountant picks it in the form);
        # these tests write bill lines with neither product nor account, so they get one here.
        _bills = cls.env["account.journal"].search([("type", "=", "purchase"), ("company_id", "=", cls.env.company.id)])
        _bills.filtered(lambda j: not j.default_account_id).default_account_id = cls.env["account.account"].search(
            [*cls.env["account.account"]._check_company_domain(cls.env.company), ("account_type", "=", "expense")], limit=1
        )
        cls.company = cls.env.company
        Journal = cls.env["account.journal"]
        cls.bank = Journal.search([("type", "=", "bank"), *Journal._check_company_domain(cls.company)], limit=1)
        cls.misc = Journal.search([("type", "=", "general"), *Journal._check_company_domain(cls.company)], limit=1)
        cls.pdc_line = cls.bank.outbound_payment_method_line_ids.filtered(lambda line: line.code == "x4u_pdc")
        cls.pdc_account = cls.company._x4u_pdc_issued_account()
        cls.vendor = cls.env["res.partner"].create({"name": "X4U Test PDC Vendor"})

    def _bill(self, amount=1000.0):
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.vendor.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": [
                    Command.create(
                        {"name": "X4U Test Service", "quantity": 1, "price_unit": amount, "tax_ids": [Command.clear()]}
                    )
                ],
            }
        )
        bill.action_post()
        return bill

    def _pay_by_pdc(self, bill, number):
        return (
            self.env["account.payment.register"]
            .with_context(active_model="account.move", active_ids=bill.ids)
            .create(
                {
                    "journal_id": self.bank.id,
                    "payment_method_line_id": self.pdc_line.id,
                    "x4u_cheque_number": number,
                    "x4u_cheque_date": fields.Date.add(fields.Date.today(), days=30),
                }
            )
            ._create_payments()
        )

    def _clear(self, payment):
        """What the bank reconciliation does when the bank pays the cheque: it matches the PDC line."""
        clearing = self.env["account.move"].create(
            {
                "journal_id": self.misc.id,
                "date": payment.x4u_cheque_date,
                "line_ids": [
                    Command.create(
                        {"account_id": self.pdc_account.id, "debit": payment.amount, "partner_id": self.vendor.id}
                    ),
                    Command.create({"account_id": self.bank.default_account_id.id, "credit": payment.amount}),
                ],
            }
        )
        clearing.action_post()
        liquidity = payment._seek_for_lines()[0]
        (liquidity + clearing.line_ids.filtered(lambda line: line.account_id == self.pdc_account)).reconcile()

    def test_menus(self):
        self.assertEqual(
            self.env.ref("account_asset_management.menu_finance_assets").parent_id,
            self.env.ref("account.menu_finance_entries"),
        )
        for xmlid in ("account.product_product_menu_sellable", "account.product_product_menu_purchasable"):
            self.assertFalse(self.env.ref(xmlid).active, xmlid)
        bills = self.env.ref("account.menu_action_move_in_invoice_type").with_context(lang="en_US")
        self.assertEqual(bills.name, "Invoices")
        self.assertEqual(self.env.ref("x4u_account.menu_x4u_pdc").parent_id, self.env.ref("account.menu_finance_payables"))

    def test_pdc_issued_then_cleared(self):
        self.assertTrue(self.pdc_line, "Every bank journal has a PDC Cheque line.")
        self.assertEqual(self.pdc_account.account_type, "liability_current")
        bill = self._bill()
        payment = self._pay_by_pdc(bill, "000123")
        self.assertEqual(payment.x4u_cheque_number, "000123")
        self.assertEqual(payment.x4u_pdc_state, "issued")
        self.assertEqual(payment.outstanding_account_id, self.pdc_account)
        # P8: In Payment until the bank pays the cheque (Community would say Paid at once).
        self.assertEqual(bill.payment_state, "in_payment")
        self.assertIn("000123", payment._seek_for_lines()[0].name)
        self._clear(payment)
        self.assertEqual(payment.x4u_pdc_state, "cleared")
        self.assertEqual(bill.payment_state, "paid")
        with self.assertRaises(UserError):
            payment._x4u_pdc_bounce("Too late")

    def test_bounce_reopens_the_bill(self):
        bill = self._bill()
        payment = self._pay_by_pdc(bill, "000124")
        self.env["x4u.pdc.bounce"].create({"payment_id": payment.id, "reason": "Insufficient funds"}).action_confirm()
        self.assertEqual(payment.x4u_pdc_state, "bounced")
        self.assertEqual(payment.state, "canceled")
        self.assertEqual(payment.x4u_pdc_bounce_reason, "Insufficient funds")
        self.assertEqual(bill.payment_state, "not_paid")
        # The same cheque number can be written again on a new cheque.
        self.assertEqual(self._pay_by_pdc(bill, "000124").x4u_pdc_state, "issued")

    def test_cheque_number_and_date_required(self):
        vals = {
            "payment_type": "outbound",
            "partner_type": "supplier",
            "partner_id": self.vendor.id,
            "amount": 500.0,
            "journal_id": self.bank.id,
            "payment_method_line_id": self.pdc_line.id,
        }
        payment = self.env["account.payment"].create(vals)
        with self.assertRaises(UserError):
            payment.action_post()
        payment.write({"x4u_cheque_number": "000125", "x4u_cheque_date": fields.Date.today()})
        payment.action_post()
        self.assertEqual(payment.x4u_pdc_state, "issued")
        twin = self.env["account.payment"].create(
            dict(vals, x4u_cheque_number="000125", x4u_cheque_date=fields.Date.today())
        )
        with self.assertRaises(UserError):
            twin.action_post()

    def test_menus_v11(self):
        journal_items = self.env.ref("account.menu_action_account_moves_all")
        self.assertEqual(journal_items.groups_id, self.env.ref("account.group_account_manager"))
        petty = self.env.ref("account_usability.menu_accounting_statement_cash").with_context(lang="en_US")
        self.assertEqual(petty.name, "Petty Cash")
        rp = self.env.ref("x4u_account.menu_x4u_receivable_payable")
        self.assertEqual(rp.parent_id, self.env.ref("account.menu_finance"))
        self.assertEqual(self.env.ref("account_due_list.menu_action_invoice_payments").parent_id, rp)
        # + Customer Accounts and Vendor Accounts (the accounting team, 2026-11-27),
        # Customer Statement and Supplier Statement (2026-12-19).
        self.assertEqual(len(rp.child_id), 11)

    def test_focus_chart(self):
        """§19: the Focus tree on the company: its groups, the accounts the modules use by their
        Focus codes, no l10n_ae code left for them, the statements following the selected company."""
        from odoo.addons.x4u_account import hooks
        from odoo.addons.x4u_account.focus_chart import CODE, GROUPS, OLD_CODES

        Account = self.env["account.account"].with_company(self.company)
        domain = Account._check_company_domain(self.company)
        codes = set(Account.search(domain).mapped("code"))
        for role, code in CODE.items():
            self.assertIn(code, codes, role)
        for old in ("102011", "201002", "103001", "201021", "999999"):
            self.assertNotIn(old, codes, "%s became %s" % (old, OLD_CODES[old]))
        groups = self.env["account.group"].search([("company_id", "=", self.company.id)])
        self.assertEqual(set(groups.mapped("code_prefix_start")), {prefix for prefix, _name in GROUPS})
        customers = hooks._account(self.env, self.company, CODE["receivable"])
        self.assertEqual(customers.account_type, "asset_receivable")
        self.assertEqual(customers.group_id.with_context(lang="en_US").name, "Customers")
        self.assertEqual(customers.group_id.parent_id.with_context(lang="en_US").name, "CURRENT ASSETS")
        self.assertEqual(hooks._account(self.env, self.company, "900002").account_type, "equity_unaffected")
        self.assertEqual(self.company.x4u_pdc_issued_account_id.code, CODE["pdc_issued"])
        self.assertFalse(self.env.ref("x4u_account.mis_instance_x4u_pl").company_id)

    def test_equity_and_petty_cash(self):
        Account = self.env["account.account"]
        for code in ("240006", "240005", "240007", "240008", "230003"):
            account = Account.search([("code", "=", code), *Account._check_company_domain(self.company)])
            self.assertEqual(account.account_type, "equity", code)
        Journal = self.env["account.journal"]
        cash = Journal.search([("type", "=", "cash"), *Journal._check_company_domain(self.company)])
        self.assertIn("Petty Cash", cash.with_context(lang="en_US").mapped("name"))

    def test_statement_groups(self):
        self.assertTrue(self.env.user.has_group("partner_statement.group_outstanding_statement"))

    def test_bank_statement_clears_the_cheque(self):
        """R1: the statement line with the cheque number reconciles by itself."""
        bill = self._bill(1200.0)
        payment = self._pay_by_pdc(bill, "000126")
        self.env["account.bank.statement.line"].with_context(_test_account_reconcile_oca=True).create(
            {
                "journal_id": self.bank.id,
                "date": payment.x4u_cheque_date,
                "amount": -1200.0,
                "partner_id": self.vendor.id,
                "payment_ref": "CHQ PAID Cheque 000126",
            }
        )
        self.assertEqual(payment.x4u_pdc_state, "cleared")
        self.assertEqual(bill.payment_state, "paid")

    def test_nightly_matching_by_reference(self):
        """R2: a payment meets its invoice when partner and reference are the same; otherwise it waits."""
        customer = self.env["res.partner"].create({"name": "X4U Test Customer"})
        invoices = self.env["account.move"].create(
            [
                {
                    "move_type": "out_invoice",
                    "partner_id": customer.id,
                    "invoice_date": fields.Date.today(),
                    "invoice_line_ids": [
                        Command.create({"name": "X4U Test", "quantity": 1, "price_unit": 700.0, "tax_ids": [Command.clear()]})
                    ],
                }
                for _i in range(2)
            ]
        )
        invoices.action_post()
        manual = self.bank.inbound_payment_method_line_ids.filtered(lambda line: line.code == "manual")[:1]
        payments = self.env["account.payment"].create(
            [
                {
                    "payment_type": "inbound",
                    "partner_type": "customer",
                    "partner_id": customer.id,
                    "amount": 700.0,
                    "journal_id": self.bank.id,
                    "payment_method_line_id": manual.id,
                    "memo": memo,
                }
                for memo in (invoices[0].name, "no reference")
            ]
        )
        payments.action_post()
        receivable = customer.property_account_receivable_id
        task = self.env["account.mass.reconcile"].search([("account_id", "=", receivable.id)])
        self.assertTrue(task, "x4u_setup makes the nightly task for the receivable account")
        task.run_reconcile()
        self.assertIn(invoices[0].payment_state, ("paid", "in_payment"))
        self.assertEqual(invoices[1].payment_state, "not_paid", "same amount, no reference: left for the Accountant")

    def test_usd_peg(self):
        """Q1: an AED company gets USD at 3.6725 for every date, once."""
        from odoo.addons.x4u_account.hooks import _usd_peg

        company = self.env["res.company"].create({"name": "X4U Test AED Co", "currency_id": self.env.ref("base.AED").id})
        _usd_peg(self.env, company)
        _usd_peg(self.env, company)
        usd = self.env.ref("base.USD")
        rates = self.env["res.currency.rate"].search([("currency_id", "=", usd.id), ("company_id", "=", company.id)])
        self.assertEqual(len(rates), 1)
        amount = usd.with_company(company)._convert(100.0, company.currency_id, company, "2026-11-07")
        self.assertAlmostEqual(amount, 367.25, places=2)

    def test_gbp_rate_through_the_usd_peg(self):
        """Spec §18: the ECB has no AED; GBP comes against the dollar, then through the peg, and
        USD stays at 3.6725."""
        import io
        from datetime import date
        from unittest import mock

        from odoo.addons.x4u_account.hooks import _gbp_rate_provider, _usd_peg

        company = self.env["res.company"].create({"name": "X4U Test GBP Co", "currency_id": self.env.ref("base.AED").id})
        _usd_peg(self.env, company)
        _gbp_rate_provider(self.env, company)
        _gbp_rate_provider(self.env, company)
        provider = self.env["res.currency.rate.provider"].search([("company_id", "=", company.id)])
        self.assertEqual(len(provider), 1)
        self.assertEqual(provider.currency_ids.mapped("name"), ["GBP"])
        self.assertNotIn("USD", provider._get_supported_currencies())

        # Synthetic ECB file: 1 EUR = 1.15 USD = 0.88 GBP.
        ecb = (
            b'<gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01" '
            b'xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref"><Cube><Cube time="2026-11-20">'
            b'<Cube currency="USD" rate="1.15"/><Cube currency="GBP" rate="0.88"/></Cube></Cube></gesmes:Envelope>'
        )
        target = "odoo.addons.currency_rate_update.models.res_currency_rate_provider_ECB.urlopen"
        with mock.patch(target, side_effect=lambda *args, **kwargs: io.BytesIO(ecb)):
            provider._update(date(2026, 11, 20), date(2026, 11, 20))
        gbp = self.env.ref("base.GBP").with_company(company)
        amount = gbp._convert(100.0, company.currency_id, company, "2026-11-20")
        # 100 GBP = 100 / 0.88 * 1.15 USD = 130.68 USD = 479.93 AED.
        self.assertAlmostEqual(amount, 100 / 0.88 * 1.15 * 3.6725, places=2)
        usd = self.env.ref("base.USD").with_company(company)
        self.assertAlmostEqual(usd._convert(100.0, company.currency_id, company, "2026-11-20"), 367.25, places=2)
        written = self.env["res.currency.rate"].search([("company_id", "=", company.id), ("provider_id", "=", provider.id)])
        self.assertEqual(written.currency_id.mapped("name"), ["GBP"], "no EUR or USD rate from the ECB")

    def test_account_fixes_and_categories(self):
        """Q2 / Q3 on accounts with the l10n_ae codes."""
        from odoo.addons.x4u_account import hooks

        Account = self.env["account.account"].with_company(self.company)

        def ensure(code, name, account_type):
            account = hooks._account(self.env, self.company, code)
            if account:
                return account
            return Account.create({"code": code, "name": name, "account_type": account_type})

        vat_payable = ensure("110001", "VAT Payable", "liability_payable")
        if not self.env["account.move.line"].search_count([("account_id", "=", vat_payable.id)]):
            vat_payable.account_type = "liability_payable"
        ensure("410002", "Sales Account", "income")
        service = ensure("410003", "Service Income", "income")
        ensure("421001", "Cost of Goods Sold in Trading", "expense_direct_cost")
        office = ensure("530027", "Others - Office Various Expenses", "expense")
        services = self.env.ref("x4u_setup_base.categ_services").with_company(self.company)
        expenses = self.env.ref("product.cat_expense").with_company(self.company)
        Category = self.env["product.category"].with_company(self.company)
        services.property_account_income_categ_id = Category._fields[
            "property_account_income_categ_id"
        ].get_company_dependent_fallback(Category)
        expenses.property_account_expense_categ_id = Category._fields[
            "property_account_expense_categ_id"
        ].get_company_dependent_fallback(Category)
        hooks._fix_accounts(self.env, self.company)
        hooks._category_accounts(self.env, self.company)
        if not self.env["account.move.line"].search_count([("account_id", "=", vat_payable.id)]):
            self.assertEqual(vat_payable.account_type, "liability_current")
        self.assertTrue(hooks._account(self.env, self.company, "410009"), "Spare Parts Sales is created")
        self.assertEqual(services.property_account_income_categ_id, service)
        self.assertEqual(expenses.property_account_expense_categ_id, office)
        # The Accountant's own choice stays on the next upgrade.
        own = Account.create({"code": "500099", "name": "X4U Test Own Income", "account_type": "income"})
        services.property_account_income_categ_id = own
        hooks._category_accounts(self.env, self.company)
        self.assertEqual(services.property_account_income_categ_id, own)

    def _lines(self, moves):
        """{account code or name: balance} of the valuation entries of these stock moves."""
        result = {}
        for line in moves.stock_valuation_layer_ids.account_move_id.line_ids:
            key = line.account_id.code
            result[key] = result.get(key, 0.0) + line.balance
        return result

    def _name_serials(self, receipt):
        """With x4u_job_order every engine comes in with its serial (its spec v0.8 N1)."""
        for number, line in enumerate(receipt.move_line_ids, 1):
            if line.product_id.tracking == "serial" and not line.lot_name:
                line.lot_name = "X4U-ACC-%s-%s" % (receipt.id, number)
        # And every alternator with its serial (x4u_job_order spec v0.15 B2).
        for move in receipt.move_ids:
            if "x4u_alternator_serials" in move._fields and move.x4u_role == "alternator" and not move.x4u_alternator_serials:
                move.x4u_alternator_serials = ", ".join(
                    "X4U-ALT-%s-%s" % (move.id, unit) for unit in range(1, int(move.quantity) + 1)
                )

    def test_perpetual_inventory_cycle(self):
        """§9: receipt, MO with overhead, delivery and invoice each post their entry; WIP and GDNI close at zero."""
        from odoo.addons.x4u_account import hooks
        from odoo.tests import Form

        code = lambda c: hooks._account(self.env, self.company, c).code  # noqa: E731
        self.assertTrue(self.company.anglo_saxon_accounting)
        engines = self.env.ref("x4u_setup_base.categ_engines").with_company(self.company)
        generators = self.env.ref("x4u_setup_base.categ_generators").with_company(self.company)
        self.assertEqual(engines.property_valuation, "real_time")
        self.assertEqual(generators.property_stock_account_input_categ_id.code, code("212006"))
        part = self.env["product.product"].create(
            {"name": "X4U Test Engine", "is_storable": True, "categ_id": engines.id}
        )
        generator = self.env["product.product"].create(
            {"name": "X4U Test Genset", "is_storable": True, "categ_id": generators.id, "list_price": 5000.0}
        )
        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": generator.product_tmpl_id.id,
                "product_qty": 1,
                "bom_line_ids": [Command.create({"product_id": part.id, "product_qty": 1})],
            }
        )
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.company.id)], limit=1)
        stock = warehouse.lot_stock_id
        mo = self.env["mrp.production"].create({"product_id": generator.id, "product_qty": 1, "bom_id": bom.id})
        mo.action_confirm()
        # 4U makes generators in 2 steps: the part is received straight where the MO takes it.
        components_location = mo.location_src_id

        # 1. Receipt: Dr Inventory - Components / Cr Goods Received Not Invoiced.
        receipt = self.env["stock.picking"].create(
            {
                "partner_id": self.vendor.id,
                "picking_type_id": warehouse.in_type_id.id,
                "location_id": self.env.ref("stock.stock_location_suppliers").id,
                "location_dest_id": components_location.id,
                "move_ids": [
                    Command.create(
                        {
                            "name": part.name,
                            "product_id": part.id,
                            "product_uom_qty": 1,
                            "product_uom": part.uom_id.id,
                            "price_unit": 1000.0,
                            "location_id": self.env.ref("stock.stock_location_suppliers").id,
                            "location_dest_id": components_location.id,
                        }
                    )
                ],
            }
        )
        receipt.action_confirm()
        receipt.move_ids.quantity = 1
        self._name_serials(receipt)
        receipt.move_ids.picked = True
        receipt.button_validate()
        self.assertEqual(self._lines(receipt.move_ids), {code("134004"): 1000.0, code("212006"): -1000.0})
        # §20 P3: the serial is in the entry's label.
        if part.tracking == "serial":  # with x4u_job_order
            serial = receipt.move_line_ids.lot_id.name
            entry = receipt.move_ids.stock_valuation_layer_ids.account_move_id
            self.assertTrue(all(serial in line.name for line in entry.line_ids))
        self.assertEqual(engines.property_cost_method, "average", "§20 P1: the average of what was paid")

        # 2. MO with 200 overhead: Dr WIP / Cr Components, then Dr Finished / Cr WIP 1000 + Cr Applied Overhead 200.
        mo.action_assign()
        mo.extra_cost = 200.0
        mo_form = Form(mo)
        mo_form.qty_producing = 1
        mo = mo_form.save()
        if generator.tracking == "serial":  # §20 P3, with x4u_job_order: a generator has its serial
            mo.action_generate_serial()
        mo.move_raw_ids.quantity = 1
        mo.move_raw_ids.picked = True
        mo.button_mark_done()
        self.assertEqual(mo.state, "done")
        lines = self._lines(mo.move_raw_ids | mo.move_finished_ids)
        self.assertEqual(lines.get(code("134004")), -1000.0)
        self.assertEqual(lines.get(code("134001")), 1200.0)
        self.assertEqual(lines.get(code("530082")), -200.0)
        self.assertFalse(lines.get(code("134002")), "WIP closes at zero")

        # 3. Delivery (§20 P2): Dr Cost of Goods Sold / Cr Inventory - Finished Generators.
        customer = self.env["res.partner"].create({"name": "X4U Test Genset Customer"})
        delivery = self.env["stock.picking"].create(
            {
                "partner_id": customer.id,
                "picking_type_id": warehouse.out_type_id.id,
                "location_id": stock.id,
                "location_dest_id": self.env.ref("stock.stock_location_customers").id,
                "move_ids": [
                    Command.create(
                        {
                            "name": generator.name,
                            "product_id": generator.id,
                            "product_uom_qty": 1,
                            "product_uom": generator.uom_id.id,
                            "location_id": stock.id,
                            "location_dest_id": self.env.ref("stock.stock_location_customers").id,
                        }
                    )
                ],
            }
        )
        delivery.action_confirm()
        delivery.action_assign()
        delivery.move_ids.quantity = 1
        delivery.move_ids.picked = True
        delivery.button_validate()
        expense = generators.property_account_expense_categ_id
        self.assertEqual(generators.property_stock_account_output_categ_id, expense)
        self.assertEqual(self._lines(delivery.move_ids), {expense.code: 1200.0, code("134001"): -1200.0})

        # 4. Customer invoice: the revenue only, the cost of sales came with the delivery.
        # Made by hand here (spec §26 T2 wants it from the sales order): the entries are what is checked.
        invoice = self.env["account.move"].with_context(x4u_allow_manual_stock_invoice=True).create(
            {
                "move_type": "out_invoice",
                "partner_id": customer.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": [
                    Command.create(
                        {"product_id": generator.id, "quantity": 1, "price_unit": 5000.0, "tax_ids": [Command.clear()]}
                    )
                ],
            }
        )
        invoice.action_post()
        self.assertFalse(invoice.line_ids.filtered(lambda line: line.display_type == "cogs"))
        sold = self.env["account.move.line"].search([("product_id", "=", generator.id), ("parent_state", "=", "posted")])
        self.assertEqual(sum(sold.filtered(lambda line: line.account_id == expense).mapped("balance")), 1200.0)
        self.assertFalse(sold.filtered(lambda line: line.account_id.code == code("134006")), "no GDNI")

    def test_switch_with_serial_valued_stock(self):
        """§9 S1: a periodic category with a serial-valued product in stock switches: Dr Inventory / Cr expense."""
        from odoo.addons.x4u_account import hooks

        Account = self.env["account.account"].with_company(self.company)
        category = self.env["product.category"].with_company(self.company).create({"name": "X4U Test Periodic"})
        category.write({"property_cost_method": "fifo", "property_valuation": "manual_periodic"})
        expense = category.property_account_expense_categ_id
        inventory = Account.create({"code": "199901", "name": "X4U Test Inventory", "account_type": "asset_current"})
        grni = hooks._account(self.env, self.company, "212006")
        gdni = hooks._account(self.env, self.company, "134006")
        wip = hooks._account(self.env, self.company, "134002")
        # An old periodic case, as it was before §9: allowed past the §20 P1 check.
        template = self.env["product.template"].with_context(x4u_any_category=True).create(
            {
                "name": "X4U Test Serial Genset",
                "is_storable": True,
                "tracking": "serial",
                "categ_id": category.id,
                "standard_price": 500.0,
            }
        )
        template.lot_valuated = True
        product = template.product_variant_id
        lot = self.env["stock.lot"].create({"name": "X4U-SN-0001", "product_id": product.id})
        stock = self.env["stock.warehouse"].search([("company_id", "=", self.company.id)], limit=1).lot_stock_id
        self.env["stock.quant"].with_context(inventory_mode=True).create(
            {"product_id": product.id, "location_id": stock.id, "lot_id": lot.id, "inventory_quantity": 1}
        ).action_apply_inventory()
        self.assertTrue(product.stock_valuation_layer_ids)
        hooks._switch_to_real_time(self.env, category, inventory, wip, grni, gdni)
        self.assertEqual(category.property_valuation, "real_time")
        self.assertTrue(template.lot_valuated, "serial valuation is back on")
        self.assertEqual(category.property_stock_account_input_categ_id, grni)
        self.assertEqual(category.property_stock_account_output_categ_id, gdni)
        lines = product.stock_valuation_layer_ids.account_move_id.line_ids
        self.assertEqual(sum(lines.filtered(lambda line: line.account_id == inventory).mapped("balance")), 500.0)
        self.assertEqual(sum(lines.filtered(lambda line: line.account_id == expense).mapped("balance")), -500.0)
        self.assertEqual(product.value_svl, 500.0)

    # §20 P1 (UAT 2026-11-24): the pilot's CKD, canopy and ready generator were made in "All"
    def test_stock_product_needs_a_stock_category(self):
        from odoo.exceptions import ValidationError

        everything = self.env.ref("product.product_category_all")
        with self.assertRaises(ValidationError):
            self.env["product.product"].create({"name": "X4U Test CKD in All", "is_storable": True, "categ_id": everything.id})
        product = self.env["product.product"].create({"name": "X4U Test Office Paper", "type": "consu", "categ_id": everything.id})
        with self.assertRaises(ValidationError):
            product.is_storable = True
        components = self.env.ref("x4u_setup_base.categ_components")
        # As the product form saves it: both on the product at once.
        product.product_tmpl_id.write({"is_storable": True, "categ_id": components.id})
        with self.assertRaises(ValidationError):
            product.categ_id = everything

    def _receive(self, product, qty, price, location=None):
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.company.id)], limit=1)
        suppliers = self.env.ref("stock.stock_location_suppliers")
        location = location or warehouse.lot_stock_id
        receipt = self.env["stock.picking"].create(
            {
                "partner_id": self.vendor.id,
                "picking_type_id": warehouse.in_type_id.id,
                "location_id": suppliers.id,
                "location_dest_id": location.id,
                "move_ids": [
                    Command.create(
                        {
                            "name": product.name,
                            "product_id": product.id,
                            "product_uom_qty": qty,
                            "product_uom": product.uom_id.id,
                            "price_unit": price,
                            "location_id": suppliers.id,
                            "location_dest_id": location.id,
                        }
                    )
                ],
            }
        )
        receipt.action_confirm()
        receipt.move_ids.quantity = qty
        self._name_serials(receipt)
        receipt.move_ids.picked = True
        receipt.button_validate()
        return receipt

    # §20 P1: the materials at the average of what was paid, each serial at its own price
    def test_average_cost(self):
        alternators = self.env.ref("x4u_setup_base.categ_alternators").with_company(self.company)
        self.assertEqual(alternators.property_cost_method, "average")
        alternator = self.env["product.product"].create(
            {"name": "X4U Test Average Alternator", "is_storable": True, "categ_id": alternators.id}
        )
        self._receive(alternator, 1, 1000.0)
        self._receive(alternator, 1, 1200.0)
        self.assertAlmostEqual(alternator.standard_price, 1100.0)
        self.assertAlmostEqual(alternator.value_svl, 2200.0)

        engines = self.env.ref("x4u_setup_base.categ_engines").with_company(self.company)
        engine = self.env["product.product"].create({"name": "X4U Test Average Engine", "is_storable": True, "categ_id": engines.id})
        if engine.tracking != "serial":
            return  # the serials come with x4u_job_order
        self.assertTrue(engine.lot_valuated)
        first = self._receive(engine, 1, 1000.0).move_line_ids.lot_id
        second = self._receive(engine, 1, 1400.0).move_line_ids.lot_id
        self.assertAlmostEqual(first.standard_price, 1000.0, msg="each serial at what was paid for it")
        self.assertAlmostEqual(second.standard_price, 1400.0)
        self.assertAlmostEqual(engine.standard_price, 1200.0, msg="the product shows the average")

    # §20 P1 on a database with stock: FIFO to average keeps every value, posts nothing
    def test_fifo_to_average_keeps_the_values(self):
        from odoo.addons.x4u_account import hooks

        Account = self.env["account.account"].with_company(self.company)
        inventory = Account.create({"code": "199902", "name": "X4U Test Inventory 2", "account_type": "asset_current"})
        category = self.env["product.category"].with_company(self.company).create({"name": "X4U Test FIFO"})
        category.write(
            {
                "property_cost_method": "fifo",
                "property_valuation": "real_time",
                "property_stock_valuation_account_id": inventory.id,
                "property_stock_account_input_categ_id": hooks._account(self.env, self.company, "212006").id,
                "property_stock_account_output_categ_id": category.property_account_expense_categ_id.id,
            }
        )
        template = self.env["product.template"].create(
            {"name": "X4U Test FIFO Genset", "is_storable": True, "tracking": "serial", "categ_id": category.id}
        )
        template.lot_valuated = True
        product = template.product_variant_id
        self._receive(product, 1, 500.0)
        self._receive(product, 1, 700.0)
        lots = product.stock_valuation_layer_ids.lot_id
        self.assertEqual(len(lots), 2)
        layers = product.stock_valuation_layer_ids
        hooks._average_cost(self.env, category)
        self.assertEqual(category.property_cost_method, "average")
        self.assertEqual(product.stock_valuation_layer_ids, layers, "nothing re-valued")
        self.assertEqual(sorted(lots.mapped("standard_price")), [500.0, 700.0])
        self.assertAlmostEqual(product.standard_price, 600.0)
        self.assertAlmostEqual(product.value_svl, 1200.0)

    # §20 P2: what was left in GDNI goes to the cost of sales
    def test_gdni_to_cost_of_sales(self):
        from odoo.addons.x4u_account import hooks

        generators = self.env.ref("x4u_setup_base.categ_generators").with_company(self.company)
        product = self.env["product.product"].create(
            {"name": "X4U Test GDNI Genset", "is_storable": True, "tracking": "serial", "categ_id": generators.id}
        )
        gdni = hooks._account(self.env, self.company, "134006")
        expense = generators.property_account_expense_categ_id
        entry = self.env["account.move"].create(
            {
                "journal_id": self.misc.id,
                "line_ids": [
                    Command.create({"account_id": gdni.id, "debit": 300.0, "product_id": product.id}),
                    Command.create({"account_id": hooks._account(self.env, self.company, "134001").id, "credit": 300.0}),
                ],
            }
        )
        entry.action_post()
        hooks._gdni_to_cogs(self.env, self.company)
        lines = self.env["account.move.line"].search([("product_id", "=", product.id), ("parent_state", "=", "posted")])
        self.assertAlmostEqual(sum(lines.filtered(lambda line: line.account_id == gdni).mapped("balance")), 0.0)
        self.assertAlmostEqual(sum(lines.filtered(lambda line: line.account_id == expense).mapped("balance")), 300.0)

    def test_landed_costs(self):
        """§10: the forwarder's freight goes into the engines' value; the clearing account closes at zero."""
        from odoo.addons.x4u_account import hooks

        freight = self.env.ref("x4u_account.product_landed_freight")
        clearing = hooks._account(self.env, self.company, "134009")
        self.assertTrue(freight.landed_cost_ok)
        self.assertEqual(freight.product_tmpl_id.get_product_accounts()["expense"], clearing)
        self.assertEqual(freight.product_tmpl_id.get_product_accounts()["stock_input"], clearing)
        self.assertFalse(self.env.ref("x4u_account.product_landed_customs").supplier_taxes_id)

        engines = self.env.ref("x4u_setup_base.categ_engines").with_company(self.company)
        part = self.env["product.product"].create({"name": "X4U Test Import Engine", "is_storable": True, "categ_id": engines.id})
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.company.id)], limit=1)
        suppliers = self.env.ref("stock.stock_location_suppliers")
        receipt = self.env["stock.picking"].create(
            {
                "partner_id": self.vendor.id,
                "picking_type_id": warehouse.in_type_id.id,
                "location_id": suppliers.id,
                "location_dest_id": warehouse.lot_stock_id.id,
                "move_ids": [
                    Command.create(
                        {
                            "name": part.name,
                            "product_id": part.id,
                            "product_uom_qty": 2,
                            "product_uom": part.uom_id.id,
                            "price_unit": 1000.0,
                            "location_id": suppliers.id,
                            "location_dest_id": warehouse.lot_stock_id.id,
                        }
                    )
                ],
            }
        )
        receipt.action_confirm()
        receipt.move_ids.quantity = 2
        self._name_serials(receipt)
        receipt.move_ids.picked = True
        receipt.button_validate()
        self.assertEqual(part.value_svl, 2000.0)

        forwarder = self.env["res.partner"].create({"name": "X4U Test Forwarder"})
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": forwarder.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": [
                    Command.create({"product_id": freight.id, "quantity": 1, "price_unit": 300.0, "tax_ids": [Command.clear()]})
                ],
            }
        )
        bill.action_post()
        freight_line = bill.invoice_line_ids
        self.assertEqual(freight_line.account_id, clearing, "the bill debits the clearing account")
        action = bill.button_create_landed_costs()
        landed = self.env["stock.landed.cost"].browse(action["res_id"])
        landed.picking_ids = receipt
        landed.compute_landed_cost()
        landed.button_validate()
        self.assertEqual(landed.state, "done")
        part.invalidate_recordset()
        self.assertEqual(sum(part.stock_valuation_layer_ids.mapped("value")), 2300.0, "1,000 x 2 + 300 freight")
        lines = self.env["account.move.line"].search([("account_id", "=", clearing.id), ("parent_state", "=", "posted")])
        self.assertAlmostEqual(sum(lines.filtered(lambda l: l.move_id in (bill | landed.account_move_id)).mapped("balance")), 0.0)
        inventory = engines.property_stock_valuation_account_id
        self.assertEqual(sum(landed.account_move_id.line_ids.filtered(lambda l: l.account_id == inventory).mapped("balance")), 300.0)

    def test_fixed_asset_from_vendor_bill(self):
        """§11: a computer bought on 140003 becomes an asset with its profile; 3 years straight-line;
        each depreciation posts Dr 530075 / Cr 106008."""
        from odoo.addons.x4u_account import hooks

        Account = self.env["account.account"].with_company(self.company)

        def ensure(code, name, account_type):
            return hooks._account(self.env, self.company, code) or Account.create(
                {"code": code, "name": name, "account_type": account_type}
            )

        computer = ensure("140003", "Computer Hardware & Software", "asset_fixed")
        accumulated = ensure("140093", "Acc. Deprn.Computer Hardware & Software", "asset_fixed")
        expense = ensure("530075", "Depreciation Of Computer Hard & Soft", "expense_depreciation")
        hooks._asset_profiles(self.env, self.company)
        profile = computer.with_company(self.company).asset_profile_id
        self.assertEqual(profile.name, "Computer Hardware & Software")
        self.assertEqual((profile.method_number, profile.method_period, profile.method), (3, "month", "linear"))
        self.assertTrue(self.env.ref("account_asset_management.ir_cron_assets_generator").active)

        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.vendor.id,
                "invoice_date": "2026-01-01",
                "date": "2026-01-01",
                "invoice_line_ids": [
                    Command.create(
                        {"name": "X4U Test Laptop", "account_id": computer.id, "quantity": 1, "price_unit": 3600.0,
                         "tax_ids": [Command.clear()]}
                    )
                ],
            }
        )
        self.assertEqual(bill.invoice_line_ids.asset_profile_id, profile)
        bill.action_post()
        asset = self.env["account.asset"].search([("profile_id", "=", profile.id), ("purchase_value", "=", 3600.0)])
        self.assertEqual(len(asset), 1, "the bill created the asset")
        asset.validate()
        asset.compute_depreciation_board()
        depreciation = asset.depreciation_line_ids.filtered(lambda line: line.type == "depreciate")
        self.assertAlmostEqual(sum(depreciation.mapped("amount")), 3600.0, places=2)
        first = depreciation.sorted("line_date")[0]
        first.create_move()
        move = first.move_id
        self.assertEqual(move.line_ids.filtered(lambda line: line.debit).account_id, expense)
        self.assertEqual(move.line_ids.filtered(lambda line: line.credit).account_id, accumulated)
        self.assertAlmostEqual(first.amount, 100.0, places=2)

    def test_fixed_assets_group_types(self):
        from odoo.addons.x4u_account import hooks

        Account = self.env["account.account"].with_company(self.company)
        account = hooks._account(self.env, self.company, "140004") or Account.create(
            {"code": "140004", "name": "Furniture and Equipment", "account_type": "asset_current"}
        )
        if not self.env["account.move.line"].search_count([("account_id", "=", account.id)]):
            account.account_type = "asset_current"
            hooks._fix_accounts(self.env, self.company)
            self.assertEqual(account.account_type, "asset_fixed")

    def test_other_methods_unchanged(self):
        manual = self.bank.outbound_payment_method_line_ids.filtered(lambda line: line.code == "manual")[:1]
        payment = self.env["account.payment"].create(
            {
                "payment_type": "outbound",
                "partner_type": "supplier",
                "partner_id": self.vendor.id,
                "amount": 300.0,
                "journal_id": self.bank.id,
                "payment_method_line_id": manual.id,
            }
        )
        payment.action_post()
        self.assertFalse(payment.x4u_pdc_state)
        self.assertNotEqual(payment.outstanding_account_id, self.pdc_account)
