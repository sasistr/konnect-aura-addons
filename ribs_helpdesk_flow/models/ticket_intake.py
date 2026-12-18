"""Email inbox: subject block list and the daily digest of unconverted emails."""
from markupsafe import Markup, escape

from odoo import api, models


class TicketIntake(models.Model):
    _inherit = "ribs.ticket.intake"

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        record = super().message_new(msg_dict, custom_values=custom_values)
        record._hd_apply_block_list()
        return record

    def _hd_apply_block_list(self):
        for rec in self.filtered(lambda r: r.state == "new"):
            words = [w.strip().lower() for w in (rec.company_id.hd_intake_block_subjects or "").splitlines() if w.strip()]
            subject = (rec.name or "").lower()
            hit = next((w for w in words if w in subject), None)
            if hit:
                rec.write({"state": "ignored"})
                rec.message_post(body=self.env._("Ignored automatically (subject contains '%s').", hit),
                                 subtype_xmlid="mail.mt_note")

    @api.model
    def _cron_hd_intake_digest(self):
        """Daily: list of emails still waiting for triage, to the configured users."""
        for company in self.env["res.company"].search([("hd_intake_report_user_ids", "!=", False)]):
            pending = self.sudo().search([("state", "=", "new"), ("company_id", "=", company.id)], order="date_received")
            pending._hd_apply_block_list()
            pending = pending.filtered(lambda r: r.state == "new")
            if not pending:
                continue
            rows = "".join(
                f"<tr><td style='padding:4px 8px'>{escape(r.date_received or '')}</td><td style='padding:4px 8px'>{escape(r.email_from or '')}</td>"
                f"<td style='padding:4px 8px'>{escape(r.name or '')}</td></tr>" for r in pending)
            html = Markup("<p>{t}</p><table border='1' style='border-collapse:collapse'><tr style='background:#f3f4f6'>"
                          "<th style='padding:4px 8px'>Received</th><th style='padding:4px 8px'>From</th><th style='padding:4px 8px'>Subject</th></tr>{r}</table>"
                          ).format(t=self.env._("%s email(s) are not converted to tickets yet:", len(pending)), r=Markup(rows))
            self.env["project.task"]._hd_mail_users(
                company.hd_intake_report_user_ids, self.env._("Mails not yet converted to tickets: %s", len(pending)), html)
