from math import copysign

from odoo import fields, models


def _x4u_number(value, digits=2):
    """1234.5 -> 1,234.50; more decimals only when the value has them (0.125)."""
    text = f"{value:,.{max(digits, 2)}f}"
    whole, decimals = text.split(".")
    decimals = decimals[:2] + decimals[2:].rstrip("0")
    if float(text.replace(",", "")) == 0:
        whole = whole.lstrip("-")
    return f"{whole}.{decimals}"


def _x4u_quantity(value):
    text = f"{value:,.3f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def _x4u_address(partner):
    """The address on one line, without the name of the partner or of its company."""
    lines = partner._display_address(without_company=True).splitlines()
    return ", ".join(line.strip(" ,") for line in lines if line.strip(" ,"))


class ResPartner(models.Model):
    _inherit = "res.partner"

    def _x4u_print_address(self):
        return _x4u_address(self) if self else ""


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _x4u_print_values(self):
        """The figures of an invoice line as the 4U tax invoice prints them (spec §12)."""
        self.ensure_one()
        name = (self.name or self.product_id.display_name or "").strip()
        title, _sep, body = name.partition("\n")
        code = self.product_id.default_code or ""
        if code and title.startswith(f"[{code}] "):
            title = title[len(code) + 3 :]
        else:
            code = ""
        price_digits = self.env["decimal.precision"].precision_get("Product Price")
        digits = self.currency_id.decimal_places
        return {
            "title": title,
            "code": code,
            "body": [line for line in body.strip().split("\n") if line.strip()],
            "quantity": _x4u_quantity(self.quantity),
            "uom": self.product_uom_id.name or "",
            "price": _x4u_number(self.price_unit, price_digits),
            "discount": _x4u_quantity(self.discount) if self.discount else "",
            # The rate; a tax of 0% by its name, which says why (zero rated, exempt, export...).
            "vat": ", ".join(
                f"{tax.amount:g}%" if tax.amount_type == "percent" and tax.amount else tax.invoice_label or tax.name
                for tax in self.tax_ids
            ),
            "vat_amount": _x4u_number(self.price_total - self.price_subtotal, digits),
            "amount": _x4u_number(self.price_subtotal, digits),
            "amount_company": _x4u_number(
                copysign(self.balance, self.price_subtotal), self.company_id.currency_id.decimal_places
            ),
        }


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _x4u_print_date(self):
        """The day the goods left (planned to leave), in the reader's time zone."""
        self.ensure_one()
        moment = self.date_done if self.state == "done" else self.scheduled_date
        return fields.Datetime.context_timestamp(self, moment).strftime("%d/%m/%Y") if moment else ""

    def _x4u_print_rows(self):
        """The rows of the 4U delivery note (spec §12): one per product, its serials under each other.
        None when the goods leave in packages, packagings or kits: Odoo's own tables show those."""
        self.ensure_one()
        moves = self.move_ids.filtered(
            lambda m: (m.state != "cancel" or self.state == "cancel") and (m.quantity or m.product_uom_qty)
        )
        kits = "bom_line_id" in moves._fields and moves.bom_line_id.bom_id.filtered(lambda b: b.type == "phantom")
        if self.has_packages or moves.product_packaging_id or kits:
            return None
        done = self.state == "done"
        with_serials = self.env.user.has_group("stock.group_lot_on_delivery_slip")
        rows = {}
        for move in moves:
            product = move.product_id.with_context(display_default_code=False)
            description = (move._get_report_description_picking() or "").strip()
            if description in (product.display_name, product.name, move.product_id.display_name):
                description = ""
            row = rows.setdefault(
                (product.id, description, move.product_uom.id),
                {
                    "title": product.display_name,
                    "code": product.default_code or "",
                    "body": [line for line in description.split("\n") if line.strip()],
                    "uom": move.product_uom.name,
                    "ordered": 0.0,
                    "delivered": 0.0,
                    "serials": [],
                },
            )
            row["ordered"] += move.product_uom_qty
            row["delivered"] += move.quantity if done else move.product_uom_qty
            if with_serials:
                row["serials"] += [name for name in move.move_line_ids.lot_id.mapped("name") if name not in row["serials"]]
        result = [row for row in rows.values() if row["delivered"] or row["ordered"]]
        for row in result:
            row["short"] = row["ordered"] != row["delivered"]
            row["ordered"] = _x4u_quantity(row["ordered"])
            row["delivered"] = _x4u_quantity(row["delivered"])
        return result
