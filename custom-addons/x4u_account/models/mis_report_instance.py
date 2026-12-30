from odoo import _, api, fields, models
from odoo.exceptions import UserError


class MisReportInstance(models.Model):
    """Spec §36: Profit and Loss for the period the user chooses (From - To above the report). The
    dates come in the context, so nothing is saved on the report and everyone has their own; Print,
    Export and the entries behind a figure follow them, as OCA passes the same context to all."""

    _inherit = "mis.report.instance"

    x4u_choose_period = fields.Boolean(compute="_compute_x4u_choose_period")

    def _compute_x4u_choose_period(self):
        report = self.env.ref("x4u_account.mis_instance_x4u_pl", raise_if_not_found=False)
        for instance in self:
            instance.x4u_choose_period = bool(report) and instance._origin == report

    def _x4u_period(self):
        """The dates chosen (from, to), or None for the usual columns."""
        self.ensure_one()
        context = self.env.context
        date_from = fields.Date.to_date(context.get("x4u_date_from"))
        date_to = fields.Date.to_date(context.get("x4u_date_to"))
        if not (date_from and date_to and self.x4u_choose_period):
            return None
        if date_from > date_to:
            raise UserError(_("The From date is after the To date."))
        return date_from, date_to

    def _add_column(self, aep, kpi_matrix, period, label, description):
        """One column with the chosen dates, in the place of This Month, Last Month..."""
        if self._x4u_period():
            if period != self.period_ids.filtered(lambda p: p.source == "actuals")[:1]:
                return None
            label = _("Chosen Period")
        return super()._add_column(aep, kpi_matrix, period, label, description)

    def _get_drilldown_action_name(self, arg):
        """The entries of a figure: "Revenue - 01/04/2026 - 30/04/2026", not "Revenue - This Month"."""
        name = super()._get_drilldown_action_name(arg)
        dates = self._x4u_period()
        if dates:
            period = self.env["mis.report.instance.period"].browse(arg.get("period_id"))
            name = "%s%s - %s" % (name.removesuffix(period.display_name), *(day.strftime("%d/%m/%Y") for day in dates))
        return name

    def _get_annotation_context(self):
        """A note written on the chosen period is not a note on This Month."""
        result = super()._get_annotation_context()
        dates = self._x4u_period()
        if dates:
            result["x4u_period"] = [fields.Date.to_string(day) for day in dates]
        return result


class MisReportInstancePeriod(models.Model):
    _inherit = "mis.report.instance.period"

    @api.depends_context("x4u_date_from", "x4u_date_to")
    def _compute_dates(self):
        result = super()._compute_dates()
        for period in self:
            dates = period.report_instance_id and period.report_instance_id._x4u_period()
            if dates and period.source == "actuals":
                period.date_from, period.date_to = dates
                period.valid = True
        return result
