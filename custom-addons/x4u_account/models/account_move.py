import math
import re
from datetime import datetime

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.osv import expression
from odoo.tools import SQL, float_compare

from .account_payment import OPEN_PDC_STATES


class AccountMove(models.Model):
    _inherit = "account.move"

    def _get_invoice_in_payment_state(self):
        """A bill or invoice paid by a cheque the bank has not paid yet is In Payment, not Paid
        (spec §2 P8, §12). Only cheques: other payments keep Odoo Community's behaviour (Paid at once)."""
        state = super()._get_invoice_in_payment_state()
        if state == "paid" and len(self) == 1:
            if any(pay.x4u_pdc_state in OPEN_PDC_STATES for pay in self.sudo()._get_reconciled_payments()):
                return "in_payment"
        return state

    # Odoo's dependencies (account 18.0) plus the cheque status.
    @api.depends(
        "amount_residual", "move_type", "state", "company_id", "reconciled_payment_ids.state",
        "reconciled_payment_ids.x4u_pdc_state",
    )
    def _compute_payment_state(self):
        """A deposited customer cheque is matched in PDC Received, so Odoo says Paid; it stays
        In Payment until the bank clears it (spec §12 K4)."""
        res = super()._compute_payment_state()
        for move in self:
            if move.payment_state == "paid" and move.is_invoice(True) and any(
                pay.x4u_pdc_state in OPEN_PDC_STATES for pay in move.sudo().reconciled_payment_ids
            ):
                move.payment_state = "in_payment"
        return res

    def _stock_account_prepare_anglo_saxon_out_lines_vals(self):
        """Spec §20 P2: the cost of sales is posted by the delivery (Dr Cost of Sales / Cr Inventory),
        so the stock output account is the cost of sales itself. Odoo would still add Dr and Cr Cost
        of Sales on the invoice, the same amount on the same account: they are left out."""
        vals_list = super()._stock_account_prepare_anglo_saxon_out_lines_vals()
        accounts = {}
        for vals in vals_list:
            accounts.setdefault(vals.get("cogs_origin_id"), set()).add(vals.get("account_id"))
        return [vals for vals in vals_list if len(accounts[vals.get("cogs_origin_id")]) > 1]

    def _x4u_check_trn(self):
        """Spec §21 V2: an invoice, bill or credit note of a UAE company to a VAT registered contact is
        confirmed only with its TRN (FTA: the recipient's TRN is on the tax invoice)."""
        missing = self.filtered(
            lambda move: move.is_invoice()
            and move.company_id.account_fiscal_country_id.code == "AE"
            and move.commercial_partner_id.x4u_vat_registered
            and not move.commercial_partner_id.vat
        )
        if missing:
            raise UserError(
                _(
                    "%(partners)s is VAT registered but has no TRN. Add the TRN on the contact before confirming %(moves)s.",
                    partners=", ".join(sorted(set(missing.commercial_partner_id.mapped("display_name")))),
                    moves=", ".join(missing.mapped("display_name")),
                )
            )

    def _x4u_delivered_not_invoiced(self, partner, product):
        """Spec §32: the quantity of a stock product that left for the customer on delivery notes without a
        sales order (what came back is taken off) and is on no confirmed hand-made invoice yet, in the
        product's unit. Credit notes give their quantity back."""
        self.ensure_one()
        domain = [
            ("company_id", "=", self.company_id.id),
            ("product_id", "=", product.id),
            ("state", "=", "done"),
            ("sale_line_id", "=", False),
            ("picking_id.partner_id.commercial_partner_id", "=", partner.id),
        ]
        moves = self.env["stock.move"].sudo().search(domain)
        quantity = 0.0
        for move in moves:
            done = move.product_uom._compute_quantity(move.quantity, product.uom_id, round=False)
            if move.location_dest_id.usage == "customer" and move.location_id.usage != "customer":
                quantity += done
            elif move.location_id.usage == "customer" and move.location_dest_id.usage != "customer":
                quantity -= done
        invoiced = self.env["account.move.line"].sudo().search([
            ("company_id", "=", self.company_id.id),
            ("product_id", "=", product.id),
            ("parent_state", "=", "posted"),
            ("display_type", "=", "product"),
            ("move_id.move_type", "in", ("out_invoice", "out_refund")),
            ("move_id.commercial_partner_id", "=", partner.id),
            ("sale_line_ids", "=", False),
        ])
        for line in invoiced:
            sign = 1 if line.move_id.move_type == "out_invoice" else -1
            quantity -= sign * line.product_uom_id._compute_quantity(line.quantity, product.uom_id, round=False)
        return quantity

    def _x4u_check_stock_lines(self):
        """Spec §26 T2 (the go-live review, 2026-12-05): on a customer invoice a stock product (a
        generator, an engine, a part) comes from its sales order line - Create Tax Invoice on the order -
        where the delivery takes it out of the stock and posts its cost. Typed on an invoice made by hand
        it would post the revenue with nothing leaving the stock and no cost of sales.
        Spec §32 (the user, 2026-12-25): the delivery note may come first, without an order. It took the
        goods out and posted their cost, so what it delivered to this customer is invoiced by hand."""
        if self.env.context.get("x4u_allow_manual_stock_invoice"):
            return
        lines = self.sudo().filtered(lambda move: move.move_type == "out_invoice").invoice_line_ids.filtered(
            lambda line: line.display_type == "product" and line.product_id.is_storable and not line.sale_line_ids
        )
        left = {}  # shared by the lines and the invoices confirmed together
        refused = lines.browse()
        for line in lines:
            product, partner = line.product_id, line.move_id.commercial_partner_id
            key = (line.company_id, partner, product)
            if key not in left:
                left[key] = line.move_id._x4u_delivered_not_invoiced(partner, product)
            left[key] -= line.product_uom_id._compute_quantity(line.quantity, product.uom_id, round=False)
            if float_compare(left[key], 0.0, precision_rounding=product.uom_id.rounding) < 0:
                refused |= line
        if refused:
            raise UserError(
                _(
                    "%(moves)s: %(products)s is a stock product and no delivery note to %(partners)s covers this "
                    "quantity, or it is invoiced already. Validate the delivery note first, or make the invoice "
                    "from the sales order (Create Tax Invoice on the order).",
                    moves=", ".join(refused.move_id.mapped("display_name")),
                    products=", ".join(sorted(set(refused.product_id.mapped("display_name")))),
                    partners=", ".join(sorted(set(refused.move_id.commercial_partner_id.mapped("display_name")))),
                )
            )

    @api.model
    def _x4u_cron_due_reminder(self, days=2):
        """The accounting team, 2026-11-27: a to-do for the Accountant (Settings › Sales › Accountant)
        on each open customer invoice and vendor bill due in the next ``days`` days, once per amount due.
        Daily; a day the server is off is caught the next day."""
        user_id = int(self.env["ir.config_parameter"].sudo().get_param("x4u_sale.accountant_user_id") or 0)
        user = self.env["res.users"].sudo().browse(user_id).exists()
        if not user:
            return
        today = fields.Date.context_today(self)
        lines = self.env["account.move.line"].sudo().search([
            ("company_id", "in", user.company_ids.ids),
            ("parent_state", "=", "posted"),
            ("account_id.account_type", "in", ("asset_receivable", "liability_payable")),
            ("reconciled", "=", False),
            ("amount_residual", "!=", 0),
            ("date_maturity", ">=", today),
            ("date_maturity", "<=", fields.Date.add(today, days=days)),
        ])
        for line in lines.filtered(lambda l: l.move_id.is_invoice(True)):
            move = line.move_id
            summary = _("Due on %s", fields.Date.to_string(line.date_maturity))
            if move.activity_ids.filtered(lambda a, s=summary: a.user_id == user and a.summary == s):
                continue
            sale = move.is_sale_document(True)
            note = _(
                "%(what)s %(move)s of %(partner)s: %(amount)s due on %(date)s. %(todo)s",
                what=_("Customer invoice") if sale else _("Vendor bill"),
                move=move.name,
                partner=move.commercial_partner_id.display_name,
                amount=move.currency_id.format(abs(line.amount_residual_currency)),
                date=fields.Date.to_string(line.date_maturity),
                todo=_("Follow up the collection.") if sale else _("Prepare the payment."),
            )
            move.activity_schedule(
                "mail.mail_activity_data_todo", date_deadline=line.date_maturity, summary=summary,
                note=note, user_id=user.id,
            )

    def _post(self, soft=True):
        self._x4u_check_trn()
        self._x4u_check_stock_lines()
        posted = super()._post(soft)
        # Spec §9 S6: a line delivered before its invoice is settled by Odoo's own cost of sales;
        # one invoiced first is settled here when the delivery has also come.
        posted.filtered(lambda move: move.is_sale_document()).invoice_line_ids.sale_line_ids._x4u_settle_cogs()
        return posted


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    @api.model
    def search_read(self, domain=None, fields=None, offset=0, limit=None, order=None, **read_kwargs):
        records = super().search_read(domain=domain, fields=fields, offset=offset, limit=limit, order=order, **read_kwargs)
        # The accounting team, 2026-11-27: the Aged Partner Balance ages from the invoice date when its
        # configuration says so (report.account_financial_report.aged_partner_balance sets the flag).
        if self.env.context.get("x4u_age_from_date") and fields and "date_maturity" in fields and "date" in fields:
            for record in records:
                record["date_maturity"] = record["date"]
        return records

    x4u_deposit_payment_id = fields.Many2one(
        "account.payment", string="Deposited Cheque", copy=False, index="btree_not_null", readonly=True,
        help="On a cheque deposit entry: the customer cheque of this bank line (spec §12 K4).",
    )
    x4u_counterpart = fields.Char(
        string="Counterpart", compute="_compute_x4u_counterpart",
        help="The other side of the entry: where the amount came from or went (spec §22 G1), e.g. a petty cash "
        "payment shows 530xxx Fuel. The largest amounts first.",
    )
    x4u_search_all = fields.Char(
        string="All Fields", compute="_compute_x4u_search_all", search="_search_x4u_search_all",
        help="The search box of the General Ledger: each word is looked for in every column (spec §27).",
    )
    x4u_ledger_part = fields.Selection(
        [("customers", "Customers"), ("suppliers", "Suppliers"), ("bank", "Bank & Cash"), ("stock", "Stock")],
        string="Ledger Part", compute="_compute_x4u_ledger_part", search="_search_x4u_ledger_part",
        help="The buttons above the General Ledger (spec §30).",
    )
    x4u_cogs_sale_line_id = fields.Many2one(
        "sale.order.line", string="Cost of Sales For", copy=False, index="btree_not_null", readonly=True,
        help="Cost of sales posted when the delivery came after the invoice (spec §9 S6).",
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Spec §10: a bill line of a landed cost service is a landed cost line however it is made
        (from a PO, an import, code), not only when the product is picked on the screen."""
        Product = self.env["product.product"]
        for vals in vals_list:
            if "is_landed_costs_line" not in vals and vals.get("product_id"):
                product = Product.browse(vals["product_id"])
                if product.landed_cost_ok and product.type == "service":
                    vals["is_landed_costs_line"] = True
        return super().create(vals_list)

    def _compute_x4u_ledger_part(self):
        self.x4u_ledger_part = False

    @api.model
    def _search_x4u_ledger_part(self, operator, value):
        """Spec §30: the lines of a part of the ledger. Customers and Suppliers are the accounts of their ledgers, so
        the bank's side of a payment and the stock's side of a bill stay out."""
        parts = {
            "customers": ["|", ("account_id.account_type", "=", "asset_receivable"),
                          ("account_id.x4u_partner_advance", "=", "customer")],
            "suppliers": ["|", ("account_id.account_type", "=", "liability_payable"),
                          ("account_id.x4u_partner_advance", "=", "vendor")],
            "bank": [("account_id.account_type", "=", "asset_cash")],
            # INVENTORY in the account tree (focus_chart.py).
            "stock": [("account_id.code", "=like", "134%")],
        }
        values = [value] if isinstance(value, str) else value
        if operator not in ("=", "in") or not values or any(part not in parts for part in values):
            raise UserError(_("Choose Customers, Suppliers, Bank & Cash or Stock."))
        return expression.OR([parts[part] for part in values])

    def _compute_x4u_search_all(self):
        self.x4u_search_all = False

    @api.model
    def _x4u_search_word(self, word, inside=False):
        """Spec §27: the domain of a line with the word (or the whole sentence) in any column: entry number, reference,
        label, account, counterpart, partner, journal, product, tax, analytic (Job Order), amount or date.

        It is looked for at the start of a word: "at" is AT GENERATORS, not generATors. A word with a digit (an invoice
        number) is found anywhere, and so is every word with `inside`."""
        parts = word.split()
        anywhere = inside or any(char.isdigit() for char in parts[0])
        pattern = ("" if anywhere else "(^|[^[:alnum:]])") + "[[:space:]]+".join(map(re.escape, parts))
        python = re.compile(("" if anywhere else r"(?<![^\W_])") + r"\s+".join(map(re.escape, parts)), re.IGNORECASE)

        def ids(model, *names):
            """The records of a small table (partners, accounts...) with the word in one of these fields."""
            found = self.env[model].with_context(active_test=False).search(
                expression.OR([[(name, "ilike", "%".join(parts))] for name in names])
            )
            return found.filtered(lambda record: any(python.search(record[name] or "") for name in names)).ids

        accounts = ids("account.account", "name", "code")
        taxes = ids("account.tax", "name")
        own = SQL(
            "(SELECT id FROM account_move_line WHERE move_name ~* %(text)s OR ref ~* %(text)s OR name ~* %(text)s)",
            text=pattern,
        )
        self.flush_model(["move_name", "ref", "name"])
        domains = [
            [("id", "in", own)],
            [("account_id", "in", accounts)],
            [("partner_id", "in", ids("res.partner", "name", "ref", "vat", "x4u_other_names"))],
            [("journal_id", "in", ids("account.journal", "name"))],
            [("journal_id.code", "=ilike", word)],
            [("product_id", "in", ids("product.product", "name", "default_code"))],
            [("tax_ids", "in", taxes)],
            [("tax_line_id", "in", taxes)],
            [("matching_number", "=", word)],
        ]
        analytic = ids("account.analytic.account", "name", "code")
        if analytic:
            domains.append([("analytic_distribution", "in", analytic)])
        # The Counterpart column: an account on the other side of the same entry.
        if accounts:
            for side, other in ((">", "<"), ("<", ">")):
                domains.append([
                    ("balance", side, 0), ("move_id.line_ids", "any", [("balance", other, 0), ("account_id", "in", accounts)]),
                ])
        try:
            amount = float(word.replace(",", ""))
        except ValueError:
            amount = None
        if amount is not None and math.isfinite(amount):
            amount = abs(amount)
            domains += [
                [("debit", "=", amount)], [("credit", "=", amount)], [("amount_currency", "in", (amount, -amount))],
            ]
        for pattern in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
            try:
                day = datetime.strptime(word, pattern).date()
            except ValueError:
                continue
            domains += [[("date", "=", day)], [("invoice_date", "=", day)], [("date_maturity", "=", day)]]
        return expression.OR(domains)

    @api.model
    def _search_x4u_search_all(self, operator, value):
        """The most exact answer that finds something (the user, 2026-12-18):
        1. the words together, as written: "at generators" is the company AT GENERATORS, not every generator;
        2. every word in the line, each in any column: "acme 5,250" finds the line of 5,250 of Acme;
        3. the same, with the words also inside other words.
        With a button above the ledger (Customers, Stock...) the answer must be in that part (spec §30)."""
        if operator not in ("ilike", "like", "=", "=ilike", "not ilike", "!="):
            raise UserError(_("Type a word to search the General Ledger."))
        words = str(value or "").split()
        domain = expression.TRUE_DOMAIN
        part = self.env.context.get("x4u_ledger_part")
        inside_part = [("x4u_ledger_part", "=", part)] if part else expression.TRUE_DOMAIN
        if words:
            tries = [lambda: self._x4u_search_word(" ".join(words))] if len(words) > 1 else []
            tries += [
                lambda: expression.AND([self._x4u_search_word(word) for word in words]),
                lambda: expression.AND([self._x4u_search_word(word, inside=True) for word in words]),
            ]
            for attempt in tries:
                domain = attempt()
                if self.search_count(expression.AND([inside_part, domain]), limit=1):
                    break
        if operator in expression.NEGATIVE_TERM_OPERATORS:
            return [("id", "not in", self._search(domain))]
        return domain

    @api.depends("move_id.line_ids.account_id", "move_id.line_ids.balance")
    def _compute_x4u_counterpart(self):
        for line in self:
            others = line.move_id.line_ids - line
            # The opposite side (debit for a credit line); a zero line takes every other line.
            opposite = others.filtered(lambda other, l=line: (other.balance > 0) != (l.balance > 0) and other.balance)
            names = []
            for other in (opposite if line.balance else others).sorted(lambda o: -abs(o.balance)):
                name = "%s %s" % (other.account_id.code, other.account_id.name)
                if other.account_id != line.account_id and name not in names:
                    names.append(name)
            line.x4u_counterpart = ", ".join(names[:3]) + (" +%d" % (len(names) - 3) if len(names) > 3 else "")
