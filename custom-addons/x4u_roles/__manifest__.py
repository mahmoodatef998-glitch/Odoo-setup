# Copyright 2026 4U Power Generation FZC
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "4U Roles",
    "summary": "One role per job (Salesperson, Storekeeper, General Manager...): "
    "the admin gives each user one role and gets the right permissions",
    "version": "18.0.1.0.14",
    "category": "Hidden",
    # AGPL-3 because it depends on quality_control_oca (AGPL-3).
    "license": "AGPL-3",
    "author": "4U Power Generation FZC",
    "depends": [
        "base_user_role",
        "sale_management",
        "purchase_request",
        "mrp",
        "quality_control_oca",
        # Purchasing and Quality read the Job Orders they are told about.
        "x4u_job_order",
        # Accounting, Time Off and payroll are part of the General Manager / Accountant roles.
        "hr_holidays",
        "payroll",
        # The Accountant corrects the fingerprints and approves the extra hours.
        "hr_attendance",
        # Accounts on invitation only, no free sign-up from the login page.
        "auth_signup",
    ],
    "data": [
        # Receipts Only (x4u_job_order spec v0.8 N2) before the roles that use it.
        "security/x4u_roles_security.xml",
        "security/ir.model.access.csv",
        "data/res_users_role_data.xml",
        "data/auth_signup_data.xml",
        "data/menu_data.xml",
    ],
    "installable": True,
}
