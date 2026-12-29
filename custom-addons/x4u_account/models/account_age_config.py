from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date

PARTNER_ACCOUNTS = ("asset_receivable", "liability_payable")


class AccountAgeReportConfiguration(models.Model):
    """The accounting team, 2026-11-27: the Aged Partner Balance in 0-30 / 31-60 / 61-90 / +90 days,
    the age counted from the invoice date (not the due date)."""

    _inherit = "account.age.report.configuration"

    x4u_from_invoice_date = fields.Boolean(
        string="Age from the Invoice Date",
        help="Count each amount's age from its invoice (accounting) date instead of its due date.",
    )
    x4u_default = fields.Boolean(string="Default in the Aged Partner Balance")


class AgedPartnerBalanceReportWizard(models.TransientModel):
    _inherit = "aged.partner.balance.report.wizard"

    # The user, 2026-12-29 (spec §34): the report came out empty with no word why - run on Outstanding
    # Receipts, on a supplier in the customers' account, or with its two dates the wrong way round.
    account_ids = fields.Many2many(domain=[("account_type", "in", PARTNER_ACCOUNTS)])
    receivable_accounts_only = fields.Boolean(string="Customers", default=True)
    payable_accounts_only = fields.Boolean(string="Suppliers", default=True)
    date_from = fields.Date(
        string="Only Entries From",
        help="Leave it empty: every amount still open on the date is shown, however old. With a date, older open "
        "invoices are left out.",
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if "account_ids" in fields_list and not res.get("account_ids"):
            types = [
                account_type
                for account_type, flag in zip(PARTNER_ACCOUNTS, ("receivable_accounts_only", "payable_accounts_only"), strict=True)
                if res.get(flag, True)
            ]
            company = res.get("company_id") or self.env.company.id
            accounts = self.env["account.account"].search([("company_ids", "in", [company]), ("account_type", "in", types)])
            res["account_ids"] = [Command.set(accounts.ids)]
        if "age_partner_config_id" in fields_list and not res.get("age_partner_config_id"):
            config = self.env["account.age.report.configuration"].search(
                [("x4u_default", "=", True), ("company_id", "in", [self.env.company.id, False])], limit=1
            )
            if config:
                res["age_partner_config_id"] = config.id
        return res

    def _prepare_report_aged_partner_balance(self):
        res = super()._prepare_report_aged_partner_balance()
        # The entries are on the company, not on the contact person or address chosen.
        res["partner_ids"] = (self.partner_ids | self.partner_ids.commercial_partner_id).ids
        return res

    def _export(self, report_type):
        self._x4u_check_not_empty()
        return super()._export(report_type)

    def _x4u_check_not_empty(self):
        """Spec §34: an empty report says why instead of a blank page."""
        self.ensure_one()
        if self.date_from and self.date_from > self.date_at:
            raise UserError(
                _(
                    "Only Entries From (%(start)s) is after the report's date (%(end)s). Leave it empty to see every open amount.",
                    start=format_date(self.env, self.date_from),
                    end=format_date(self.env, self.date_at),
                )
            )
        data = self._prepare_report_data()
        data["date_at"] = fields.Date.to_string(self.date_at)
        data["date_from"] = fields.Date.to_string(self.date_from) if self.date_from else False
        values = self.env["report.account_financial_report.aged_partner_balance"]._get_report_values(self.ids, data)
        if values["aged_partner_balance"]:
            return
        partners = self.partner_ids.commercial_partner_id
        message = _(
            "Nothing is open on %(date)s for %(partners)s in %(accounts)s.",
            date=format_date(self.env, self.date_at),
            partners=", ".join(partners.mapped("display_name")) or _("any customer or supplier"),
            accounts=", ".join(self.account_ids.mapped("display_name")),
        )
        domain = [
            ("company_id", "=", self.company_id.id),
            ("parent_state", "=", "posted"),
            ("account_id.account_type", "in", PARTNER_ACCOUNTS),
            ("amount_residual", "!=", 0),
            ("date", "<=", self.date_at),
        ]
        if partners:
            domain.append(("partner_id", "in", partners.ids))
        elsewhere = self.env["account.move.line"].search(domain).account_id
        if elsewhere:
            message += "\n\n" + _(
                "There are open amounts in %s: tick Customers and Suppliers and leave Only Entries From empty.",
                ", ".join(elsewhere.mapped("display_name")),
            )
        elif partners:
            message += "\n\n" + _("All its invoices are paid. Leave the partners empty to see everybody with an open amount.")
        raise UserError(message)
