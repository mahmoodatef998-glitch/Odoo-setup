# Copyright 2026 4U Power Generation FZC
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "4U Accounting",
    "summary": "Accounting the 4U way: menus, PDC cheques to vendors, equity accounts, Petty Cash, "
    "Receivables & Payables (due lists, aging, statements) and safe automatic reconciliation",
    "version": "18.0.1.32.0",
    "category": "Accounting/Accounting",
    # AGPL-3 because it depends on account_asset_management (AGPL-3).
    "license": "AGPL-3",
    "author": "4U Power Generation FZC",
    "depends": [
        "account",
        # Its Assets menu moves under Accounting › Accounting.
        "account_asset_management",
        # Bank and Cash › Petty Cash.
        "account_usability",
        # Bank statement lines reconcile by themselves on a perfect match (spec §4 R1).
        "account_reconcile_oca",
        # Nightly matching of payments with invoices by reference (spec §4 R2).
        "account_mass_reconcile",
        # Receivables & Payables (spec §5).
        "account_due_list",
        "account_due_list_days_overdue",
        "account_financial_report",
        # Stock Value in Excel (spec §23).
        "report_xlsx",
        "partner_statement",
        # Perpetual inventory: WIP and the applied overhead of a finished product (spec §9).
        "mrp_account",
        # The cost of sales of a line invoiced before it is delivered (spec §9 S6).
        "sale_stock",
        # The categories it values.
        "x4u_setup_base",
        # Advances of sales orders and POs on their own accounts (the accounting team, 2026-11-27).
        "x4u_purchase",
        # Freight, insurance, clearing and customs in the inventory value (spec §10).
        "stock_landed_costs",
        # Phase 5: customers' PDC deposited at the bank (spec §12).
        "account_check_deposit",
        # Monthly closing: the Chief Accountant's Lock Dates, fiscal years (spec §13).
        "account_lock_date_update",
        "account_fiscal_year_auto_create",
        # Management reports (spec §14); the OCA Balance Sheet template and its styles.
        "mis_template_financial_report",
        # Accounting › Reporting (spec §16): budgets by account, the tax details, My Dashboard.
        "mis_builder_budget",
        "account_tax_balance",
        "board",
        # The daily GBP rate from the ECB, through the USD peg (spec §18).
        "currency_rate_update",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/account_payment_method_data.xml",
        "data/landed_cost_data.xml",
        "data/landed_cost_product_data.xml",
        "data/ir_cron_data.xml",
        "data/mis_report_data.xml",
        "data/mis_cash_flow_data.xml",
        "data/mis_report_instance_data.xml",
        "data/x4u_reporting_data.xml",
        "views/account_account_views.xml",
        "views/account_payment_views.xml",
        "wizard/x4u_pdc_bounce_views.xml",
        "views/receivable_payable_views.xml",
        "views/res_partner_views.xml",
        "views/menus.xml",
        "views/reporting_menus.xml",
        # Spec §22: Counterpart, Dr / Cr and drill-down in the General Ledger family.
        "report/general_ledger_templates.xml",
        "views/account_move_line_views.xml",
        "views/aged_partner_balance_views.xml",
        # Spec §23: Stock Value on a date, against the stock accounts.
        "wizard/x4u_stock_value_views.xml",
        # Spec §26 T1: "Tax Invoice" / "Tax Credit Note" on the print of a VAT registered company.
        "report/account_invoice_templates.xml",
        # Spec §29: every list that is a report, in PDF or Excel.
        "report/list_download_templates.xml",
        # Spec §31: the statement of account, and the items sold and bought.
        "wizard/x4u_statement_views.xml",
        "report/x4u_statement_templates.xml",
        "views/invoice_item_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "x4u_account/static/src/js/report_drilldown.esm.js",
            "x4u_account/static/src/list_download/group_select.esm.js",
            "x4u_account/static/src/list_download/list_download.esm.js",
            "x4u_account/static/src/list_download/list_download.xml",
            "x4u_account/static/src/ledger_bar/ledger_bar.esm.js",
            "x4u_account/static/src/ledger_bar/ledger_bar.xml",
            "x4u_account/static/src/period_bar/period_bar.esm.js",
            "x4u_account/static/src/period_bar/period_bar.xml",
        ],
    },
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
    "installable": True,
}
