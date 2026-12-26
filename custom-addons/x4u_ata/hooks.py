from odoo import Command

DOCUMENT_PREFIX = "ATA"  # invoices ATA-INV-2026-0001
NUMBERING = {"sale.order": "S", "purchase.order": "PO"}
# Focus's accounts (x4u_account focus_chart): stock and sales of each kind.
FINISHED = ("134001", "410004")  # Stock - Finished Goods, SALES SWITCHGEAR
PARTS = ("134004", "410001")  # Stock - Raw Material, Sales Assembly Mat.
FINISHED_CATEGORIES = ("ATS Panels", "Load Banks", "Switchgear & Panels")
PART_CATEGORIES = (
    "Busbars & Insulators", "Buttons, Lamps & Switches", "Cables & Wires", "Circuit Breakers",
    "Contactors & Interlocks", "Controllers & Displays", "Enclosures & Doors", "Fans, Filters & Heaters",
    "Fasteners", "Fuses & Surge Protection", "Glands, Sleeves & Trunking", "Isolators & Changeover",
    "Lugs & Connectors", "Meters, CTs & Transformers", "Other Parts", "Power Supplies, Batteries & Solar",
    "Relays & Timers", "Sockets & Plugs", "Terminals & DIN Rail", "Tools & Consumables",
)
# What a stock category takes from the parts category that x4u_account sets up (average cost, automated).
CATEGORY_FIELDS = (
    "property_valuation", "property_cost_method", "property_stock_journal", "property_stock_account_input_categ_id",
    "property_stock_account_output_categ_id", "property_stock_account_production_cost_id",
    "property_account_expense_categ_id",
)


def set_categories(env):
    company = env.company
    Category = env["product.category"].with_company(company)
    parts = env.ref("x4u_setup_base.categ_components").with_company(company)
    finished = env.ref("x4u_ata.categ_finished").with_company(company)

    def account(code):
        found = env["account.account"].with_company(company).search([("code", "=", code)], limit=1)
        if not found:
            raise ValueError("x4u_ata: account %s of the Focus chart is missing" % code)
        return found.id

    def set_up(category, accounts):
        vals = {name: getattr(parts[name], "id", parts[name]) for name in CATEGORY_FIELDS}
        stock, income = accounts
        category.write(
            {**vals, "property_stock_valuation_account_id": account(stock), "property_account_income_categ_id": account(income)}
        )

    # ATA's parts are for panels too, not only generators ("Generator Components" is 4U's name).
    parts.write({"name": "Components", "property_account_income_categ_id": account(PARTS[1])})
    set_up(finished, FINISHED)
    for parent, names, accounts in ((finished, FINISHED_CATEGORIES, FINISHED), (parts, PART_CATEGORIES, PARTS)):
        for name in names:
            category = Category.search([("name", "=", name), ("parent_id", "=", parent.id)], limit=1)
            set_up(category or Category.create({"name": name, "parent_id": parent.id}), accounts)


def remove_default_pricelist(env):
    """Keep only ATA's pricelists: enabling pricelists makes Odoo create a "Default" one."""
    ours = env.ref("x4u_ata.pricelist_standard") + env.ref("x4u_ata.pricelist_export")
    extra = env["product.pricelist"].with_context(active_test=False).search(
        [("id", "not in", ours.ids), ("company_id", "in", ours.company_id.ids), ("item_ids", "=", False)]
    )
    extra -= env["sale.order"].with_context(active_test=False).search([("pricelist_id", "in", extra.ids)]).pricelist_id
    extra.unlink()


def use_sharjah_sales_tax(env):
    """Default sales tax 5% Sharjah, not the chart's first emirate (docs/modules/01-sales.md D12)."""
    company = env.company
    sharjah = env.ref("account.%s_uae_sale_tax_5_sharjah" % company.id, raise_if_not_found=False)
    if not sharjah:
        return
    old = company.account_sale_tax_id
    if old != sharjah:
        company.account_sale_tax_id = sharjah
        products = env["product.template"].with_context(active_test=False).search([("taxes_id", "in", old.ids)])
        products.write({"taxes_id": [Command.unlink(old.id), Command.link(sharjah.id)]})
    for xmlid in ("product_installation", "product_transport", "product_commissioning"):
        template = env.ref("x4u_ata." + xmlid).product_tmpl_id
        if not template.taxes_id:
            template.taxes_id = [Command.link(sharjah.id)]


def set_numbering(env):
    """S001, PO001, MO001 as at 4U: only the prefix and the padding, so a database in use keeps counting."""
    company = env.company
    for code, prefix in NUMBERING.items():
        env["ir.sequence"].search([("code", "=", code), ("company_id", "in", [company.id, False])]).write(
            {"prefix": prefix, "padding": 3}
        )


def set_report_names(env):
    """The management reports come from x4u_account as "4U Balance Sheet": they are ATA's here."""
    for report in env["mis.report.instance"].search([("name", "=like", "4U %")]):
        report.name = "ATA" + report.name.removeprefix("4U")


def post_init_hook(env):
    company = env.company
    remove_default_pricelist(env)
    use_sharjah_sales_tax(env)
    set_categories(env)
    set_numbering(env)
    company.write(
        {
            "quotation_validity_days": 30,
            "sale_order_template_id": env.ref("x4u_ata.template_panel_supply").id,
            "x4u_document_prefix": DOCUMENT_PREFIX,
        }
    )
    warehouse = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
    warehouse.manu_type_id.sequence_id.write({"prefix": "MO", "padding": 3})
    # The parts leave the store with their own transfer (Pick Components), as at 4U.
    warehouse.manufacture_steps = "pbm"
    env.ref("stock.route_warehouse0_mto").active = True
    warehouse.pbm_mto_pull_id.procure_method = "mts_else_mto"
    env.ref("sales_team.team_sales_department").name = "ATA Sales"
    set_report_names(env)
    for xmlid in ("product_installation", "product_transport"):
        env.ref("x4u_ata." + xmlid).product_tmpl_id.x4u_price_on_request = True
