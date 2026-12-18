import io
import json
import logging
import re

from werkzeug.exceptions import InternalServerError

from odoo import fields, http
from odoo.http import content_disposition, request
from odoo.tools.misc import xlsxwriter

_logger = logging.getLogger(__name__)
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class X4uListDownloadController(http.Controller):
    """Spec §29: the file of the Download button. The checks are in x4u.list.download."""

    @http.route("/x4u_account/list_download", type="http", auth="user", methods=["POST"])
    def x4u_list_download(self, data):
        try:
            params = json.loads(data)
            context = params.get("context") or {}
            request.update_context(
                **{key: context[key] for key in ("lang", "tz", "allowed_company_ids") if context.get(key)}
            )
            Download = request.env["x4u.list.download"]
            pdf = params.get("file_type") == "pdf"
            table = Download._x4u_table(params)
            if pdf:
                content = Download._x4u_pdf(table)
            else:
                output = io.BytesIO()
                with xlsxwriter.Workbook(output, {"in_memory": True}) as workbook:
                    Download._x4u_xlsx(workbook, table)
                content = output.getvalue()
            title = re.sub(r'[\\/:*?"<>|\s]+', " ", params.get("title") or "List").strip()
            name = "%s %s.%s" % (title, fields.Date.context_today(Download), "pdf" if pdf else "xlsx")
            return request.make_response(content, headers=[
                ("Content-Type", "application/pdf" if pdf else XLSX),
                ("Content-Length", len(content)),
                ("Content-Disposition", content_disposition(name)),
            ])
        except Exception as exc:
            # As Odoo's own export: the browser shows the message.
            _logger.warning("List download failed", exc_info=True)
            payload = json.dumps({"code": 200, "message": "Odoo Server Error", "data": http.serialize_exception(exc)})
            raise InternalServerError(payload) from exc
