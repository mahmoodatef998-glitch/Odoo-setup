from odoo import api, models


class MisReportInstance(models.Model):
    _inherit = "mis.report.instance"

    @api.model_create_multi
    def create(self, vals_list):
        """x4u_account makes the Monthly P&L of each new year as "4U Monthly P&L 2027"."""
        for vals in vals_list:
            if (vals.get("name") or "").startswith("4U "):
                vals["name"] = "ATA" + vals["name"].removeprefix("4U")
        return super().create(vals_list)
