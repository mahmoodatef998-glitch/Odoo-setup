from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Spec v0.21: the alternators and CKDs whose name or code already has a tab or extra spaces."""
    env = api.Environment(cr, SUPERUSER_ID, {"active_test": False, "lang": "en_US"})
    categories = ("x4u_setup_base.categ_alternators", "x4u_setup_base.categ_ckd")
    ids = [category.id for category in (env.ref(xmlid, raise_if_not_found=False) for xmlid in categories) if category]
    env["product.template"].search([("categ_id", "child_of", ids)])._x4u_clean_alternators(categories)
