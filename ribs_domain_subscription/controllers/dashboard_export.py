import json

from odoo.http import Controller, request, route
from odoo.http.stream import content_disposition

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class DomainDashboardExport(Controller):

    @route("/ribs_domain_subscription/dashboard/export", type="http", auth="user", methods=["POST"])
    def export(self, model, domains="[]", title="Export", **kw):
        """Download the records behind a dashboard tile / chart / table as Excel.
        Runs as the logged-in user, so access rights and record rules apply."""
        content, filename = request.env["subscription.domain.dashboard"]._export_xlsx(
            model, json.loads(domains), title
        )
        return request.make_response(
            content,
            headers=[
                ("Content-Type", XLSX),
                ("Content-Disposition", content_disposition(filename)),
                ("Content-Length", len(content)),
            ],
        )
