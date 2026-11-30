import base64

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestSalePayments(TransactionCase):
    """Spec v0.8 §00 (Q1-Q10), v0.7 §0 (O1-O10) and §6: the Salesperson makes the one PI of the
    order and sends the customer PO and the first payment, the Accountant checks, records the
    payment on the PI and confirms; one tax invoice."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tax = cls.env["account.tax"].create({"name": "X4U Test VAT 5%", "amount": 5.0, "type_tax_use": "sale"})
        cls.product = cls.env["product.product"].create(
            {
                "name": "X4U Test Generator Supply",
                "type": "service",
                "invoice_policy": "order",
                "list_price": 50000.0,
                "taxes_id": [Command.set(cls.tax.ids)],
            }
        )
        cls.customer = cls.env["res.partner"].create({"name": "X4U Test Payments Customer"})
        # The company currency: AED is only active where the UAE chart is (not on CI).
        cls.pricelist = cls.env["product.pricelist"].create(
            {"name": "X4U Test Payments", "currency_id": cls.env.company.currency_id.id}
        )
        cls.term = cls.env.ref("x4u_setup_base.payment_term_30_30_40")
        cls.custom = cls.env.ref("x4u_sale.payment_term_custom")
        cls.check_type = cls.env.ref("x4u_sale.mail_activity_type_po_check")
        cls.fix_type = cls.env.ref("x4u_sale.mail_activity_type_po_fix")
        cls.accountant = new_test_user(
            cls.env, login="x4u_pay_accountant", groups="base.group_user,account.group_account_invoice"
        )
        cls.salesperson = new_test_user(
            cls.env, login="x4u_pay_salesperson", groups="base.group_user,sales_team.group_sale_salesman"
        )
        cls.env["ir.config_parameter"].sudo().set_param("x4u_sale.accountant_user_id", cls.accountant.id)

    def _quote(self, term=None):
        """The Salesperson's quotation: 50,000 + 5% VAT = 52,500."""
        return self.env["sale.order"].with_user(self.salesperson).create(
            {
                "partner_id": self.customer.id,
                "pricelist_id": self.pricelist.id,
                "payment_term_id": (term or self.term).id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 1,
                            "price_unit": 50000.0,
                            "tax_id": [Command.set(self.tax.ids)],
                        }
                    )
                ],
            }
        )

    def _file(self, name, order):
        return self.env["ir.attachment"].with_user(self.salesperson).create(
            {"name": name, "datas": base64.b64encode(b"%PDF-1.4"), "res_model": "sale.order", "res_id": order.id}
        )

    def _attach_po(self, order):
        order.write(
            {
                "client_order_ref": "PO-123",
                "x4u_lpo_date": fields.Date.today(),
                "x4u_lpo_attachment_ids": [Command.set(self._file("PO-123.pdf", order).ids)],
            }
        )

    def _attach_receipt(self, order, name="Transfer-1.pdf"):
        order.write({"x4u_payment_proof_ids": [Command.link(self._file(name, order).id)]})

    def _pi(self, order):
        """The Salesperson: Create PI on the quotation (Q1)."""
        action = order.with_user(self.salesperson).action_x4u_create_proforma()
        return self.env["x4u.sale.proforma"].with_user(self.salesperson).browse(action["res_id"])

    def _send(self, term=None):
        """The Salesperson: the PI, then the quotation with the customer PO and the first payment receipt."""
        order = self._quote(term)
        self._attach_po(order)
        if order.x4u_advance_due:
            self._pi(order)
            self._attach_receipt(order)
        order.action_x4u_send_to_accountant()
        self.assertEqual(order.amount_total, 52500.0)
        return order

    def _pay(self, order, amount=None):
        """The Accountant: Register Payment on the order, then Confirm the payment (on the PI)."""
        action = order.with_user(self.accountant).action_x4u_register_payment()
        payment = self.env["account.payment"].with_user(self.accountant).browse(action["res_id"])
        if amount is not None:
            payment.amount = amount
        payment.action_post()
        self.env.invalidate_all()
        return payment

    def _sell(self, term=None):
        """Sent by the Salesperson; the Accountant: PO Matches, the first payment, Confirm."""
        order = self._send(term)
        as_accountant = order.with_user(self.accountant)
        as_accountant.action_x4u_po_match()
        if order.x4u_advance_due:
            self._pay(order)
        as_accountant.action_confirm()
        return order.with_env(self.env)

    def _tax_invoice(self, order):
        """The Accountant: Create Tax Invoice on the order - created and confirmed in one click (2026-11-26)."""
        action = order.with_user(self.accountant).action_x4u_create_tax_invoice()
        invoice = self.env["account.move"].with_user(self.accountant).browse(action["res_id"])
        self.assertEqual(invoice.state, "posted", "one click: the tax invoice is confirmed")
        self.env.invalidate_all()
        return invoice

    def _todo(self, order, activity_type):
        return order.activity_ids.filtered(lambda activity: activity.activity_type_id == activity_type)

    # A new quotation saved from the form, like in the browser (2026-11-14: the schedule lines were
    # saved twice without their percentage, "a mandatory field is not set")
    def test_new_quotation_from_the_form(self):
        with Form(self.env["sale.order"].with_user(self.salesperson)) as form:
            form.partner_id = self.customer
            form.pricelist_id = self.pricelist
            form.payment_term_id = self.term
            with form.order_line.new() as line:
                line.product_id = self.product
                line.price_unit = 50000.0
        order = form.record
        self.assertEqual(order.x4u_schedule_ids.mapped("percent"), [30.0, 30.0, 40.0])
        # v0.7.1 O11: who made the quotation, filled by itself.
        self.assertEqual(order.user_id, self.salesperson)
        accountant_form = Form(order.with_user(self.accountant))
        accountant_form.save()
        self.assertEqual(len(order.x4u_schedule_ids), 3)

    # O2: the quotation goes to the Accountant only with the customer PO and the first payment
    def test_send_to_accountant(self):
        order = self._quote()
        self.assertTrue(order.x4u_advance_due, "30/30/40: a payment comes with the order")
        with self.assertRaisesRegex(UserError, "customer PO"):
            order.action_x4u_send_to_accountant()
        self._attach_po(order)
        with self.assertRaisesRegex(UserError, "first payment"):
            order.action_x4u_send_to_accountant()
        self.assertFalse(order.x4u_proforma_id, "a refused send leaves no PI behind")
        # A file uploaded before it was linked belongs to the order: the Accountant opens it.
        loose = self.env["ir.attachment"].with_user(self.salesperson).create(
            {"name": "Transfer-1.pdf", "datas": base64.b64encode(b"%PDF-1.4")}
        )
        order.write({"x4u_payment_proof_ids": [Command.link(loose.id)]})
        self.assertEqual(loose.with_user(self.accountant).read(["name"])[0]["name"], "Transfer-1.pdf")
        order.action_x4u_send_to_accountant()
        self.assertEqual((order.state, order.x4u_po_check), ("draft", "to_check"))
        # The user, 2026-11-26 (fewer steps): the PI comes with Send to Accountant.
        self.assertEqual(order.x4u_proforma_id.state, "issued")
        self.assertEqual(self._todo(order, self.check_type).user_id, self.accountant)
        # The Salesperson does not confirm any more, nor changes what the Accountant checks.
        with self.assertRaises(AccessError):
            order.action_confirm()
        with self.assertRaisesRegex(UserError, "with the Accountant"):
            order.write({"order_line": [Command.update(order.order_line.id, {"product_uom_qty": 2})]})
        with self.assertRaises(AccessError):
            order.write({"x4u_po_check": "match"})

    # O3-O5: Doesn't Match goes back; the Accountant confirms after the match and the first payment
    def test_accountant_confirms(self):
        order = self._send()
        as_accountant = order.with_user(self.accountant)
        with self.assertRaisesRegex(UserError, "check the customer PO"):
            as_accountant.action_confirm()
        self.env["x4u.sale.po.mismatch"].with_user(self.accountant).create(
            {"order_id": order.id, "reason": "The PO says 400 kVA"}
        ).action_confirm()
        self.assertEqual(order.x4u_po_check, "mismatch")
        fix = self._todo(order, self.fix_type)
        self.assertEqual(fix.user_id, self.salesperson)
        self.assertIn("400 kVA", fix.summary)
        # The Salesperson fixes it with the customer: a new PI for the fixed order (Q4, v0.9 C2:
        # Back to Quotation, or Cancel PI which does the same), then sends it again.
        with self.assertRaisesRegex(UserError, "Back to Quotation"):
            order.write({"order_line": [Command.update(order.order_line.id, {"name": "Generator 500 kVA, as on the PO"})]})
        order.x4u_proforma_id.with_user(self.salesperson).action_cancel()
        order.write({"order_line": [Command.update(order.order_line.id, {"name": "Generator 500 kVA, as on the PO"})]})
        self._pi(order)
        order.action_x4u_send_to_accountant()
        self.assertEqual(order.x4u_po_check, "to_check")
        self.assertFalse(self._todo(order, self.fix_type))
        as_accountant.action_x4u_po_match()
        self.assertEqual(order.x4u_po_check_user_id, self.accountant)
        with self.assertRaisesRegex(UserError, "first payment"):
            as_accountant.action_confirm()
        payment = self._pay(order)
        self.assertEqual((payment.amount, payment.x4u_sale_order_id), (15750.0, order))
        proforma = payment.x4u_proforma_id
        self.assertEqual(proforma, order.x4u_proforma_id, "Q5: the payment goes on the order's PI")
        self.assertRegex(proforma.name, r"^PI\d{3,}$", "the PI made again for the fixed order")
        self.assertEqual(len(order.x4u_proforma_ids), 2, "the cancelled one stays in the list")
        self.assertIn(proforma.name, payment.memo)
        self.assertEqual(
            (proforma.amount_due, proforma.amount_paid, proforma.amount_remaining), (15750.0, 15750.0, 36750.0)
        )
        self.assertEqual(proforma.state, "partial")
        as_accountant.action_confirm()
        self.assertEqual(order.state, "sale")
        self.assertTrue(order.locked)
        self.assertFalse(self._todo(order, self.check_type))
        # Confirming makes no tax invoice (x4u_account gives each payment its advance tax invoice).
        self.assertFalse(order.invoice_ids.filtered(lambda move: move._x4u_is_final_invoice()))

    # O2 / O5: terms with no payment with the order go with the customer PO only
    def test_no_advance_terms(self):
        order = self._quote(self.env.ref("x4u_setup_base.payment_term_60_days"))
        self.assertFalse(order.x4u_advance_due)
        self._attach_po(order)
        order.action_x4u_send_to_accountant()
        order.with_user(self.accountant).action_x4u_po_match()
        order.with_user(self.accountant).action_confirm()
        self.assertEqual(order.state, "sale")
        self.assertFalse(order.with_env(self.env).x4u_proforma_ids)

    # Q1-Q4: the Salesperson makes the one PI of the order, before the payment; it freezes the order
    # The user, 2026-11-26 (fewer steps): Check & Confirm - PO Matches, the first payment and Confirm
    # in one screen for the Accountant
    def test_check_and_confirm(self):
        order = self._send()
        wizard_action = order.with_user(self.accountant).action_x4u_check_confirm()
        wizard = self.env["x4u.sale.check.confirm"].with_user(self.accountant).browse(wizard_action["res_id"])
        self.assertEqual(wizard.amount, order._x4u_next_amount(), "the first payment of the schedule")
        self.assertEqual(wizard.journal_id.type, "bank")
        self.assertEqual(wizard.lpo_attachment_ids.mapped("name"), ["PO-123.pdf"])
        wizard.action_confirm()
        self.env.invalidate_all()
        self.assertEqual((order.state, order.x4u_po_check), ("sale", "match"))
        payment = order.sudo().x4u_advance_payment_ids
        self.assertEqual(len(payment), 1)
        self.assertEqual(payment.amount, wizard.amount)
        self.assertEqual(payment.x4u_proforma_id, order.x4u_proforma_id)
        self.assertNotEqual(payment.state, "draft")
        self.assertFalse(self._todo(order, self.check_type), "the check is done")
        with self.assertRaisesRegex(UserError, "not waiting for the Accountant"):
            order.with_user(self.accountant).action_x4u_check_confirm()

    def test_check_and_confirm_already_paid(self):
        order = self._send()
        self._pay(order)
        wizard_action = order.with_user(self.accountant).action_x4u_check_confirm()
        wizard = self.env["x4u.sale.check.confirm"].with_user(self.accountant).browse(wizard_action["res_id"])
        self.assertEqual(wizard.amount, 0.0, "the payment is already recorded")
        wizard.action_confirm()
        self.assertEqual(order.state, "sale")
        self.assertEqual(len(order.sudo().x4u_advance_payment_ids), 1, "no second payment")
        with self.assertRaises(AccessError):
            order.with_user(self.salesperson).action_x4u_check_confirm()

    def test_salesperson_makes_the_pi(self):
        order = self._quote(self.env.ref("x4u_setup_base.payment_term_50_50"))
        proforma = self._pi(order)
        # Q1 (the user, 2026-11-19): its own number, PI001, PI002...
        self.assertRegex(proforma.name, r"^PI\d{3,}$")
        self.assertEqual(order.x4u_proforma_id, proforma)
        self.assertEqual((proforma.state, proforma.amount_due, proforma.amount_paid), ("issued", 26250.0, 0.0))
        self.assertEqual(proforma.amount_remaining, 52500.0)
        with self.assertRaisesRegex(UserError, "already has its PI"):
            self._pi(order)
        html = self.env["ir.actions.report"]._render_qweb_html("x4u_sale.action_report_proforma", proforma.ids)[0]
        for text in (b"This is not a tax invoice", b"Amount Due Now", proforma.name.encode(), b"Salesperson"):
            self.assertIn(text, html)
        self.assertIn(order.user_id.name.encode(), html)
        # Q4 / v0.9 C2: the customer has the PI: the order stays as on it until Back to Quotation
        # (Cancel PI does the same).
        with self.assertRaisesRegex(UserError, "Back to Quotation"):
            order.write({"order_line": [Command.update(order.order_line.id, {"product_uom_qty": 2})]})
        with self.assertRaisesRegex(UserError, "Back to Quotation"):
            order.write({"payment_term_id": self.term.id})
        proforma.action_cancel()
        self.assertEqual(proforma.state, "cancel")
        self.assertEqual(order.x4u_stage, "quotation", "cancelling the PI opens the quotation again")
        order.write({"order_line": [Command.update(order.order_line.id, {"product_uom_qty": 2})]})
        again = self._pi(order)
        self.assertRegex(again.name, r"^PI\d{3,}$")
        self.assertNotEqual(again.name, proforma.name, "the next number")
        self.assertEqual(again.amount_due, 52500.0, "50% of the new total")
        # Q7: another Salesperson does not see it.
        other = new_test_user(self.env, login="x4u_pay_other_pi", groups="base.group_user,sales_team.group_sale_salesman")
        self.assertFalse(self.env["x4u.sale.proforma"].with_user(other).search([("id", "=", again.id)]))

    # Q5 / Q6: every payment goes on the same PI: Partially Paid, then Paid
    def test_payments_on_the_pi(self):
        order = self._sell()
        proforma = order.x4u_proforma_id
        self._pay(order, amount=10000.0)
        self.assertEqual(len(order.x4u_proforma_ids), 1, "one PI for the order")
        self.assertEqual(
            (proforma.amount_paid, proforma.amount_remaining, proforma.amount_due), (25750.0, 26750.0, 5750.0)
        )
        self.assertEqual(order.x4u_schedule_ids.mapped("state"), ["paid", "partial", "not_paid"])
        self.assertEqual((order.x4u_amount_advance, order.x4u_amount_remaining), (25750.0, 26750.0))
        payment = self._pay(order)
        self.assertEqual(payment.amount, 5750.0, "the rest of the second payment")
        self.assertEqual(payment.x4u_proforma_id, proforma)
        with self.assertRaisesRegex(UserError, "has a payment"):
            proforma.with_user(self.salesperson).action_cancel()
        self._pay(order)
        self.assertEqual((proforma.state, proforma.amount_remaining, proforma.amount_due), ("paid", 0.0, 0.0))
        self.assertEqual(len(proforma.payment_ids), 4)
        # A payment made by hand for the order goes on its PI too.
        manual = self.env["account.payment"].with_user(self.accountant).create(
            {
                "payment_type": "inbound",
                "partner_type": "customer",
                "partner_id": self.customer.id,
                "amount": 1.0,
                "x4u_sale_order_id": order.id,
            }
        )
        self.assertEqual(manual.x4u_proforma_id, proforma)
        self.assertFalse(order.invoice_ids.filtered(lambda move: move._x4u_is_final_invoice()))

    # S3: Custom: the Salesperson writes the schedule (100% in all), frozen once sent
    def test_custom_schedule(self):
        order = self._quote(self.custom)
        self.assertEqual(order.x4u_schedule_ids.mapped("percent"), [100.0])
        first = order.x4u_schedule_ids
        with self.assertRaises(ValidationError), self.cr.savepoint():
            order.write(
                {
                    "x4u_schedule_ids": [
                        Command.update(first.id, {"percent": 20.0}),
                        Command.create({"percent": 30.0, "trigger": "shipment", "sequence": 20}),
                        Command.create({"percent": 45.0, "trigger": "delivery", "sequence": 30}),
                    ]
                }
            )
        order.write(
            {
                "x4u_schedule_ids": [
                    Command.update(first.id, {"percent": 20.0}),
                    Command.create({"percent": 30.0, "trigger": "shipment", "sequence": 20}),
                    Command.create({"percent": 50.0, "trigger": "delivery", "sequence": 30}),
                ]
            }
        )
        self.assertIn("20% With Order, 30% Before Shipment, 50% Before Delivery", order.message_ids[0].body)
        self.assertTrue(order.x4u_pay_before_delivery)
        self._attach_po(order)
        self._pi(order)
        self._attach_receipt(order)
        order.action_x4u_send_to_accountant()
        with self.assertRaises(UserError), self.cr.savepoint():
            order.write({"x4u_schedule_ids": [Command.update(first.id, {"percent": 25.0})]})
        order.with_user(self.accountant).action_x4u_po_match()
        payment = self._pay(order)
        self.assertEqual(payment.amount, 10500.0)
        order.with_user(self.accountant).action_confirm()
        self.assertEqual(order.x4u_schedule_ids.mapped("amount_total"), [10500.0, 15750.0, 26250.0])

    # S2: the standard terms fill the schedule; the Salesperson cannot change it
    def test_standard_terms_fill_the_schedule(self):
        order = self._quote(self.env.ref("x4u_setup_base.payment_term_50_50"))
        self.assertEqual(order.x4u_schedule_ids.mapped("trigger"), ["order", "delivery"])
        self.assertTrue(order.x4u_pay_before_delivery)
        with Form(order) as form:
            form.payment_term_id = self.env.ref("x4u_setup_base.payment_term_60_days")
        line = order.x4u_schedule_ids
        self.assertEqual((line.percent, line.trigger, line.days), (100.0, "invoice", 60))
        self.assertFalse(order.x4u_pay_before_delivery)
        with self.assertRaises(UserError), self.cr.savepoint():
            line.write({"percent": 50.0})
        order.payment_term_id = self.env.ref("x4u_setup_base.payment_term_120_days")
        self.assertEqual(order.x4u_schedule_ids.days, 120)

    # O8: one tax invoice for the whole order; it applies the payments of this order only
    def test_tax_invoice_applies_the_payments(self):
        order = self._sell()
        self._pay(order)
        other = self._sell()
        invoice = self._tax_invoice(order)
        # With x4u_account each payment has its advance tax invoice, and this one deducts them.
        advances = order.invoice_ids.filtered(lambda move: not move._x4u_is_final_invoice())
        self.assertEqual(invoice.amount_total + sum(advances.mapped("amount_total")), 52500.0, "the order invoiced once")
        self.assertEqual(invoice.amount_residual, 21000.0)
        if not advances:
            self.assertEqual(invoice.payment_state, "partial")
            self.assertIn(order.x4u_proforma_id.name, invoice.message_ids[0].body)
        self.assertEqual(set(order.x4u_proforma_ids.mapped("state")), {"invoiced"})
        self.assertEqual(order.x4u_amount_remaining, 21000.0)
        self.assertFalse(order.x4u_final_invoice_paid)
        self.assertEqual(other.x4u_amount_remaining, 36750.0)
        self.env["account.payment.register"].with_user(self.accountant).with_context(
            active_model="account.move", active_ids=invoice.ids
        ).create({})._create_payments()
        self.env.invalidate_all()
        self.assertIn(invoice.payment_state, ("in_payment", "paid"))
        self.assertEqual(order.x4u_amount_remaining, 0.0)
        self.assertTrue(order.x4u_final_invoice_paid)
        self.assertEqual(order.x4u_schedule_ids.mapped("state"), ["paid", "paid", "paid"])

    # S13: a cancelled payment leaves the PI; the next one goes on it again
    def test_cancel_payment(self):
        order = self._sell()
        payment = self._pay(order)
        proforma = payment.x4u_proforma_id
        with self.assertRaises(UserError):
            proforma.unlink()
        payment.with_user(self.accountant).action_cancel()
        self.env.invalidate_all()
        self.assertEqual((proforma.state, proforma.amount_paid), ("partial", 15750.0))
        self.assertEqual(order.x4u_amount_advance, 15750.0)
        self.assertEqual(order.x4u_schedule_ids.mapped("state"), ["paid", "not_paid", "not_paid"])
        again = self._pay(order)
        self.assertEqual(again.x4u_proforma_id, proforma)
        self.assertEqual(proforma.amount_paid, 31500.0)

    # 100% advance: paid before the Confirm, then the tax invoice is paid by it
    def test_full_advance(self):
        order = self._sell(self.env.ref("x4u_setup_base.payment_term_advance_100"))
        self.assertEqual(order.x4u_schedule_ids.mapped("trigger"), ["order"])
        proforma = order.x4u_proforma_ids
        self.assertEqual((proforma.state, proforma.amount_paid, proforma.amount_remaining), ("paid", 52500.0, 0.0))
        self.assertEqual(order.x4u_amount_remaining, 0.0)
        self.assertFalse(order.x4u_final_invoice_paid)
        invoice = self._tax_invoice(order)
        self.assertEqual(invoice.amount_residual, 0.0)
        self.assertEqual(proforma.state, "invoiced")
        self.assertTrue(order.x4u_final_invoice_paid)

    # S12: a due date on a payment is a to-do for the Accountant until that payment is made
    def test_due_dates(self):
        order = self._sell()
        second = order.x4u_schedule_ids[1]
        due = fields.Date.add(fields.Date.today(), days=14)
        action = order.with_user(self.accountant).action_x4u_due_dates()
        self.assertEqual(action["domain"], [("order_id", "=", order.id)])
        second.with_user(self.accountant).write({"date_due": due})
        todo = order.activity_ids.filtered(lambda a: "Follow up" in (a.summary or ""))
        self.assertEqual((todo.user_id, todo.date_deadline), (self.accountant, due))
        self.assertIn("payment 2/3", todo.summary)
        with self.assertRaises(AccessError):
            second.with_user(self.salesperson).write({"date_due": fields.Date.today()})
        self._pay(order)
        self.assertFalse(order.activity_ids.filtered(lambda a: "Follow up" in (a.summary or "")))

    # O7: a receipt of a later payment, attached by the Salesperson, tells the Accountant
    def test_later_receipt_tells_the_accountant(self):
        order = self._sell()
        self._attach_receipt(order.with_user(self.salesperson), "Transfer-2.pdf")
        todo = order.activity_ids.filtered(lambda a: "Payment receipt" in (a.summary or ""))
        self.assertEqual(todo.user_id, self.accountant)

    # §7 / Q7: the Salesperson sees the amounts and the PI of his orders, not the payments
    def test_salesperson_rights(self):
        order = self._sell()
        as_salesperson = order.with_user(self.salesperson)
        self.assertEqual((as_salesperson.x4u_amount_advance, as_salesperson.x4u_amount_remaining), (15750.0, 36750.0))
        proforma = order.x4u_proforma_ids.with_user(self.salesperson)
        self.assertEqual(proforma.read(["state", "amount_paid"])[0]["amount_paid"], 15750.0)
        with self.assertRaises(AccessError):
            proforma.read(["payment_ids"])
        with self.assertRaises(AccessError):
            as_salesperson.action_x4u_register_payment()
        with self.assertRaises(AccessError):
            as_salesperson.action_x4u_create_tax_invoice()
        wizard = (
            self.env["sale.advance.payment.inv"]
            .with_user(self.salesperson)
            .with_context(active_model="sale.order", active_ids=order.ids)
            .create({"advance_payment_method": "delivered"})
        )
        with self.assertRaises(AccessError):
            wizard.create_invoices()
        # S4: the Orders tab of the customer, one list per user (not the first user's list for all)
        other = new_test_user(self.env, login="x4u_pay_other_sales", groups="base.group_user,sales_team.group_sale_salesman")
        self.assertNotIn(order, self.customer.with_user(other).x4u_sale_order_ids)
        self.assertIn(order, self.customer.with_user(self.salesperson).x4u_sale_order_ids)
        self.assertIn(order, self.customer.with_user(self.accountant).x4u_sale_order_ids)

    # ------------------------------------------------------------------
    # v0.9: Quotation, Accepted, With Accountant, Returned to Sales, Confirmed (C1-C6)
    # ------------------------------------------------------------------

    def test_confirm_quotation_locks_and_opens_nothing(self):
        order = self._quote()
        self.assertEqual(order.x4u_stage, "quotation")
        order.with_user(self.salesperson).action_x4u_accept()
        self.assertEqual(order.x4u_stage, "accepted")
        self.assertEqual(order.state, "draft", "nothing made, bought, reserved or posted")
        self.assertEqual(order.x4u_accepted_user_id, self.salesperson)
        for user in (self.salesperson, self.accountant):
            with self.assertRaisesRegex(UserError, "Back to Quotation"):
                order.with_user(user).order_line.price_unit = 40000.0
        # The customer PO and the payment receipt still come in.
        self._attach_po(order.with_user(self.salesperson))
        # The customer wants a change: Back to Quotation cancels the PI and unlocks.
        proforma = self._pi(order)
        order.with_user(self.salesperson).action_x4u_back_to_quotation()
        self.assertEqual(order.x4u_stage, "quotation")
        self.assertEqual(proforma.state, "cancel")
        order.with_user(self.salesperson).order_line.price_unit = 40000.0
        self.assertEqual(order.amount_untaxed, 40000.0)

    def test_pi_first_or_po_first(self):
        # The customer wants the PI first: Confirm Quotation, Create PI, then the PO and the payment.
        first = self._quote()
        first.with_user(self.salesperson).action_x4u_accept()
        proforma = self._pi(first)
        self.assertEqual(proforma.state, "issued")
        self._attach_po(first.with_user(self.salesperson))
        self._attach_receipt(first.with_user(self.salesperson))
        first.with_user(self.salesperson).action_x4u_send_to_accountant()
        self.assertEqual(first.x4u_stage, "with_accountant")
        self.assertEqual(first._x4u_active_proforma(), proforma, "the same PI goes to the Accountant")
        # The PO came first: straight to Send to Accountant, which accepts it and makes the PI.
        second = self._quote()
        self._attach_po(second.with_user(self.salesperson))
        self._attach_receipt(second.with_user(self.salesperson))
        second.with_user(self.salesperson).action_x4u_send_to_accountant()
        self.assertTrue(second.x4u_accepted_date)
        self.assertTrue(second._x4u_active_proforma())
        self.assertEqual(second.x4u_stage, "with_accountant")

    def test_checklist_from_terms_and_customer(self):
        trade = self.env.ref("x4u_sale.document_type_trade_license")
        self.customer.x4u_document_type_ids = [Command.set(trade.ids)]
        order = self._quote()
        order.with_user(self.salesperson).action_x4u_accept()
        self.assertEqual(order.x4u_document_ids.type_id, trade, "the customer's documents on the order")
        labels = [label for label, _done in order._x4u_checklist()]
        self.assertTrue(any("PO" in label for label in labels))
        self.assertTrue(any("first payment" in label for label in labels), "30/30/40: a payment with the order")
        self.assertIn("Trade Licence", labels)
        self._attach_po(order.with_user(self.salesperson))
        self._attach_receipt(order.with_user(self.salesperson))
        with self.assertRaisesRegex(UserError, "Trade Licence"):
            order.with_user(self.salesperson).action_x4u_send_to_accountant()
        order.with_user(self.salesperson).x4u_document_ids.attachment_ids = [Command.link(self._file("licence.pdf", order).id)]
        order.with_user(self.salesperson).action_x4u_send_to_accountant()
        self.assertEqual(order.x4u_stage, "with_accountant")
        self.assertIn("fa-check-circle", order.x4u_checklist_html)
        # Deferred terms: no payment, no receipt on the checklist.
        deferred = self._quote(self.env.ref("account.account_payment_term_30days"))
        self.assertFalse(any("first payment" in label for label, _done in deferred._x4u_checklist()))

    def test_returned_and_confirmed(self):
        order = self._send()
        order.with_user(self.accountant)._x4u_po_mismatch("Quantity differs")
        self.assertEqual(order.x4u_stage, "returned")
        with self.assertRaisesRegex(UserError, "Back to Quotation"):
            order.with_user(self.salesperson).order_line.product_uom_qty = 2
        order.with_user(self.salesperson).action_x4u_send_to_accountant()
        self.assertEqual(order.x4u_stage, "with_accountant")
        with self.assertRaises(UserError):
            order.with_user(self.salesperson).action_x4u_back_to_quotation()
        order.with_user(self.accountant).action_x4u_po_match()
        self._pay(order)
        order.with_user(self.accountant).action_confirm()
        self.assertEqual(order.x4u_stage, "confirmed")
        self.env.cr.precommit.run()  # the chatter tracking runs at the commit
        stages = order.sudo().message_ids.tracking_value_ids.filtered(lambda t: t.field_id.name == "x4u_stage")
        self.assertTrue(stages, "each step in the chatter")

    def test_back_to_quotation_after_a_payment(self):
        order = self._send()
        self._pay(order)
        order.with_user(self.accountant)._x4u_po_mismatch("Wrong price")
        with self.assertRaisesRegex(UserError, "payment"):
            order.with_user(self.salesperson).action_x4u_back_to_quotation()
