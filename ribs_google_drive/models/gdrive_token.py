from odoo import fields, models


class GoogleDriveToken(models.Model):
    """OAuth tokens of one Odoo user's Google account.

    Only system administrators have model access; everything else goes
    through ``ribs.gdrive`` which reads the current user's row with sudo()."""

    _name = "ribs.gdrive.token"
    _description = "Google Drive Connection"
    _rec_name = "google_email"

    user_id = fields.Many2one("res.users", required=True, ondelete="cascade", index=True)
    google_email = fields.Char()
    google_name = fields.Char()
    access_token = fields.Char()
    refresh_token = fields.Char()
    token_expiry = fields.Datetime()
    scope = fields.Char()

    _user_uniq = models.Constraint("UNIQUE(user_id)", "This user is already connected to Google Drive.")
