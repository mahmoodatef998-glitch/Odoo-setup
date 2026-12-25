from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    def session_info(self):
        """The label of a database that is not the real one (the training database says
        "Training"), shown in the navbar and on the Home page so nobody mixes them up."""
        info = super().session_info()
        info["x4u_environment_label"] = (
            self.env["ir.config_parameter"].sudo().get_param("x4u_theme.environment_label") or ""
        )
        # The name of a real system among several (4U / 2026, 4U / 2027): the navbar and the login page
        # say it, without the practice note of the label above.
        info["x4u_system_name"] = self.env["ir.config_parameter"].sudo().get_param("x4u_theme.system_name") or ""
        return info
