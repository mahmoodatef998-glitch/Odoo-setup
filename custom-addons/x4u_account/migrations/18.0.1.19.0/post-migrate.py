"""2026-11-30, VAT on customer advances: an advance received before this (on 216001 Advances from
Customers, no VAT) whose order has no tax invoice of the goods yet gets its advance tax invoice now,
dated the day the money came in, through a transfer entry. One that cannot be invoiced (a VAT
registered customer without its TRN, a locked period...) is left for the Accountant, in the log."""
import logging

from odoo import SUPERUSER_ID, api

from odoo.addons.x4u_sale.models.x4u_sale_proforma import POSTED_PAYMENT_STATES

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    payments = env["account.payment"].search(
        [("x4u_sale_order_id", "!=", False), ("state", "in", POSTED_PAYMENT_STATES), ("x4u_advance_invoice_id", "=", False)],
        order="date, id",
    )
    for payment in payments.filtered(lambda p: p._x4u_advance_kind() == "customer"):
        try:
            with cr.savepoint():
                invoice = payment._x4u_make_advance_invoice()
            if invoice:
                _logger.info("Advance tax invoice %s for %s (%s)", invoice.name, payment.name, payment.x4u_sale_order_id.name)
        except Exception as error:  # noqa: BLE001 - one advance must not stop the upgrade
            _logger.warning("No advance tax invoice for %s (%s): %s", payment.name, payment.x4u_sale_order_id.name, error)
