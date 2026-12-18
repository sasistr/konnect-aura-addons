"""Helpdesk fields on the Tickets & SLA settings screen."""
from odoo import api, fields, models

from ..models.res_company import HD_CONFIG_FIELDS


class TicketConfig(models.TransientModel):
    _inherit = "ribs.ticket.config"

    hd_customer_mail_enabled = fields.Boolean("Email the Customer at Each Stage")
    hd_staff_copy_user_ids = fields.Many2many("res.users", "hd_cfg_staff_copy_rel", "cfg_id", "user_id", string="Staff Copy of Customer Emails")
    hd_live_reminder_days = fields.Integer("Live: Remind Customer After (days)")
    hd_live_close_days = fields.Integer("Live: Auto-Close After (days)")
    hd_alert_user_ids = fields.Many2many("res.users", "hd_cfg_alert_rel", "cfg_id", "user_id", string="Delay Alerts To")
    hd_delay_grace_hours = fields.Float("Delay Alert After Due + (hours)")
    hd_func_grace_hours = fields.Float("Functional Approval Alert After (hours)")
    hd_pending_days = fields.Integer("Pending Digest: Overdue By (days)")
    hd_pending_report_user_ids = fields.Many2many("res.users", "hd_cfg_pending_rel", "cfg_id", "user_id", string="Pending Task Report To")
    hd_intake_report_user_ids = fields.Many2many("res.users", "hd_cfg_intake_rel", "cfg_id", "user_id", string="Unconverted Email Report To")
    hd_intake_block_subjects = fields.Text("Auto-Ignore Email Subjects")
    hd_auto_pause_enabled = fields.Boolean("Auto-Pause Timers After Working Hours")
    hd_auto_pause_grace_hours = fields.Float("Auto-Pause After Day End + (hours)")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        company = self.env.company
        for fname in HD_CONFIG_FIELDS:
            value = company[fname]
            res[fname] = [fields.Command.set(value.ids)] if isinstance(value, models.BaseModel) else value
        return res

    def action_save(self):
        vals = {}
        for fname in HD_CONFIG_FIELDS:
            value = self[fname]
            vals[fname] = [fields.Command.set(value.ids)] if isinstance(value, models.BaseModel) else value
        self.company_id.sudo().write(vals)
        return super().action_save()
