from odoo import fields, models


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    x4u_device_name = fields.Char(
        "Name on the Fingerprint Device",
        copy=False,
        groups="hr.group_hr_user",
        help="As the device's file writes it. Kept by itself when the file is loaded with this employee chosen.",
    )
    x4u_overtime = fields.Boolean(
        "Extra Hours Counted",
        groups="hr.group_hr_user",
        help="Ticked: the extra hours of the days loaded from the fingerprint file are approved. "
        "Not ticked: they are refused, and the manager can still approve a day by hand.",
    )
