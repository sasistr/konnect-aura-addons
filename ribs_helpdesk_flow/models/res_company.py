"""Helpdesk settings stored on the company (customer mails, alerts, digests)."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import api, fields, models

from odoo.addons.ribs_ticket_sla.models.common import to_naive_utc

HD_CONFIG_FIELDS = [
    "hd_customer_mail_enabled", "hd_staff_copy_user_ids", "hd_live_reminder_days", "hd_live_close_days",
    "hd_alert_user_ids", "hd_delay_grace_hours", "hd_func_grace_hours", "hd_pending_days",
    "hd_pending_report_user_ids", "hd_intake_report_user_ids", "hd_intake_block_subjects",
    "hd_auto_pause_enabled", "hd_auto_pause_grace_hours",
]


class ResCompany(models.Model):
    _inherit = "res.company"

    hd_customer_mail_enabled = fields.Boolean("Email the Customer at Each Stage", default=True)
    hd_staff_copy_user_ids = fields.Many2many(
        "res.users", "hd_company_staff_copy_rel", "company_id", "user_id", string="Staff Copy of Customer Emails",
        domain=[("share", "=", False)])
    hd_live_reminder_days = fields.Integer("Live: Remind Customer After (days)", default=3,
                                           help="Days after the production update; 0 = no reminder.")
    hd_live_close_days = fields.Integer("Live: Auto-Close After (days)", default=7,
                                        help="Days after the production update without customer answer; 0 = never.")
    hd_alert_user_ids = fields.Many2many(
        "res.users", "hd_company_alert_rel", "company_id", "user_id", string="Delay Alerts To",
        domain=[("share", "=", False)], help="Empty = the ticket's Team Lead and Coordinator.")
    hd_delay_grace_hours = fields.Float("Delay Alert After Due + (hours)", default=1.0)
    hd_auto_pause_enabled = fields.Boolean(
        "Auto-Pause Timers After Working Hours", default=True,
        help="A development / unit test timer still running after the end of the person's working day "
             "is paused automatically; the hours stop at the end of the working day.")
    hd_auto_pause_grace_hours = fields.Float("Auto-Pause After Day End + (hours)", default=0.5)
    hd_func_grace_hours = fields.Float("Functional Approval Alert After (hours)", default=4.0)
    hd_pending_days = fields.Integer("Pending Digest: Overdue By (days)", default=2)
    hd_pending_report_user_ids = fields.Many2many(
        "res.users", "hd_company_pending_rel", "company_id", "user_id", string="Pending Task Report To",
        domain=[("share", "=", False)])
    hd_intake_report_user_ids = fields.Many2many(
        "res.users", "hd_company_intake_rel", "company_id", "user_id", string="Unconverted Email Report To",
        domain=[("share", "=", False)])
    hd_intake_block_subjects = fields.Text(
        "Auto-Ignore Email Subjects", help="One per line; an incoming email whose subject contains one of "
        "these texts (case-insensitive) is archived as 'Ignored' automatically.")

    @api.model
    def _hd_align_crons(self):
        """Daily helpdesk jobs at 09:00 local time (admin's timezone)."""
        tz = ZoneInfo(self.env.ref("base.user_admin").tz or self.env.company.tz or "UTC")
        now = datetime.now(tz)
        day = now.date() if now.time() < time(9, 0) else now.date() + timedelta(days=1)
        for xmlid in ("ribs_helpdesk_flow.ir_cron_hd_pending", "ribs_helpdesk_flow.ir_cron_hd_followup",
                      "ribs_helpdesk_flow.ir_cron_hd_intake_digest"):
            cron = self.env.ref(xmlid, raise_if_not_found=False)
            if cron:
                cron.sudo().nextcall = to_naive_utc(datetime.combine(day, time(9, 0), tzinfo=tz))
