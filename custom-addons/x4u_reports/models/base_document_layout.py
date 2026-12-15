from odoo import fields, models


class BaseDocumentLayout(models.TransientModel):
    """x4u_reports §2: Configure Document Layout previews a layout with this wizard as its
    `company`, so the 4U Letterhead needs the letterhead fields here too. Without them an
    Administrator printing for a company with no layout chosen yet (Odoo opens this wizard first)
    got "'base.document.layout' object has no attribute 'x4u_lh_ready'"."""

    _inherit = "base.document.layout"

    x4u_lh_name = fields.Char(related="company_id.x4u_lh_name")
    x4u_lh_tagline = fields.Char(related="company_id.x4u_lh_tagline")
    x4u_lh_name_ar = fields.Char(related="company_id.x4u_lh_name_ar")
    x4u_lh_tagline_ar = fields.Char(related="company_id.x4u_lh_tagline_ar")
    x4u_lh_logo = fields.Image(related="company_id.x4u_lh_logo")
    x4u_lh_watermark = fields.Image(related="company_id.x4u_lh_watermark")
    x4u_lh_brands = fields.Image(related="company_id.x4u_lh_brands")
    x4u_lh_ready = fields.Boolean(related="company_id.x4u_lh_ready")

    def _x4u_lh_contact_line(self):
        self.ensure_one()
        return self.company_id._x4u_lh_contact_line()
