"""ATA's letterhead: its own terms on the quotation and its name on the management reports."""
import os

from lxml import etree
from markupsafe import Markup

from odoo import SUPERUSER_ID, api
from odoo.tools import file_path

from odoo.addons.x4u_ata.hooks import set_report_names


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    set_report_names(env)
    template = env.ref("x4u_ata.template_panel_supply", raise_if_not_found=False)
    # The data file is noupdate: only the text it had before is replaced, never one typed by ATA.
    if template and "12 months from the date of delivery." in (template.note or ""):
        tree = etree.parse(file_path(os.path.join("x4u_ata", "data", "sale_order_template_data.xml")))
        note = tree.find(".//record[@id='template_panel_supply']/field[@name='note']")
        template.note = Markup("".join(etree.tostring(p, encoding="unicode") for p in note))
