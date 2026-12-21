from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.osv import expression

# Days since the invoice date (the last limit of each column), as the Aged Partner Balance of 4U.
AGES = [(30, "0 - 30 days"), (60, "31 - 60 days"), (90, "61 - 90 days"), (None, "Over 90 days")]


class X4uStatement(models.TransientModel):
    """Spec §31: the statement sent to a customer (or checked with a supplier) to agree on the balance.

    Only the lines of the customer's own account: the bank's side of a payment and the stock's side of a
    delivery are not in it. Everything is as it was at the end of `date_to`: an invoice paid after that
    day is still open."""

    _name = "x4u.statement"
    _description = "Statement of Account"

    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    side = fields.Selection(
        [("customer", "Customers"), ("supplier", "Suppliers")], string="Statement For", required=True, default="customer"
    )
    partner_ids = fields.Many2many("res.partner", string="Names")
    kind = fields.Selection(
        [("open", "Open Invoices"), ("activity", "All Movements")], string="Show", required=True, default="open"
    )
    date_from = fields.Date(string="From")
    date_to = fields.Date(string="To", required=True, default=fields.Date.context_today)

    @api.model
    def default_get(self, fields_list):
        """Opened from a customer, or from the ones ticked in a list."""
        res = super().default_get(fields_list)
        if self.env.context.get("active_model") == "res.partner" and not res.get("partner_ids"):
            partners = self.env["res.partner"].browse(self.env.context.get("active_ids") or []).commercial_partner_id
            res["partner_ids"] = [(6, 0, partners.ids)]
            if "default_side" not in self.env.context:
                mode = self.env.context.get("res_partner_search_mode")
                supplier = all(partner.supplier_rank > partner.customer_rank for partner in partners)
                res["side"] = "supplier" if partners and (mode == "supplier" or (not mode and supplier)) else "customer"
        return res

    def _compute_display_name(self):
        for wizard in self:
            wizard.display_name = _("Statement of Account")

    # ---- the buttons

    @api.model
    def x4u_open(self, params):
        """The Statement button above the ledgers: the customers on the screen (or ticked), and its dates."""
        Line = self.env["account.move.line"]
        domain = [("id", "in", params["ids"])] if params.get("ids") else params.get("domain") or []
        side = params.get("side")
        if side not in ("customer", "supplier"):
            owed = Line.search_count(expression.AND([domain, [("account_id.account_type", "=", "asset_receivable")]]))
            owing = Line.search_count(expression.AND([domain, [("account_id.account_type", "=", "liability_payable")]]))
            side = "supplier" if owing > owed else "customer"
        own = [("x4u_ledger_part", "=", "customers" if side == "customer" else "suppliers"), ("partner_id", "!=", False)]
        partners = self.env["res.partner"].union(
            *[partner for partner, in Line._read_group(expression.AND([domain, own]), ["partner_id"])]
        )
        if not partners:
            raise UserError(_("There is no customer or supplier in these lines."))
        date_from = params.get("date_from") or False
        return {
            **self.env["ir.actions.act_window"]._for_xml_id("x4u_account.action_x4u_statement"),
            "context": {
                "default_side": side,
                "default_partner_ids": partners.commercial_partner_id.ids,
                "default_kind": "activity" if date_from else "open",
                "default_date_from": date_from,
                "default_date_to": params.get("date_to") or fields.Date.to_string(fields.Date.context_today(self)),
            },
        }

    def action_export_pdf(self):
        self._x4u_statements()
        return self.env.ref("x4u_account.action_report_x4u_statement").report_action(self, config=False)

    def action_export_xlsx(self):
        self._x4u_statements()
        return self.env.ref("x4u_account.action_report_x4u_statement_xlsx").report_action(self, config=False)

    def _x4u_file_name(self):
        self.ensure_one()
        partners = self.partner_ids.commercial_partner_id
        who = partners.name if len(partners) == 1 else dict(self._fields["side"]._description_selection(self.env))[self.side]
        return "Statement - %s - %s" % ((who or "").replace("/", "-"), self.date_to.strftime("%d-%m-%Y"))

    # ---- the figures

    def _x4u_statements(self):
        """A statement per customer and currency, in the order of their names."""
        self.ensure_one()
        if self.kind == "activity":
            if not self.date_from:
                raise UserError(_("Choose the first date of the movements."))
            if self.date_from > self.date_to:
                raise UserError(_("The first date is after the last one."))
        chosen = self.partner_ids.commercial_partner_id
        lines = defaultdict(lambda: self.env["account.move.line"])
        for line in self.env["account.move.line"].search(self._x4u_domain(chosen), order="date, id"):
            lines[line.partner_id.commercial_partner_id] |= line
        cheques = defaultdict(list)
        for payment in self._x4u_pending_cheques(chosen):
            cheques[payment.partner_id.commercial_partner_id].append(payment)
        statements = []
        for partner in (chosen | self.env["res.partner"].union(*lines, *cheques)).sorted(lambda p: (p.name or "").lower()):
            statements += self._x4u_partner_statements(partner, lines[partner], cheques[partner])
        if not statements:
            raise UserError(_("Nothing is open on %s for these names.", self.date_to.strftime("%d/%m/%Y")))
        return statements

    def _x4u_domain(self, partners):
        """The customer's account, and an advance an entry put on Advances from Customers / to Suppliers (the
        advance's own tax invoice is already on the customer's account, so its line there is left out)."""
        account_type = "asset_receivable" if self.side == "customer" else "liability_payable"
        advance = "customer" if self.side == "customer" else "vendor"
        return [
            ("company_id", "=", self.company_id.id),
            ("parent_state", "=", "posted"),
            ("date", "<=", self.date_to),
            ("partner_id", "child_of", partners.ids) if partners else ("partner_id", "!=", False),
            "|", ("account_id.account_type", "=", account_type),
            "&", ("account_id.x4u_partner_advance", "=", advance), ("move_id.move_type", "=", "entry"),
        ]

    def _x4u_matched(self, lines):
        """What was matched on each line until `date_to`: {line id: (in AED, in the line's currency)}."""
        if not lines:
            return {}
        self.env["account.partial.reconcile"].flush_model()
        self.env.cr.execute(
            """
            SELECT line_id, SUM(amount), SUM(amount_currency) FROM (
                SELECT debit_move_id AS line_id, amount, debit_amount_currency AS amount_currency
                  FROM account_partial_reconcile WHERE debit_move_id IN %(ids)s AND max_date <= %(date)s
                 UNION ALL
                SELECT credit_move_id, -amount, -credit_amount_currency
                  FROM account_partial_reconcile WHERE credit_move_id IN %(ids)s AND max_date <= %(date)s
            ) matched GROUP BY line_id
            """,
            {"ids": tuple(lines.ids), "date": self.date_to},
        )
        return {line_id: (amount, amount_currency) for line_id, amount, amount_currency in self.env.cr.fetchall()}

    def _x4u_pending_cheques(self, partners):
        """The cheques given and not paid by the bank yet, at the end of `date_to`."""
        payments = self.env["account.payment"].search([
            ("company_id", "=", self.company_id.id),
            ("x4u_pdc_state", "in", ("issued", "received", "deposited", "cleared", "bounced")),
            ("x4u_is_received_cheque", "=", self.side == "customer"),
            ("date", "<=", self.date_to),
            ("partner_id", "child_of", partners.ids) if partners else ("partner_id", "!=", False),
        ], order="x4u_cheque_date, id")

        def pending(payment):
            if payment.x4u_pdc_state == "cleared":
                lines = payment.x4u_deposit_line_ids or payment._seek_for_lines()[0]
                matches = (lines.matched_debit_ids | lines.matched_credit_ids).mapped("max_date")
                return bool(matches) and max(matches) > self.date_to
            if payment.x4u_pdc_state == "bounced":
                bounce = payment.x4u_pdc_bounce_move_id
                return bool(bounce) and bounce.date > self.date_to
            return True

        return payments.filtered(pending)

    def _x4u_partner_statements(self, partner, lines, cheques):
        books = self.company_id.currency_id
        currencies = lines.currency_id | self.env["res.currency"].union(*[payment.currency_id for payment in cheques])
        if self.kind == "activity" and len(currencies) > 1:
            # An invoice in USD paid in AED: one running balance, in the currency of the books.
            return self._x4u_statement(partner, books, lines, cheques)
        statements = []
        for currency in currencies.sorted(lambda c: (c != books, c.name)):
            statements += self._x4u_statement(
                partner, currency, lines.filtered(lambda line, c=currency: line.currency_id == c),
                [payment for payment in cheques if payment.currency_id == currency],
            )
        return statements

    def _x4u_statement(self, partner, currency, lines, cheques):
        """[the statement], or [] when there is nothing to show. An amount is what the customer owes us (what we
        owe the supplier): a payment is negative."""
        sign = 1 if self.side == "customer" else -1
        in_books = currency == self.company_id.currency_id
        matched = self._x4u_matched(lines)
        amounts = {line.id: sign * (line.balance if in_books else line.amount_currency) for line in lines}
        bills, credits = [], []
        for line in lines:
            amount = amounts[line.id]
            left = currency.round(amount - sign * matched.get(line.id, (0.0, 0.0))[0 if in_books else 1])
            if currency.is_zero(left):
                continue
            date = line.move_id.invoice_date or line.date
            due = line.date_maturity or date
            number, details = self._x4u_names(line)
            (bills if left > 0 else credits).append({
                "line": line, "number": number, "details": details, "date": date, "due": due,
                "days": max((self.date_to - date).days, 0),
                "overdue": max((self.date_to - due).days, 0),
                "amount": amount, "paid": currency.round(amount - left), "left": left,
            })
        bills.sort(key=lambda row: (row["date"], row["line"].id))
        credits.sort(key=lambda row: (row["date"], row["line"].id))
        pending = []
        for payment in cheques:
            bank = payment.partner_bank_id.bank_id if self.side == "customer" else payment.journal_id
            pending.append({
                "number": payment.x4u_cheque_number, "date": payment.x4u_cheque_date, "receipt": payment.name,
                "bank": bank.name or "",
                "amount": currency.round(abs(payment.amount_company_currency_signed) if in_books else payment.amount),
            })

        ages = [0.0] * len(AGES)
        for row in bills:
            ages[next(i for i, (limit, _label) in enumerate(AGES) if limit is None or row["days"] <= limit)] += row["left"]
        total_bills = currency.round(sum(row["left"] for row in bills))
        total_credits = currency.round(-sum(row["left"] for row in credits))
        overdue = sum(row["left"] for row in bills if row["overdue"])
        statement = {
            "partner": partner,
            "currency": currency,
            "bills": bills,
            "credits": credits,
            "cheques": pending,
            "ages": [(label, currency.round(amount)) for (_limit, label), amount in zip(AGES, ages)],
            "total_bills": total_bills,
            "total_credits": total_credits,
            "total_cheques": currency.round(sum(row["amount"] for row in pending)),
            # The payments without an invoice pay the oldest debt first: they are not asked for again.
            "total_overdue": currency.round(max(overdue - total_credits, 0.0)),
            "balance": currency.round(total_bills - total_credits),
            "movements": [],
        }
        if self.kind == "activity":
            self._x4u_movements(statement, lines, amounts, currency)
            empty = not statement["movements"] and currency.is_zero(statement["opening"])
        else:
            empty = not bills and not credits
        return [] if empty and not pending else [statement]

    def _x4u_movements(self, statement, lines, amounts, currency):
        """The entries of the period, each with the balance after it. An entry that only moves an amount between
        the customer's own accounts (an advance to its invoice) is not a movement."""
        opening = currency.round(sum(amounts[line.id] for line in lines if line.date < self.date_from))
        balance = opening
        entries = defaultdict(lambda: self.env["account.move.line"])
        for line in lines:
            if line.date >= self.date_from:
                entries[line.move_id] |= line
        for move, own in sorted(entries.items(), key=lambda item: (item[0].date, item[0].id)):
            amount = currency.round(sum(amounts[line.id] for line in own))
            if currency.is_zero(amount):
                continue
            balance = currency.round(balance + amount)
            number, details = self._x4u_names(own[0])
            statement["movements"].append({
                "line": own[0], "date": move.date, "number": number, "details": details,
                "charge": amount if amount > 0 else 0.0, "payment": -amount if amount < 0 else 0.0, "balance": balance,
            })
        statement.update(
            opening=opening, closing=balance,
            total_charge=currency.round(sum(row["charge"] for row in statement["movements"])),
            total_payment=currency.round(sum(row["payment"] for row in statement["movements"])),
        )

    def _x4u_names(self, line):
        """The number the other side knows the document by, and the words beside it."""
        move = line.move_id
        if move.is_purchase_document():
            # The supplier's own invoice number, then ours.
            number, words = move.ref or move.name, [move.name, move.invoice_origin]
        elif move.is_sale_document():
            orders = move.sudo().invoice_line_ids.sale_line_ids.order_id
            number, words = move.name, [*orders.mapped("client_order_ref"), move.ref]
        else:
            number, words = move.name, [move.ref, line.name]
        if move.move_type in ("out_refund", "in_refund"):
            words.insert(0, _("Credit Note"))
        details = []
        for word in words:
            word = (word or "").strip()
            # The label of an entry often says its reference again.
            if word and word != number and not any(word.lower() in seen.lower() for seen in details):
                details.append(word)
        return number, " - ".join(details)

    @api.model
    def _x4u_address(self, partner):
        lines = partner._display_address(without_company=True).split("\n")
        return [line.strip() for line in lines if line.strip()]
