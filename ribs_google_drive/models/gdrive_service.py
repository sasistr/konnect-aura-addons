import logging
import re
import secrets
from datetime import timedelta
from urllib.parse import urlencode

import requests

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/drive/v3"
SCOPES = "openid email profile https://www.googleapis.com/auth/drive.readonly"
TIMEOUT = 30
PARAM_ID = "ribs_google_drive.client_id"
PARAM_SECRET = "ribs_google_drive.client_secret"

FILE_FIELDS = ("id,name,mimeType,size,modifiedTime,iconLink,thumbnailLink,webViewLink,"
               "owners(displayName,emailAddress),starred,shared,parents,driveId")

# Google Workspace files cannot be downloaded as-is: export them.
EXPORTS = {
    "application/vnd.google-apps.document": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".docx"),
    "application/vnd.google-apps.spreadsheet": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
    "application/vnd.google-apps.presentation": (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation", ".pptx"),
    "application/vnd.google-apps.drawing": ("application/pdf", ".pdf"),
    "application/vnd.google-apps.script": ("application/vnd.google-apps.script+json", ".json"),
}
FOLDER = "application/vnd.google-apps.folder"
MISSING_SCOPE_MSG = (
    "Google Drive permission was not granted. Click 'Connect Google Drive' again and, on Google's "
    "permission page, tick the box 'See and download all your Google Drive files' (or 'Select all') "
    "before clicking Continue."
)
# Drive file / folder / shared-drive ids: letters, digits, '-' and '_' only
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,200}$")
ORDERS = {"folder,name", "folder,modifiedTime desc", "modifiedTime desc", "name"}


def _check_id(value):
    if value and not _ID_RE.match(str(value)):
        raise UserError("Invalid Google Drive id.")
    return value


