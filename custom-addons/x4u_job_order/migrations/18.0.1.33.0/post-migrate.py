from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """A canopy is a Genset Body by name: a search for "silent canopy" found every generator."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["product.template"]._x4u_rename_canopies()
