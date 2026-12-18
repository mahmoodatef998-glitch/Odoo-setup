from odoo import _, api, models


class X4uStockValueReport(models.AbstractModel):
    """Spec §29: Stock Value in PDF - the products by category, then the stock accounts against the books."""

    _name = "report.x4u_account.x4u_stock_value_report"
    _description = "Stock Value (PDF)"

    @api.model
    def _get_report_values(self, docids, data=None):
        wizards = self.env["x4u.stock.value"].browse(docids)
        tables = []
        for wizard in wizards:
            table = self.env["x4u.list.download"]._x4u_table({
                "model": "x4u.stock.value.line",
                "title": _("Stock Value on %s", wizard.date.strftime("%d/%m/%Y")),
                "domain": [("wizard_id", "=", wizard.id)],
                "groupby": ["categ_id"],
                "columns": [
                    {"name": "product_id"},
                    {"name": "quantity", "sum": True},
                    {"name": "unit_cost"},
                    {"name": "value", "sum": True},
                    {"name": "serial_count", "sum": True},
                ],
            })
            tables.append({**table, "wizard": wizard, "company": wizard.company_id})
        return {"tables": tables, "docs": wizards}
