import io
import json
from datetime import datetime

from markupsafe import Markup
from reportlab.pdfbase.pdfmetrics import stringWidth

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_date, format_datetime, html2plaintext
from odoo.tools.pdf import (
    ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, PdfFileReader, PdfFileWriter,
)

# A longer list prints for minutes and more than a thousand pages: Excel has no such limit.
PDF_MAX_LINES = 20000
# wkhtmltopdf crashes on some hundreds of pages: a long list is printed in parts, put together in one file.
PDF_PART_ROWS = 1000
NUMBERS = ("integer", "float", "monetary")

ACCOUNTING = ("account.group_account_readonly", "account.group_account_invoice")
STOCK = ("stock.group_stock_user",)


def _number(value, digits):
    """12,345.60 - also in a list of thousands of amounts. + 0.0: never -0.00."""
    return "{:,.{}f}".format(round(value, digits) + 0.0, digits)


class X4uListDownload(models.AbstractModel):
    """Spec §29: a report that opens as a list (the General Ledger, the partner ledgers, the due lists...)
    downloaded in PDF or Excel as it is on the screen: its filters, its groups and its columns.

    Odoo's own Export is one right for every list of the system ("Access to export feature"); this one is
    for the lists below only, read with the rights of the user."""

    _name = "x4u.list.download"
    _description = "Download a List in PDF or Excel"

    @api.model
    def _x4u_models(self):
        """The models of the lists with the Download button, with the groups that get it."""
        return {
            "account.move.line": ACCOUNTING,  # the ledgers, the due lists, Journal Items
            "account.move": ACCOUNTING,
            "account.payment": ACCOUNTING,
            "account.bank.statement": ACCOUNTING,
            "account.check.deposit": ACCOUNTING,
            "account.tax": ACCOUNTING,  # Tax Details Report
            "account.analytic.line": ACCOUNTING,  # Analytic Report, Job Profitability
            "account.asset": ACCOUNTING,
            "account.asset.report": ACCOUNTING,
            "account.invoice.report": ACCOUNTING,
            "mis.budget.by.account": ACCOUNTING,
            "mail.message": ACCOUNTING,  # Audit Trail
            "x4u.job.order": ACCOUNTING,  # Order Profitability
            "res.partner": ACCOUNTING,  # Customer and Vendor Balances
            "x4u.stock.value.line": ACCOUNTING + STOCK,
            "stock.quant": STOCK,
            "stock.move": STOCK,
            "stock.move.line": STOCK,
        }

    @api.model
    def _x4u_allowed_models(self):
        """Those this user downloads."""
        user = self.env.user
        return [
            model for model, groups in self._x4u_models().items()
            if model in self.env and any(user.has_group(group) for group in groups)
        ]

    @api.model
    def _x4u_table(self, params):
        """The rows of the list, ready to be written. A row is a group (level, label, sums) or a line.

        `params` comes from the browser: the model is checked here, the fields and the records by the ORM."""
        model = params.get("model")
        if model not in self._x4u_allowed_models():
            raise AccessError(_("This list cannot be downloaded."))
        context = {
            key: value for key, value in (params.get("context") or {}).items()
            if key not in ("group_by", "uid", "su") and not key.startswith(("default_", "search_default_"))
        }
        Model = self.env[model].with_context(**context)
        # Only the fields this user reads.
        infos = Model.fields_get(attributes=["type", "string", "selection"])
        columns = []
        for column in params.get("columns") or []:
            info = infos.get(column.get("name"))
            if info and info["type"] not in ("binary", "properties", "properties_definition"):
                kind = "percentage" if column.get("widget") == "percentage" else info["type"]
                columns.append({
                    "name": column["name"],
                    "label": column.get("label") or info["string"],
                    "type": kind,
                    "number": kind in (*NUMBERS, "percentage"),
                    "sum": bool(column.get("sum")) and info["type"] in NUMBERS,
                    "selection": dict(info.get("selection") or []),
                })
        if not columns:
            raise UserError(_("Show at least one column to download the list."))
        groupby = [name for name in params.get("groupby") or [] if name.split(":")[0].split(".")[0] in infos]
        order = ", ".join(
            "%s %s" % (item["name"], "ASC" if item.get("asc") else "DESC")
            for item in params.get("order") or []
            if item.get("name") in infos and Model._fields[item["name"]].store
        )
        domain = [("id", "in", params["ids"])] if params.get("ids") else params.get("domain") or []
        tree = self._x4u_tree(Model, domain, groupby, order or None)
        records = Model.browse(dict.fromkeys(self._x4u_tree_ids(tree)))
        totals = bool(params.get("totals") and groupby)
        if params.get("file_type") == "pdf" and not totals and len(records) > PDF_MAX_LINES:
            raise UserError(_(
                "The list has %(count)s lines, too many for a PDF (%(limit)s at most). Choose a shorter period, or "
                "download it in Excel, or only its totals.", count=len(records), limit=PDF_MAX_LINES,
            ))
        values = {record.id: [self._x4u_value(record, column) for column in columns] for record in records}
        rows = []
        self._x4u_rows(tree, values, columns, rows, 0, not totals)
        return {
            "title": params.get("title") or Model._description,
            "filters": [text for text in params.get("filters") or [] if isinstance(text, str)],
            "columns": columns,
            # The name of a group takes the columns before the first total.
            "lead": next((index for index, column in enumerate(columns) if column["sum"]), len(columns)) or 1,
            "rows": rows,
            "total": self._x4u_sums(list(values.values()), columns),
            "count": len(records),
            "company": self.env.company,
            "printed_on": format_datetime(self.env, fields.Datetime.now(), dt_format="dd/MM/yyyy HH:mm"),
        }

    @api.model
    def _x4u_tree(self, Model, domain, groupby, order):
        """The ids of a list without groups, or [(label, tree)] of its groups."""
        if not groupby:
            return Model.search(domain, order=order).ids
        name = groupby[0]
        field = Model._fields[name.split(":")[0].split(".")[0]]
        tree = []
        for group in Model.read_group(domain, [], [name], lazy=True):
            value = group[name]
            if isinstance(value, (tuple, list)):
                value = value[1]
            elif field.type == "selection":
                value = dict(field._description_selection(self.env)).get(value, value)
            elif field.type == "boolean":
                value = _("Yes") if value else _("No")
            label = str(value) if value else _("None")
            tree.append((label, self._x4u_tree(Model, group["__domain"], groupby[1:], order)))
        return tree

    @api.model
    def _x4u_tree_ids(self, tree):
        for item in tree:
            if isinstance(item, tuple):
                yield from self._x4u_tree_ids(item[1])
            else:
                yield item

    @api.model
    def _x4u_rows(self, tree, values, columns, rows, level, details):
        for item in tree:
            if not isinstance(item, tuple):
                if details:
                    rows.append({"line": True, "level": level, "cells": values[item]})
                continue
            label, children = item
            ids = list(dict.fromkeys(self._x4u_tree_ids(children)))
            rows.append({
                "line": False, "level": level, "label": label, "count": len(ids),
                "cells": self._x4u_sums([values[record_id] for record_id in ids], columns),
            })
            self._x4u_rows(children, values, columns, rows, level + 1, details)

    @api.model
    def _x4u_sums(self, lines, columns):
        """The totals of the columns the list sums; amounts of several currencies are not added up."""
        sums = []
        for index, column in enumerate(columns):
            total = {"value": None, "text": ""}
            if column["sum"]:
                cells = [line[index] for line in lines]
                if len({cell["currency"] for cell in cells}) <= 1:
                    digits = cells[0]["digits"] if cells else 2
                    value = round(sum(cell["value"] for cell in cells), digits) + 0.0
                    total = {"value": value, "digits": digits, "text": _number(value, digits)}
            sums.append(total)
        return sums

    @api.model
    def _x4u_value(self, record, column):
        """One cell: its value for Excel and its text for the PDF."""
        name, kind = column["name"], column["type"]
        field = record._fields[name]
        value = record[name]
        if column["number"]:
            value, digits, currency = value or 0, 0, False
            if kind == "percentage":
                digits = 2
            elif field.type == "monetary":
                currency_field = field.get_currency_field(record)
                currency = record[currency_field] if currency_field else record.env["res.currency"]
                digits = currency.decimal_places if currency else 2
            elif field.type == "float":
                digits = (field.get_digits(record.env) or (16, 2))[1]
            if kind == "percentage":
                text = _number(value * 100, digits) + "%"
            else:
                text = _number(value, digits)
            return {"value": value, "digits": digits, "currency": currency and currency.id, "text": text}
        raw = None
        if kind == "boolean":
            text = _("Yes") if value else ""
        elif kind == "selection":
            text = column["selection"].get(value, value) or ""
        elif kind == "date":
            raw = value or None
            text = format_date(record.env, value, date_format="dd/MM/yyyy") if value else ""
        elif kind == "datetime":
            raw = fields.Datetime.context_timestamp(record, value).replace(tzinfo=None) if value else None
            text = raw.strftime("%d/%m/%Y %H:%M") if raw else ""
        elif isinstance(value, models.BaseModel):
            # As Odoo shows it: the name, also of a record the user does not open.
            text = ", ".join(label or "" for label in value.sudo().mapped("display_name"))
        elif name == "analytic_distribution":
            text = self._x4u_analytic(record, value)
        elif kind == "json":
            text = json.dumps(value, ensure_ascii=False) if value else ""
        elif kind == "html":
            text = html2plaintext(value).strip() if value else ""
        else:
            text = str(value) if value else ""
        return {"value": raw, "text": text}

    @api.model
    def _x4u_analytic(self, record, distribution):
        Account = record.env["account.analytic.account"].sudo()
        parts = []
        for key, percentage in (distribution or {}).items():
            accounts = Account.browse([int(part) for part in key.split(",") if part.isdigit()]).exists()
            text = " / ".join(accounts.mapped("name"))
            parts.append(text if percentage == 100 else "%s %g%%" % (text, percentage))
        return ", ".join(parts)

    @api.model
    def _x4u_pdf(self, table):
        """One PDF: the parts of the list, then the page numbers of the whole file."""
        # The same widths in every part.
        sizes = []
        for index, column in enumerate(table["columns"]):
            lengths = sorted(len(row["cells"][index]["text"]) for row in [*table["rows"], {"cells": table["total"]}])
            # Amounts are never cut; a long text wraps.
            longest = lengths[-1] if column["number"] else min(lengths[int(len(lengths) * 0.9)], 45)
            sizes.append(max(longest, len(column["label"]), 6) + 2)
        widths = ["%.1f%%" % (size * 100 / sum(sizes)) for size in sizes]
        rows, parts = table["rows"], []
        while len(rows) > PDF_PART_ROWS:
            cut = PDF_PART_ROWS
            # A group is not left at the end without its first line.
            while cut > 1 and not rows[cut - 1]["line"]:
                cut -= 1
            parts.append(rows[:cut])
            rows = rows[cut:]
        parts.append(rows)
        QWeb = self.env["ir.qweb"]
        # wkhtmltopdf leaves out a header without it.
        doctype = Markup("<!DOCTYPE html>\n")
        writer = PdfFileWriter()
        for number, part in enumerate(parts, start=1):
            values = {"table": {**table, "rows": part, "widths": widths, "last": number == len(parts)}}
            content = self.env["ir.actions.report"]._run_wkhtmltopdf(
                [doctype + QWeb._render("x4u_account.x4u_list_document", values)],
                report_ref="x4u_account.action_report_x4u_list",
                header=doctype + QWeb._render("x4u_account.x4u_list_document_head", values),
            )
            for page in PdfFileReader(io.BytesIO(content), strict=False).pages:
                writer.add_page(page)
        self._x4u_footer(writer, "%s lines" % table["count"])
        output = io.BytesIO()
        writer.write(output)
        return output.getvalue()

    @api.model
    def _x4u_footer(self, writer, left_text):
        """The lines of the list and Page 1 of 96, at the bottom of every page. Written next to the content of the page, which is
        not read: merging a stamp page reads it all, minutes for a year of entries."""
        font = writer._add_object(DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }))

        def stream(content):
            item = DecodedStreamObject()
            item.set_data(content.encode("ascii"))
            return writer._add_object(item)

        before = stream("q\n")
        count = len(writer.pages)
        for number, page in enumerate(writer.pages, start=1):
            text = "Page %s of %s" % (number, count)
            left = float(page.mediabox.width) - 29 - stringWidth(text, "Helvetica", 7)
            after = stream(
                "\nQ q BT /X4uPage 7 Tf 1 0 0 1 29 24 Tm (%s) Tj 1 0 0 1 %.2f 24 Tm (%s) Tj ET Q\n" % (left_text, left, text)
            )
            contents = page.raw_get("/Contents")
            parts = contents.get_object()
            parts = list(parts) if isinstance(parts, ArrayObject) else [contents]
            page[NameObject("/Contents")] = ArrayObject([before, *parts, after])
            resources = page["/Resources"].get_object()
            if "/Font" not in resources:
                resources[NameObject("/Font")] = DictionaryObject()
            resources["/Font"].get_object()[NameObject("/X4uPage")] = font

    @api.model
    def _x4u_xlsx(self, workbook, table):
        """One sheet: title, filters, header, groups that fold, total. Amounts and dates stay numbers."""
        columns = table["columns"]
        formats = {}

        def style(**values):
            key = tuple(sorted(values.items()))
            if key not in formats:
                formats[key] = workbook.add_format({"valign": "top", **values})
            return formats[key]

        name = "".join(" " if char in "[]:*?/\\'" else char for char in table["title"])[:31].strip()
        sheet = workbook.add_worksheet(name or "List")
        sheet.write_string(0, 0, table["title"], style(bold=True, font_size=14))
        sheet.write_string(1, 0, "%s - %s" % (table["company"].name, table["printed_on"]))
        sheet.write_string(2, 0, " | ".join(table["filters"]))
        head = 4
        for col, column in enumerate(columns):
            sheet.write_string(head, col, column["label"], style(
                bold=True, bg_color="#FFDE59", border=1, text_wrap=True, align="right" if column["number"] else "left",
            ))
        widths = [len(column["label"]) for column in columns]

        def write(row, cells, **look):
            for col, (column, cell) in enumerate(zip(columns, cells, strict=True)):
                value = cell["value"]
                if value is None:
                    # write_string: a text that starts with "=" is not a formula.
                    sheet.write_string(row, col, cell["text"], style(**look))
                elif column["number"]:
                    digits = cell["digits"]
                    number = "0.00%" if column["type"] == "percentage" else "#,##0" + ("." + "0" * digits if digits else "")
                    sheet.write_number(row, col, value, style(num_format=number, **look))
                else:
                    number = "dd/mm/yyyy hh:mm" if isinstance(value, datetime) else "dd/mm/yyyy"
                    sheet.write_datetime(row, col, value, style(num_format=number, align="left", **look))
                widths[col] = max(widths[col], min(len(cell["text"]), 50))

        row = head + 1
        for item in table["rows"]:
            if item["line"]:
                write(row, item["cells"])
            else:
                look = {"bold": True, "bg_color": "#F7F7F7" if item["level"] else "#EDEDED"}
                write(row, item["cells"], **look)
                # The name of the group, over the empty cells before the first total.
                label = "%s%s (%s)" % ("    " * item["level"], item["label"], item["count"])
                sheet.write_string(row, 0, label, style(**look))
            if item["level"]:
                sheet.set_row(row, None, None, {"level": min(item["level"], 7)})
            row += 1
        if any(column["sum"] for column in columns):
            write(row, table["total"], bold=True, top=1)
            if not columns[0]["sum"]:
                sheet.write_string(row, 0, _("Total"), style(bold=True, top=1))
            row += 1
        for col, width in enumerate(widths):
            sheet.set_column(col, col, max(width + 2, 10))
        # The + of a group is on its own row, above its lines.
        sheet.outline_settings(True, False, False, False)
        sheet.freeze_panes(head + 1, 0)
        sheet.set_landscape()
        sheet.set_paper(9)
        sheet.fit_to_pages(1, 0)
        sheet.repeat_rows(head)
        sheet.set_footer("&L%s&RPage &P of &N" % table["title"].replace("&", "&&"))
