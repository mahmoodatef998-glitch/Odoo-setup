from odoo import SUPERUSER_ID, api

from odoo.addons.x4u_job_order.hooks import setup_part_sale_rules


def migrate(cr, version):
    """Spec §0.18: a part sold on its own leaves from stock, bought only when it is not there."""
    setup_part_sale_rules(api.Environment(cr, SUPERUSER_ID, {}))
