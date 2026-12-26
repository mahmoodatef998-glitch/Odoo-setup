# Copyright 2026 4U Power Generation FZC
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "ATA",
    "summary": "ATA's own setup: panels made from their parts and kept in stock as finished products "
    "with a serial, the signatures of the sections before a panel is closed, numbering, roles, ATA's letterhead",
    "version": "18.0.1.1.0",
    "category": "Manufacturing/Manufacturing",
    # AGPL-3 because it depends on quality_control_oca (AGPL-3).
    "license": "AGPL-3",
    "author": "4U Power Generation FZC",
    # Not the generator modules (x4u_generator, x4u_job_order, x4u_setup_4u, x4u_roles): those are 4U's.
    "depends": [
        "x4u_setup_base",
        "x4u_sale",
        "x4u_purchase",
        "x4u_account",
        "x4u_reports",
        "account_financial_report",
        "sale_mrp",
        "purchase_mrp",
        "purchase_request",
        "mrp_account",
        "quality_control_oca",
        "base_user_role",
        "hr_holidays",
        "payroll",
        "auth_signup",
    ],
    "data": [
        "security/x4u_ata_security.xml",
        "security/ir.model.access.csv",
        "data/product_category_data.xml",
        "data/pricelist_data.xml",
        "data/product_data.xml",
        "data/sale_order_template_data.xml",
        "data/res_users_role_data.xml",
        "data/menu_data.xml",
        "views/mrp_production_views.xml",
        "views/res_company_views.xml",
        "report/letterhead_templates.xml",
    ],
    "assets": {
        "web.report_assets_common": ["x4u_ata/static/src/scss/letterhead.scss"],
    },
    "post_init_hook": "post_init_hook",
    "installable": True,
}
