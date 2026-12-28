from odoo import models


class HrAttendance(models.Model):
    _inherit = "hr.attendance"

    def write(self, vals):
        res = super().write(vals)
        # A corrected time (the missing fingerprint typed) changes the extra hours: decide them again.
        if ("check_in" in vals or "check_out" in vals) and "overtime_status" not in vals:
            self._x4u_decide_extra_hours()
        return res

    def _x4u_decide_extra_hours(self):
        """Approve the extra hours of the employees who are paid them, refuse the others'.

        Short hours are always kept. Only where the company approves extra hours by manager."""
        done = self.filtered(
            lambda a: a.check_out and a.employee_id.company_id.attendance_overtime_validation == "by_manager"
        )
        # Odoo takes the hours to count only while the day waits for approval: once approved they
        # stay as they were, even after a corrected time.
        done.overtime_status = "to_approve"
        done.flush_recordset()
        refused = done.filtered(lambda a: a.overtime_hours > 0 and not a.employee_id.sudo().x4u_overtime)
        refused.action_refuse_overtime()
        (done - refused).action_approve_overtime()
