"""The accounting review of the pilot, 2026-12-01 (spec §25): Non-UAE only outside the UAE, a
Designated Zone fiscal position, the export tax in Box 4, no default account on Vendor Bills."""
from odoo import SUPERUSER_ID, api

from odoo.addons.x4u_account.hooks import _vat_setup


def migrate(cr, version):
    main_env = api.Environment(cr, SUPERUSER_ID, {})
    for company in main_env["res.company"].search([("chart_template", "!=", False)]):
        env = main_env(context=dict(main_env.context, allowed_company_ids=company.ids))
        _vat_setup(env, company.with_env(env))
