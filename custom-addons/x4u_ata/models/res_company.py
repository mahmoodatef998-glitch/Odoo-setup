from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    # The top of ATA's letterhead as it is on its paper: the names, the logo, the contacts and the two
    # lines. The TRN is not in the picture: the documents write it in its place from the company's Tax ID.
    x4u_lh_header = fields.Image(
        "Letterhead Header", max_width=2500, max_height=600,
        help="The whole top of the page, in one picture across the page. Loaded by scripts/set_ata_letterhead.py.",
    )


class BaseDocumentLayout(models.TransientModel):
    # Configure Document Layout previews with this wizard as the company (x4u_reports).
    _inherit = "base.document.layout"

    x4u_lh_header = fields.Image(related="company_id.x4u_lh_header")
