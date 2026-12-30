from lxml import etree

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import Form, TransactionCase, new_test_user, tagged


class X4uReferencesCase(TransactionCase):
    """A customer, a part in stock, and an order or a delivery of it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.customer = cls.env["res.partner"].create({"name": "X4U Test Reference Customer"})
        cls.part = cls.env["product.product"].create(
            {
                "name": "X4U Test Reference Filter",
                "type": "consu",
                "is_storable": True,
                "invoice_policy": "order",
                "categ_id": cls.env.ref("x4u_setup_base.categ_spare_parts").id,
                "list_price": 100.0,
            }
        )
        cls.warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.env["stock.quant"]._update_available_quantity(cls.part, cls.warehouse.lot_stock_id, 20)

    def _order(self, po=False):
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "client_order_ref": po,
                "order_line": [Command.create({"product_id": self.part.id, "product_uom_qty": 1, "price_unit": 100.0})],
            }
        )
        order.write({"state": "sale"})
        return order

    def _delivery(self, origin=False, order=None):
        picking = self.env["stock.picking"].create(
            {
                "partner_id": self.customer.id,
                "origin": origin,
                "picking_type_id": self.warehouse.out_type_id.id,
                "location_id": self.warehouse.lot_stock_id.id,
                "location_dest_id": self.env.ref("stock.stock_location_customers").id,
                "move_ids": [
                    Command.create(
                        {
                            "name": self.part.name,
                            "product_id": self.part.id,
                            "product_uom_qty": 1,
                            "product_uom": self.part.uom_id.id,
                            "location_id": self.warehouse.lot_stock_id.id,
                            "location_dest_id": self.env.ref("stock.stock_location_customers").id,
                            "sale_line_id": order.order_line.id if order else False,
                        }
                    )
                ],
            }
        )
        picking.action_confirm()
        picking.move_ids.write({"quantity": 1, "picked": True})
        picking._action_done()
        self.assertEqual(picking.state, "done")
        return picking

    def _invoice(self, order=None, post=True):
        line = {"product_id": self.part.id, "quantity": 1, "price_unit": 100.0, "tax_ids": [Command.clear()]}
        if order:
            line["sale_line_ids"] = [Command.set(order.order_line.ids)]
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.customer.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": [Command.create(line)],
            }
        )
        if post:
            invoice.action_post()
        self.env.invalidate_all()
        return invoice

    def _html(self, report, record):
        return self.env["ir.actions.report"]._render_qweb_html(report, record.ids)[0].decode()


@tagged("post_install", "-at_install")
class TestX4uReferences(X4uReferencesCase):
    """The accountants, 2026-12-29 (x4u_sale spec §11): Quotation / PI, PO, delivery note and tax invoice name
    each other, made from the order or by hand."""

    def test_from_the_order(self):
        order = self._order("LPO-7781")
        delivery = self._delivery(order=order)
        self.assertFalse(delivery.x4u_invoice_names, "not invoiced yet")
        invoice = self._invoice(order)
        self.assertEqual(invoice.x4u_delivery_ids, delivery)
        self.assertEqual(invoice.x4u_delivery_names, delivery.name)
        self.assertEqual(delivery.x4u_invoice_names, invoice.name)
        self.assertEqual((invoice.x4u_customer_po, delivery.x4u_customer_po), ("LPO-7781", "LPO-7781"))
        self.assertEqual(invoice.x4u_quotation_ref, order.name)
        self.assertTrue(invoice.x4u_po_from_order and delivery.x4u_po_from_order)
        printed = self._html("account.report_invoice", invoice)
        for text in ("Quotation / PI", order.name, "PO Number", "LPO-7781", "Delivery Note", delivery.name):
            self.assertIn(text, printed)
        printed = self._html("stock.report_deliveryslip", delivery)
        for text in ("PO Number", "LPO-7781", "Tax Invoice", invoice.name):
            self.assertIn(text, printed)
        self.assertNotIn("Quotation / PI", printed)
        self.assertNotIn("Customer Reference", printed, "the same number is not printed twice")
        # Found by each other's number.
        Move, Picking = self.env["account.move"], self.env["stock.picking"]
        self.assertIn(invoice, Move.search([("x4u_delivery_ids", "ilike", delivery.name)]))
        self.assertIn(invoice, Move.search([("x4u_customer_po", "ilike", "7781")]))
        self.assertIn(delivery, Picking.search([("x4u_invoice_ids", "ilike", invoice.name)]))
        self.assertIn(delivery, Picking.search([("x4u_customer_po", "ilike", "7781")]))

    def test_delivery_by_hand_with_the_order_in_source(self):
        """WH/OUT/00002 of the user's trial: made by hand, S003 typed in Source Document."""
        order = self._order("LPO-7782")
        delivery = self._delivery(origin=order.name)
        other = self._delivery(origin=f"{order.name}9")
        invoice = self._invoice(order)
        self.assertEqual(invoice.x4u_delivery_ids, delivery)
        self.assertEqual(delivery.x4u_invoice_names, invoice.name)
        self.assertEqual(delivery.x4u_customer_po, "LPO-7782")
        self.assertFalse(other.x4u_invoice_names)

    def test_po_typed_when_the_order_has_none(self):
        order = self._order()
        delivery = self._delivery(order=order)
        invoice = self._invoice(order)
        invoice.x4u_customer_po = "PO-55"
        self.env.invalidate_all()
        self.assertEqual((invoice.x4u_customer_po, delivery.x4u_customer_po), ("PO-55", "PO-55"))

    def test_invoice_by_hand_finds_its_delivery(self):
        delivery = self._delivery()
        delivery.x4u_customer_po = "PO-66"
        invoice = self._invoice()
        self.assertEqual(invoice.x4u_delivery_ids, delivery)
        self.assertEqual(delivery.x4u_invoice_names, invoice.name)
        self.assertEqual(invoice.x4u_customer_po, "PO-66")
        invoice.x4u_quotation_ref = "S077 / PI077"
        self.env.invalidate_all()
        self.assertEqual(invoice.x4u_quotation_ref, "S077 / PI077")
        # Two that fit: the accountant chooses.
        first, second = self._delivery(), self._delivery()
        invoice = self._invoice()
        self.assertFalse(invoice.x4u_delivery_ids)
        invoice.x4u_delivery_ids = second
        self.env.invalidate_all()
        self.assertEqual(invoice.x4u_delivery_ids, second)
        self.assertEqual(second.x4u_invoice_names, invoice.name)
        self.assertFalse(first.x4u_invoice_names)

    def test_each_role_opens_its_document(self):
        """An accountant with no Inventory, a storekeeper with no Accounting."""
        order = self._order("LPO-7783")
        delivery = self._delivery(order=order)
        invoice = self._invoice(order)
        accountant = new_test_user(self.env, login="x4u_ref_accountant", groups="base.group_user,account.group_account_invoice")
        storekeeper = new_test_user(self.env, login="x4u_ref_store", groups="base.group_user,stock.group_stock_user")
        with Form(invoice.with_user(accountant)) as form:
            self.assertEqual(form.x4u_delivery_names, delivery.name)
        with Form(delivery.with_user(storekeeper)) as form:
            self.assertEqual(form.x4u_invoice_names, invoice.name)
            self.assertEqual(form.x4u_customer_po, "LPO-7783")

    # x4u_account spec §35: debit lines first ------------------------------------

    def test_debit_lines_first(self):
        arch = etree.fromstring(self.env["account.move"].get_view(self.env.ref("account.view_move_form").id, "form")["arch"])
        orders = {node.get("default_order") for node in arch.xpath("//field[@name='line_ids']/list")}
        self.assertEqual(orders, {"credit, sequence, id"})
        account = self.env["account.account"].search(
            [("company_ids", "in", self.company.ids), ("account_type", "=", "expense")], limit=1
        )
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "line_ids": [
                    Command.create({"account_id": account.id, "name": "credit", "credit": 30.0}),
                    Command.create({"account_id": account.id, "name": "debit 1", "debit": 10.0}),
                    Command.create({"account_id": account.id, "name": "debit 2", "debit": 20.0}),
                ],
            }
        )
        move.action_post()
        report = self.env["report.account_financial_report.journal_ledger"]
        lines = self.env["account.move.line"].search(
            [("move_id", "=", move.id)], order=report._get_move_lines_order(move.ids, None, [])
        )
        self.assertEqual(lines.mapped("name"), ["debit 1", "debit 2", "credit"])
        # The Journal Items list, with the Counterpart column; the ledgers keep Odoo's order.
        Line = self.env["account.move.line"]
        for xmlid in ("account.action_account_moves_all", "account.action_account_moves_all_a"):
            view = self.env.ref(xmlid).view_id
            arch = etree.fromstring(Line.get_view(view.id, "list")["arch"])
            self.assertTrue(arch.xpath("//field[@name='x4u_counterpart']"))
            lines = Line.search([("move_id", "=", move.id)], order=arch.get("default_order"))
            self.assertEqual(lines.mapped("name"), ["debit 1", "debit 2", "credit"], xmlid)
        ledger = self.env.ref("x4u_account.x4u_ledger_by_account_action").view_id
        self.assertFalse(etree.fromstring(Line.get_view(ledger.id, "list")["arch"]).get("default_order"))

    # x4u_account spec §34: the Aged Partner Balance ------------------------------

    def _aged(self, **values):
        Wizard = self.env["aged.partner.balance.report.wizard"]
        return Wizard.create({"company_id": self.company.id, **values})

    def test_aged_balance_opens_on_everybody(self):
        with Form(self.env["aged.partner.balance.report.wizard"]) as form:
            self.assertTrue(form.receivable_accounts_only and form.payable_accounts_only)
            types = {self.env["account.account"].browse(i).account_type for i in form.account_ids.ids}
        self.assertEqual(types, {"asset_receivable", "liability_payable"})
        self._invoice(self._order())
        contact = self.env["res.partner"].create({"name": "Contact", "parent_id": self.customer.id})
        wizard = self._aged(partner_ids=[Command.set(contact.ids)])
        self.assertIn(self.customer.id, wizard._prepare_report_data()["partner_ids"], "the contact's company")
        self.assertTrue(wizard.button_export_html())

    def test_aged_balance_says_why_it_is_empty(self):
        partner = [Command.set(self.customer.ids)]
        with self.assertRaisesRegex(UserError, "All its invoices are paid"):
            self._aged(partner_ids=partner).button_export_html()
        self._invoice(self._order())
        payable = self.env["account.account"].search(
            [("company_ids", "in", self.company.ids), ("account_type", "=", "liability_payable")], limit=1
        )
        with self.assertRaisesRegex(UserError, "There are open amounts in"):
            self._aged(partner_ids=partner, account_ids=[Command.set(payable.ids)]).button_export_pdf()
        tomorrow = fields.Date.add(fields.Date.today(), days=1)
        with self.assertRaisesRegex(UserError, "is after the report's date"):
            self._aged(date_from=tomorrow).button_export_xlsx()
