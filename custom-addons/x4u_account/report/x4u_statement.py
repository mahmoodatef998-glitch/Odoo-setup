import re

from odoo import _, api, models


def _tables(wizard, statement):
    """The tables of a statement, the same in the PDF and in the Excel: title, columns (label, kind), rows, total."""
    tables = []
    if wizard.kind == "activity":
        period = {"start": wizard.date_from.strftime("%d/%m/%Y"), "end": wizard.date_to.strftime("%d/%m/%Y")}
        tables.append({
            "title": _("Movements from %(start)s to %(end)s", **period),
            "columns": [(_("Date"), "date"), (_("Number"), "code"), (_("Reference / Details"), "text"),
                        (_("Invoiced"), "money"), (_("Paid / Credited"), "money"), (_("Balance"), "money")],
            "rows": [
                [None, "", _("Opening Balance"), None, None, statement["opening"]],
                *[[row["date"], row["number"], row["details"], row["charge"] or None, row["payment"] or None, row["balance"]]
                  for row in statement["movements"]],
            ],
            "total": [_("Closing Balance"), None, None, statement["total_charge"], statement["total_payment"],
                      statement["closing"]],
        })
    else:
        bills, credits = statement["bills"], statement["credits"]
        reference = _("LPO / Reference") if wizard.side == "customer" else _("Our Number / Reference")
        tables.append({
            "title": _("Open Invoices and Charges"),
            "columns": [(_("Invoice No."), "code"), (reference, "text"), (_("Invoice Date"), "date"), (_("Due Date"), "date"),
                        (_("Days"), "days"), (_("Overdue Days"), "days"), (_("Amount"), "money"),
                        (_("Paid / Credited"), "money"), (_("Balance"), "money")],
            "rows": [
                [row["number"], row["details"], row["date"], row["due"], row["days"], row["overdue"] or None,
                 row["amount"], row["paid"], row["left"]]
                for row in bills
            ],
            "total": [_("Total"), None, None, None, None, None, sum(row["amount"] for row in bills),
                      sum(row["paid"] for row in bills), statement["total_bills"]],
        })
        if credits:
            tables.append({
                "title": _("Payments Not Allocated to an Invoice"),
                "columns": [(_("Number"), "code"), (_("Reference / Details"), "text"), (_("Date"), "date"),
                            (_("Amount"), "money"), (_("Allocated"), "money"), (_("Balance"), "money")],
                "rows": [
                    [row["number"], row["details"], row["date"], -row["amount"], -row["paid"], -row["left"]]
                    for row in credits
                ],
                "total": [_("Total"), None, None, -sum(row["amount"] for row in credits),
                          -sum(row["paid"] for row in credits), statement["total_credits"]],
            })
    if statement["cheques"]:
        tables.append({
            "title": _("Pending Post-Dated Cheques (already deducted from the balance)"),
            "columns": [(_("Cheque No."), "code"), (_("Bank"), "text"), (_("Cheque Date"), "date"),
                        (_("Receipt No."), "code"), (_("Amount"), "money")],
            "rows": [[row["number"], row["bank"], row["date"], row["receipt"], row["amount"]] for row in statement["cheques"]],
            "total": [_("Total"), None, None, None, statement["total_cheques"]],
        })
    ages = statement["ages"]
    tables.append({
        "title": _("Ageing from the Invoice Date"),
        "columns": [*[(label, "money") for label, _amount in ages], (_("Payments Not Allocated"), "money"),
                    (_("Balance"), "money")],
        "rows": [[*[amount for _label, amount in ages], -statement["total_credits"], statement["balance"]]],
        "total": None,
    })
    return tables


def _boxes(statement):
    """The three figures at the top."""
    return [
        (_("Total Overdue"), statement["total_overdue"]),
        (_("Pending Cheques"), statement["total_cheques"]),
        (_("Total Outstanding"), statement["balance"]),
    ]


