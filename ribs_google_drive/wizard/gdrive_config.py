from odoo import api, fields, models
from odoo.http import request

from ..models.gdrive_service import PARAM_ID, PARAM_SECRET


class GoogleDriveConfig(models.TransientModel):
    """Admin screen for the Google OAuth client (stored in system parameters)."""

    _name = "ribs.gdrive.config"
    _description = "Google Drive Configuration"

    client_id = fields.Char("Client ID")
    client_secret = fields.Char("Client Secret")
    redirect_uri_local = fields.Char("Redirect URI (this server PC)", readonly=True)
    redirect_uri_current = fields.Char("Redirect URI (current address)", readonly=True)
    connected_users = fields.Integer(readonly=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ICP = self.env["ir.config_parameter"].sudo()
        res["client_id"] = ICP.get_str(PARAM_ID) or ""
        res["client_secret"] = ICP.get_str(PARAM_SECRET) or ""
        host = request.httprequest.host_url.rstrip("/") if request else ICP.get_str("web.base.url")
        local_port = request.httprequest.host.rsplit(":", 1)[1] if request and ":" in request.httprequest.host else "8069"
        res["redirect_uri_local"] = f"http://localhost:{local_port}/ribs_google_drive/callback"
        res["redirect_uri_current"] = f"{host}/ribs_google_drive/callback"
        res["connected_users"] = self.env["ribs.gdrive.token"].sudo().search_count([])
        return res

    def action_save(self):
        self.ensure_one()
        ICP = self.env["ir.config_parameter"].sudo()
        ICP.set_str(PARAM_ID, (self.client_id or "").strip())
        ICP.set_str(PARAM_SECRET, (self.client_secret or "").strip())
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Google Drive"),
                "message": self.env._("Settings saved. Users can now connect their Google Drive."),
                "type": "success",
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