class GoogleDriveService(models.AbstractModel):
    """Google Drive API client used by the Odoo client action and controllers.
    Always acts for the *current* user with that user's own tokens."""

    _name = "ribs.gdrive"
    _description = "Google Drive Service"

    # ------------------------------------------------------------------ config
    @api.model
    def _get_client(self):
        ICP = self.env["ir.config_parameter"].sudo()
        cid, secret = ICP.get_str(PARAM_ID), ICP.get_str(PARAM_SECRET)
        if not cid or not secret:
            raise UserError(self.env._(
                "Google Drive is not configured yet. An administrator must enter the "
                "Client ID and Client Secret in Google Drive > Configuration."))
        return cid, secret

    @api.model
    def _token(self):
        return self.env["ribs.gdrive.token"].sudo().search([("user_id", "=", self.env.uid)], limit=1)

    # ------------------------------------------------------------------ OAuth
    @api.model
    def _authorize_url(self, redirect_uri, state):
        cid, _secret = self._get_client()
        return AUTH_URL + "?" + urlencode({
            "client_id": cid,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": SCOPES,
            "access_type": "offline",
            "include_granted_scopes": "true",
            "prompt": "consent select_account",
            "state": state,
        })

    @api.model
    def _new_state(self):
        return secrets.token_urlsafe(24)

    @api.model
    def _exchange_code(self, code, redirect_uri):
        cid, secret = self._get_client()
        r = requests.post(TOKEN_URL, data={
            "code": code, "client_id": cid, "client_secret": secret,
            "redirect_uri": redirect_uri, "grant_type": "authorization_code",
        }, timeout=TIMEOUT)
        data = r.json()
        if r.status_code != 200 or "access_token" not in data:
            raise UserError(self.env._("Google refused the connection: %s",
                                       data.get("error_description") or data.get("error") or r.text[:300]))
        if not self._has_drive_scope(data.get("scope")):
            # Google lets the user untick the Drive permission: do not keep a useless connection
            self._revoke(data.get("refresh_token") or data["access_token"])
            raise UserError(MISSING_SCOPE_MSG)
        info = requests.get("https://openidconnect.googleapis.com/v1/userinfo",
                            headers={"Authorization": f"Bearer {data['access_token']}"}, timeout=TIMEOUT).json()
        vals = {
            "user_id": self.env.uid,
            "access_token": data["access_token"],
            "token_expiry": fields.Datetime.now() + timedelta(seconds=int(data.get("expires_in", 3600)) - 60),
            "scope": data.get("scope"),
            "google_email": info.get("email"),
            "google_name": info.get("name"),
        }
        if data.get("refresh_token"):
            vals["refresh_token"] = data["refresh_token"]
        token = self._token()
        if token:
            token.write(vals)
        else:
            self.env["ribs.gdrive.token"].sudo().create(vals)

    @staticmethod
    def _has_drive_scope(scope):
        return "https://www.googleapis.com/auth/drive" in (scope or "")

    @staticmethod
    def _revoke(token_value):
        if not token_value:
            return
        try:
            requests.post(REVOKE_URL, params={"token": token_value}, timeout=TIMEOUT)
        except Exception:
            _logger.info("Google token revoke failed; ignoring")

    @api.model
    def _access_token(self):
        token = self._token()
        if not token:
            raise UserError(self.env._("Your Google Drive is not connected."))
        if token.access_token and token.token_expiry and token.token_expiry > fields.Datetime.now():
            return token.access_token
        if not token.refresh_token:
            token.unlink()
            raise UserError(self.env._("Your Google Drive connection expired. Please connect again."))
        cid, secret = self._get_client()
        r = requests.post(TOKEN_URL, data={
            "client_id": cid, "client_secret": secret,
            "refresh_token": token.refresh_token, "grant_type": "refresh_token",
        }, timeout=TIMEOUT)
        data = r.json()
        if r.status_code != 200 or "access_token" not in data:
            if data.get("error") == "invalid_grant":
                token.unlink()  # revoked or expired: force a fresh connection
                raise UserError(self.env._("Google access was revoked or expired. Please connect again."))
            raise UserError(self.env._("Could not refresh Google access: %s", data.get("error_description") or r.text[:300]))
        token.write({
            "access_token": data["access_token"],
            "token_expiry": fields.Datetime.now() + timedelta(seconds=int(data.get("expires_in", 3600)) - 60),
        })
        return data["access_token"]

    @api.model
    def _get(self, path, params=None, stream=False):
        r = requests.get(f"{API}{path}", params=params or {}, stream=stream, timeout=TIMEOUT,
                         headers={"Authorization": f"Bearer {self._access_token()}"})
        if r.status_code >= 400:
            try:
                msg = r.json().get("error", {}).get("message")
            except Exception:
                msg = r.text[:300]
            raise UserError(self.env._("Google Drive error (%(code)s): %(msg)s", code=r.status_code, msg=msg))
        return r

    # ------------------------------------------------------------------ JS API
    @api.model
    def get_status(self):
        ICP = self.env["ir.config_parameter"].sudo()
        configured = bool(ICP.get_str(PARAM_ID) and ICP.get_str(PARAM_SECRET))
        token = self._token()
        scope_error = False
        if token and not self._has_drive_scope(token.scope):
            # connected earlier without the Drive permission: drop it so the user reconnects
            self._revoke(token.refresh_token or token.access_token)
            token.unlink()
            token = self._token()
            scope_error = MISSING_SCOPE_MSG
        res = {
            "configured": configured,
            "error": scope_error,
            "connected": bool(token and token.refresh_token),
            "email": token.google_email if token else False,
            "name": token.google_name if token else False,
            "is_admin": self.env.user.has_group("base.group_system"),
            "quota": False,
        }
        if res["connected"]:
            try:
                about = self._get("/about", {"fields": "user(displayName,emailAddress,photoLink),storageQuota"}).json()
                res["quota"] = about.get("storageQuota")
                res["photo"] = about.get("user", {}).get("photoLink")
            except UserError as e:
                res["connected"] = bool(self._token())
                res["error"] = str(e)
        return res

    @api.model
    def list_shared_drives(self):
        out, page = [], None
        while True:
            params = {"pageSize": 100, "fields": "nextPageToken,drives(id,name)"}
            if page:
                params["pageToken"] = page
            data = self._get("/drives", params).json()
            out += data.get("drives", [])
            page = data.get("nextPageToken")
            if not page:
                return out

    @api.model
    def list_files(self, view="my", folder_id=False, drive_id=False, search="", page_token=False, order="folder,name"):
        """view: my | shared | starred | recent | drive (a shared drive)."""
        _check_id(folder_id)
        _check_id(drive_id)
        if order not in ORDERS:
            order = "folder,name"
        q = ["trashed = false"]
        params = {
            "pageSize": 100,
            "fields": f"nextPageToken,files({FILE_FIELDS})",
            "supportsAllDrives": "true",
            "includeItemsFromAllDrives": "true",
            "orderBy": order,
        }
        search = (search or "").strip().replace("\\", "\\\\").replace("'", "\\'")
        if search:
            q.append(f"(name contains '{search}' or fullText contains '{search}')")
        if folder_id:
            q.append(f"'{folder_id}' in parents")
            if drive_id:
                params.update(corpora="drive", driveId=drive_id)
        elif view == "drive" and drive_id:
            params.update(corpora="drive", driveId=drive_id)
            if not search:
                q.append(f"'{drive_id}' in parents")
        elif view == "shared":
            q.append("sharedWithMe = true")
        elif view == "starred":
            q.append("starred = true")
        elif view == "recent":
            q.append(f"mimeType != '{FOLDER}'")
            params["orderBy"] = "viewedByMeTime desc"
        elif not search:
            q.append("'root' in parents")
        if search:
            params.pop("orderBy", None)  # Drive does not allow orderBy with fullText search
        params["q"] = " and ".join(q)
        if page_token:
            params["pageToken"] = page_token
        data = self._get("/files", params).json()
        files = data.get("files", [])
        for f in files:
            f["is_folder"] = f.get("mimeType") == FOLDER
            f["is_google"] = f.get("mimeType", "").startswith("application/vnd.google-apps.")
            f["previewable"] = self._previewable(f.get("mimeType", ""))
            f["owner"] = (f.get("owners") or [{}])[0].get("displayName", "")
        return {"files": files, "next_page_token": data.get("nextPageToken", False)}

    @api.model
    def get_path(self, folder_id):
        """Breadcrumb from the root down to folder_id."""
        _check_id(folder_id)
        path = []
        current = folder_id
        for _i in range(25):
            if not current:
                break
            meta = self._get(f"/files/{current}", {"fields": "id,name,parents,driveId", "supportsAllDrives": "true"}).json()
            path.insert(0, {"id": meta["id"], "name": meta["name"]})
            parents = meta.get("parents") or []
            current = parents[0] if parents else False
        return path

    @api.model
    def disconnect(self):
        token = self._token()
        if token:
            try:
                if token.refresh_token:
                    requests.post(REVOKE_URL, params={"token": token.refresh_token}, timeout=TIMEOUT)
            except Exception:
                _logger.info("Google token revoke failed; removing it locally anyway")
            token.unlink()
        return True

    # ------------------------------------------------------------------ download
    @staticmethod
    def _previewable(mime):
        return (mime == "application/pdf" or mime.startswith("image/") or mime.startswith("text/")
                or mime.startswith("video/") or mime.startswith("audio/")
                or mime in ("application/vnd.google-apps.document",
                            "application/vnd.google-apps.spreadsheet",
                            "application/vnd.google-apps.presentation",
                            "application/vnd.google-apps.drawing", "application/json"))

    @api.model
    def _open_download(self, file_id, inline=False):
        """Return (requests.Response streaming the content, filename, mimetype)."""
        _check_id(file_id)
        meta = self._get(f"/files/{file_id}", {"fields": "id,name,mimeType,size", "supportsAllDrives": "true"}).json()
        mime, name = meta.get("mimeType", ""), meta.get("name") or file_id
        if mime == FOLDER:
            raise UserError(self.env._("Folders cannot be downloaded directly."))
        if mime.startswith("application/vnd.google-apps."):
            # preview -> PDF (renders in the browser); download -> Office format
            export_mime, ext = ("application/pdf", ".pdf") if inline else EXPORTS.get(mime, ("application/pdf", ".pdf"))
            r = self._get(f"/files/{file_id}/export", {"mimeType": export_mime}, stream=True)
            if not name.lower().endswith(ext):
                name += ext
            return r, name, export_mime
        r = self._get(f"/files/{file_id}", {"alt": "media", "supportsAllDrives": "true"}, stream=True)
        return r, name, mime or "application/octet-stream"
