import logging
from urllib.parse import quote

from werkzeug.wrappers import Response

from odoo.exceptions import UserError
from odoo.http import Controller, request, route
from odoo.http.stream import content_disposition

_logger = logging.getLogger(__name__)
CALLBACK = "/ribs_google_drive/callback"
BACK_TO_APP = "/odoo/action-ribs_google_drive.action_gdrive_browser"


def _redirect_uri():
    # Google only accepts http:// for localhost; on other hosts use https.
    return request.httprequest.host_url.rstrip("/") + CALLBACK


class GoogleDriveController(Controller):

    @route("/ribs_google_drive/authorize", type="http", auth="user")
    def authorize(self, **kw):
        service = request.env["ribs.gdrive"]
        state = service._new_state()
        request.session["ribs_gdrive_state"] = state
        try:
            url = service._authorize_url(_redirect_uri(), state)
        except UserError as e:
            return request.redirect(f"{BACK_TO_APP}?gdrive_error={quote(str(e))}", local=True)
        return request.redirect(url, local=False)

    @route(CALLBACK, type="http", auth="user")
    def callback(self, code=None, state=None, error=None, **kw):
        expected = request.session.pop("ribs_gdrive_state", None)
        if error:
            msg = f"Google: {error}"
        elif not state or state != expected:
            msg = "Security check failed (state mismatch). Please try connecting again."
        else:
            try:
                request.env["ribs.gdrive"]._exchange_code(code, _redirect_uri())
                return request.redirect(BACK_TO_APP, local=True)
            except UserError as e:
                msg = str(e)
            except Exception as e:  # network errors etc.
                _logger.exception("Google Drive connection failed")
                msg = f"Connection failed: {e}"
        return request.redirect(f"{BACK_TO_APP}?gdrive_error={quote(msg)}", local=True)

    @route("/ribs_google_drive/file/<string:file_id>", type="http", auth="user")
    def file(self, file_id, inline=None, **kw):
        """Stream a Drive file through Odoo (download, or inline for preview)."""
        try:
            r, name, mime = request.env["ribs.gdrive"]._open_download(file_id, inline=bool(inline))
        except UserError as e:
            return Response(str(e), status=400, content_type="text/plain; charset=utf-8")
        content_type = mime
        if inline and (mime.startswith("text/") or mime in ("application/json", "application/xml")):
            # Drive files must never run scripts in Odoo's origin: show text/html/xml as plain text
            content_type = "text/plain; charset=utf-8"
        headers = [
            ("Content-Type", content_type),
            ("Content-Disposition", content_disposition(name, "inline" if inline else "attachment")),
            ("X-Content-Type-Options", "nosniff"),
            ("Cache-Control", "private, no-store"),
        ]
        if r.headers.get("Content-Length"):
            headers.append(("Content-Length", r.headers["Content-Length"]))
        if inline and mime == "image/svg+xml":
            headers.append(("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'"))
        return Response(r.iter_content(chunk_size=256 * 1024), headers=headers, direct_passthrough=True)
