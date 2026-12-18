from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    def session_info(self):
        """Spec §29: the browser knows the lists that get the Download button."""
        info = super().session_info()
        if self.env.user._is_internal():
            info["x4u_download_models"] = self.env["x4u.list.download"]._x4u_allowed_models()
        return info
