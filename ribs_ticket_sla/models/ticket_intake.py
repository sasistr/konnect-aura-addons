from odoo import api, fields, models
from odoo.tools import html2plaintext


class TicketIntake(models.Model):
    """Triage queue: one record per incoming customer email.

    Point an Incoming Mail Server (e.g. Outlook OAuth) to 'Create a new record:
    Ticket Email' to fill it automatically."""

    _name = "ribs.ticket.intake"
    _description = "Ticket Email (Triage Queue)"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_received desc, id desc"
    _primary_email = "email_from"

    name = fields.Char("Subject", required=True, default=lambda self: self.env._("(no subject)"))
    email_from = fields.Char("From")
    partner_id = fields.Many2one("res.partner", "Customer", tracking=True)
    body = fields.Html("Email", sanitize=True)
    preview = fields.Char(compute="_compute_preview")
    date_received = fields.Datetime("Received", default=fields.Datetime.now)
    state = fields.Selection([
        ("new", "New"),
        ("converted", "Converted to Ticket"),
        ("ignored", "Archived / Ignored"),
    ], default="new", required=True, tracking=True, index=True)
    task_id = fields.Many2one("project.task", "Ticket", readonly=True, copy=False)
    company_id = fields.Many2one("res.company", default=lambda self: self.env.company, required=True)
    user_id = fields.Many2one("res.users", "Triaged By", readonly=True, copy=False)

    @api.depends("body")
    def _compute_preview(self):
        for rec in self:
            text = html2plaintext(rec.body or "").strip().replace("\n", " ")
            rec.preview = text[:160]

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        values = dict(custom_values or {})
        values.setdefault("name", msg_dict.get("subject") or self.env._("(no subject)"))
        values.setdefault("email_from", msg_dict.get("email_from"))
        values.setdefault("body", msg_dict.get("body"))
        if msg_dict.get("date"):
            values.setdefault("date_received", msg_dict["date"])
        if msg_dict.get("author_id"):
            values.setdefault("partner_id", msg_dict["author_id"])
        return super().message_new(msg_dict, custom_values=values)

    def action_convert(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Convert to Ticket"),
            "res_model": "ribs.ticket.convert",
            "view_mode": "form",
            "target": "new",
            "context": {"default_intake_id": self.id},
        }

    def action_ignore(self):
        self.write({"state": "ignored", "user_id": self.env.uid})

    def action_reset(self):
        self.filtered(lambda r: r.state == "ignored").write({"state": "new", "user_id": False})

    def action_open_ticket(self):
        self.ensure_one()
        return self.task_id.get_record_default_action()
