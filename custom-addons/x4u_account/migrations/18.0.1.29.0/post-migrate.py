from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Spec §33: the advance tax invoices already reset and confirmed again take their payment back."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    payments = env["account.payment"].search([("x4u_advance_invoice_id.state", "=", "posted")])
    payments.x4u_advance_invoice_id._x4u_relink_advance_payments()
