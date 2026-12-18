from odoo import api, fields, models

CONFIG_FIELDS = [
    "ribs_ticket_calendar_id", "ribs_ticket_project_id", "ribs_sla_warning_pct",
    "ribs_first_saturday_off", "ribs_month_first_mode", "ribs_month_first_leave_type_id",
    "ribs_lock_enabled", "ribs_lock_days", "ribs_lock_min_hours", "ribs_lock_start_date",
    "ribs_unlock_grace_hours",
    "ribs_ts_past_days", "ribs_ts_future_days", "ribs_ts_reminder_enabled", "ribs_ts_reminder_morning",
    "ribs_ts_reminder_evening", "ribs_ts_report_user_ids", "ribs_ot_enabled", "ribs_ot_threshold",
    "ribs_ot_grace_minutes", "ribs_ot_notify_user_ids",
]


class TicketConfig(models.TransientModel):
    """Settings of the current company (Tickets & SLA > Configuration > Settings)."""

    _name = "ribs.ticket.config"
    _description = "Tickets & SLA Settings"

    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, readonly=True)
    ribs_ticket_calendar_id = fields.Many2one("resource.calendar", "SLA Working Calendar")
    company_calendar_id = fields.Many2one(related="company_id.resource_calendar_id", string="Company Working Hours")
    ribs_ticket_project_id = fields.Many2one("project.project", "Default Ticket Project", domain=[("is_ticket_project", "=", True)])
    ribs_sla_warning_pct = fields.Float("SLA 'At Risk' Threshold (%)")
    ribs_first_saturday_off = fields.Boolean("1st Saturday of Every Month Off")
    ribs_month_first_mode = fields.Selection(related="company_id.ribs_month_first_mode", readonly=False)
    ribs_month_first_leave_type_id = fields.Many2one(
        "hr.work.entry.type", "1st-of-Month Time Off Type", domain=[("time_off_selectable", "=", True)])
    ribs_lock_enabled = fields.Boolean("Enable 3-Day Timesheet Lock")
    ribs_lock_days = fields.Integer("Lock After Missing Working Days")
    ribs_lock_min_hours = fields.Float("Minimum Hours per Working Day")
    ribs_lock_start_date = fields.Date("Lock Enforcement Start")
    ribs_unlock_grace_hours = fields.Integer("Unlock Window (hours)")
    ribs_ts_past_days = fields.Integer("Days Back Allowed")
    ribs_ts_future_days = fields.Integer("Days Ahead Allowed")
    ribs_ts_reminder_enabled = fields.Boolean("Send Timesheet Reminders")
    ribs_ts_reminder_morning = fields.Float("Previous-Day Reminder At")
    ribs_ts_reminder_evening = fields.Float("Today Reminder At")
    ribs_ts_report_user_ids = fields.Many2many("res.users", "ribs_cfg_ts_report_rel", "cfg_id", "user_id", string="Missing Timesheet Report To")
    ribs_ot_enabled = fields.Boolean("Overtime Control")
    ribs_ot_threshold = fields.Float("Overtime Above (h/day)")
    ribs_ot_grace_minutes = fields.Integer("Minutes to Correct Before Escalation")
    ribs_ot_notify_user_ids = fields.Many2many("res.users", "ribs_cfg_ot_rel", "cfg_id", "user_id", string="Overtime Escalation Copy To")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        company = self.env.company
        for fname in CONFIG_FIELDS:
            value = company[fname]
            if isinstance(value, models.BaseModel):
                value = [fields.Command.set(value.ids)] if company._fields[fname].type == "many2many" else value.id
            res[fname] = value
        return res

    def action_save(self):
        self.ensure_one()
        vals = {}
        for fname in CONFIG_FIELDS:
            value = self[fname]
            if isinstance(value, models.BaseModel):
                value = [fields.Command.set(value.ids)] if self._fields[fname].type == "many2many" else value.id
            vals[fname] = value
        self.company_id.sudo().write(vals)
        if self.ribs_first_saturday_off:
            self.company_id.sudo()._ribs_generate_first_saturdays()
        return {"type": "ir.actions.act_window_close"}

    def action_generate_first_saturdays(self):
        self.action_save()
        self.company_id.sudo()._ribs_generate_first_saturdays()
        return {"type": "ir.actions.act_window_close"}