class X4uStatementReport(models.AbstractModel):
    _name = "report.x4u_account.x4u_statement_report"
    _description = "Statement of Account (PDF)"

    @api.model
    def _get_report_values(self, docids, data=None):
        def show(value, kind):
            if value is None or value is False or value == "":
                return ""
            if kind == "date":
                return value.strftime("%d/%m/%Y")
            if kind == "money":
                return "{:,.2f}".format(value + 0.0)
            return str(value)

        wizards = self.env["x4u.statement"].browse(docids)
        return {
            "doc_ids": docids,
            "doc_model": "x4u.statement",
            "docs": wizards,
            "show": show,
            "pages": [
                {"wizard": wizard, "statement": statement, "tables": _tables(wizard, statement), "boxes": _boxes(statement)}
                for wizard in wizards for statement in wizard._x4u_statements()
            ],
        }


class X4uStatementXlsx(models.AbstractModel):
    """The same statement in Excel, a sheet per customer."""

    _name = "report.x4u_account.x4u_statement_xlsx"
    _inherit = "report.report_xlsx.abstract"
    _description = "Statement of Account (Excel)"

    def generate_xlsx_report(self, workbook, data, wizards):
        line = {"border": 1, "border_color": "#DDDDDD", "valign": "top"}
        title = workbook.add_format({"bold": True, "font_size": 14})
        bold = workbook.add_format({"bold": True})
        head = workbook.add_format({"bold": True, "bg_color": "#FFDE59", "border": 1, "text_wrap": True, "valign": "vcenter"})
        total = workbook.add_format({"bold": True, "num_format": "#,##0.00", "top": 2})
        formats = {
            "date": workbook.add_format({**line, "num_format": "dd/mm/yyyy", "align": "left"}),
            "money": workbook.add_format({**line, "num_format": "#,##0.00"}),
            "days": workbook.add_format({**line, "num_format": "0"}),
            "text": workbook.add_format({**line, "text_wrap": True}),
            "code": workbook.add_format(line),
        }

        def write(sheet, row, col, value, kind, cell_format):
            if value is None or value is False:
                sheet.write_blank(row, col, None, cell_format)
            elif kind == "date":
                sheet.write_datetime(row, col, value, cell_format)
            elif isinstance(value, (int, float)):
                sheet.write_number(row, col, value, cell_format)
            else:
                sheet.write_string(row, col, str(value), cell_format)

        names = set()
        for wizard in wizards:
            wide = 2 if wizard.kind == "activity" else 1  # the column of the details
            for statement in wizard._x4u_statements():
                partner = statement["partner"]
                name = base = re.sub(r"[\[\]:*?/\\']", " ", partner.name or "").strip()[:27] or _("Statement")
                number = 1
                while name.lower() in names:
                    number += 1
                    name = "%s %s" % (base, number)
                names.add(name.lower())
                sheet = workbook.add_worksheet(name)
                sheet.set_landscape()
                sheet.set_paper(9)
                sheet.fit_to_pages(1, 0)
                sheet.set_column(0, 8, 18)
                sheet.set_column(wide, wide, 46)
                sheet.write_string(0, 0, _("Statement of Account"), title)
                sheet.write_string(1, 0, wizard.company_id.name)
                for row, (label, value) in enumerate((
                    (_("Name"), partner.name), (_("Address"), ", ".join(wizard._x4u_address(partner))),
                    (_("Phone"), partner.phone or partner.mobile), (_("TRN"), partner.vat),
                    (_("Date"), wizard.date_to.strftime("%d/%m/%Y")), (_("Currency"), statement["currency"].name),
                ), start=3):
                    sheet.write_string(row, 0, label, bold)
                    sheet.write_string(row, 1, value or "")
                for row, (label, value) in enumerate(_boxes(statement), start=3):
                    sheet.write_string(row, 3, label, bold)
                    sheet.write_number(row, 5, value, total)
                row = 10
                for table in _tables(wizard, statement):
                    sheet.write_string(row, 0, table["title"], bold)
                    row += 1
                    for col, (label, _kind) in enumerate(table["columns"]):
                        sheet.write_string(row, col, label, head)
                    row += 1
                    for values in table["rows"]:
                        for col, (value, (_label, kind)) in enumerate(zip(values, table["columns"])):
                            write(sheet, row, col, value, kind, formats[kind])
                        row += 1
                    for col, value in enumerate(table["total"] or []):
                        write(sheet, row, col, value, "total", total)
                    row += 2
