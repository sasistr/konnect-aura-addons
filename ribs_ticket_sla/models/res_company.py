import logging
from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

from .common import day_bounds_utc, today_in_tz

_logger = logging.getLogger(__name__)


class ResCompany(models.Model):
    _inherit = "res.company"

    ribs_ticket_calendar_id = fields.Many2one(
        "resource.calendar", "SLA Working Calendar",
        help="Working hours used by the SLA clock. Empty = the company's default working hours.")
    ribs_ticket_project_id = fields.Many2one("project.project", "Default Ticket Project")
    ribs_sla_warning_pct = fields.Float("SLA 'At Risk' Threshold (%)", default=75.0)
    ribs_first_saturday_off = fields.Boolean("1st Saturday of Every Month Off", default=True)
    ribs_month_first_mode = fields.Selection([
        ("none", "Do nothing"),
        ("company_off", "Company day off for all employees"),
        ("leave_type", "Time off of a given type for each employee"),
    ], string="1st Day of Every Month", default="company_off", required=True)
    ribs_month_first_leave_type_id = fields.Many2one(
        "hr.work.entry.type", "1st-of-Month Time Off Type", domain=[("time_off_selectable", "=", True)])
    ribs_lock_enabled = fields.Boolean("Enable 3-Day Timesheet Lock", default=True)
    ribs_lock_days = fields.Integer("Lock After Missing Working Days", default=3)
    ribs_lock_min_hours = fields.Float(
        "Minimum Hours per Working Day", default=0.0,
        help="A day only counts as filled when at least this many hours are logged. 0 = any entry.")
    ribs_lock_start_date = fields.Date(
        "Lock Enforcement Start", help="Days before this date are never counted as missing.")
    ribs_unlock_grace_hours = fields.Integer("Unlock Window (hours)", default=24)

    # ---- Phase 3: timesheet compliance
    ribs_ts_past_days = fields.Integer(
        "Timesheet: Days Back Allowed", default=7,
        help="Employees may log time at most this many days in the past. 0 = no limit.")
    ribs_ts_future_days = fields.Integer(
        "Timesheet: Days Ahead Allowed", default=0,
        help="Employees may log time at most this many days ahead (0 = today at the latest).")
    ribs_ts_reminder_enabled = fields.Boolean("Send Timesheet Reminders", default=True)
    ribs_ts_reminder_morning = fields.Float(
        "Reminder for Previous Day At", default=10.0, help="Local hour (e.g. 10.0 = 10:00).")
    ribs_ts_reminder_evening = fields.Float(
        "Reminder for Today At", default=18.0, help="Local hour (e.g. 18.0 = 18:00).")
    ribs_ts_report_user_ids = fields.Many2many(
        "res.users", "ribs_company_ts_report_rel", "company_id", "user_id",
        string="Missing Timesheet Report To", domain=[("share", "=", False)],
        help="Receive the daily list of employees with missing / short timesheets "
        "(managers always receive their own team).")
    ribs_ot_enabled = fields.Boolean("Overtime Control", default=True)
    ribs_ot_threshold = fields.Float(
        "Overtime Above (hours per day)", default=8.0,
        help="A day with more logged hours than this needs a correction or manager approval.")
    ribs_ot_grace_minutes = fields.Integer(
        "Time to Correct Before Escalation (minutes)", default=120)
    ribs_ot_notify_user_ids = fields.Many2many(
        "res.users", "ribs_company_ot_notify_rel", "company_id", "user_id",
        string="Overtime Escalation Copy To", domain=[("share", "=", False)])

    # ------------------------------------------------------------------ calendar
    def _ribs_calendar(self):
        self.ensure_one()
        return self.ribs_ticket_calendar_id or self.resource_calendar_id

    def _ribs_create_global_off(self, day, name, auto_type):
        """Company-wide day off (applies to every working calendar of the company).
        Skips days already covered by another company-wide day off."""
        self.ensure_one()
        start, end = day_bounds_utc(day, self.tz)
        Leave = self.env["resource.calendar.leaves"].sudo()
        overlap = Leave.search([
            ("company_id", "=", self.id), ("resource_id", "=", False),
            ("date_from", "<=", end), ("date_to", ">=", start),
        ], limit=1)
        if overlap:
            return overlap
        return Leave.with_company(self).create({
            "name": name,
            "company_id": self.id,
            "calendar_id": False,
            "date_from": start,
            "date_to": end,
            "ribs_auto_type": auto_type,
        })

    @staticmethod
    def _ribs_first_saturday(year, month):
        first = date(year, month, 1)
        return first + relativedelta(days=(5 - first.weekday()) % 7)

    def _ribs_generate_first_saturdays(self, months=12):
        """Register the 1st Saturday of the current and next months as company days off
        (future dates only, past days are left untouched)."""
        for company in self.filtered("ribs_first_saturday_off"):
            today = today_in_tz(company.tz)
            for i in range(months + 1):
                month = today.replace(day=1) + relativedelta(months=i)
                sat = self._ribs_first_saturday(month.year, month.month)
                if sat >= today:
                    company._ribs_create_global_off(sat, "1st Saturday Off", "first_saturday")

    def _ribs_apply_month_first(self, day=None):
        """1st-of-month rule: company day off or one time off per employee."""
        for company in self:
            day = day or today_in_tz(company.tz)
            if company.ribs_month_first_mode == "company_off":
                company._ribs_create_global_off(day, "Monthly Off (1st of month)", "month_first")
            elif company.ribs_month_first_mode == "leave_type" and company.ribs_month_first_leave_type_id:
                company._ribs_create_month_first_leaves(day)

    def _ribs_create_month_first_leaves(self, day):
        self.ensure_one()
        Leave = self.env["hr.leave"].sudo().with_company(self).with_context(
            leave_skip_state_check=True, mail_create_nolog=True, tracking_disable=True)
        employees = self.env["hr.employee"].sudo().search([("company_id", "=", self.id), ("active", "=", True)])
        for employee in employees:
            exists = Leave.search_count([
                ("employee_id", "=", employee.id), ("request_date_from", "<=", day),
                ("request_date_to", ">=", day), ("state", "not in", ("cancel", "refuse")),
            ])
            if exists:
                continue
            try:
                with self.env.cr.savepoint():
                    leave = Leave.create({
                        "name": "Monthly Off (1st of month)",
                        "employee_id": employee.id,
                        "work_entry_type_id": self.ribs_month_first_leave_type_id.id,
                        "request_date_from": day,
                        "request_date_to": day,
                    })
                    if leave.state != "validate":
                        leave.action_approve(check_state=False)
                    if leave.state != "validate" and hasattr(leave, "action_validate"):
                        leave.action_validate()
            except Exception:
                _logger.exception("1st-of-month time off failed for %s", employee.name)

    # ------------------------------------------------------------------ crons
    @api.model
    def _ribs_align_phase3_crons(self):
        """Daily missing-timesheet report at 16:00 local time (admin's timezone)."""
        from datetime import datetime, time
        from zoneinfo import ZoneInfo

        from .common import to_naive_utc
        tz = ZoneInfo(self.env.ref("base.user_admin").tz or self.env.company.tz or "UTC")
        now = datetime.now(tz)
        day = now.date() if now.time() < time(16, 0) else now.date() + relativedelta(days=1)
        cron = self.env.ref("ribs_ticket_sla.ir_cron_ts_report", raise_if_not_found=False)
        if cron:
            cron.sudo().nextcall = to_naive_utc(datetime.combine(day, time(16, 0), tzinfo=tz))

    @api.model
    def _cron_ribs_month_start(self):
        """1st of every month 00:05: 1st-of-month rule + keep 12 months of 1st Saturdays."""
        for company in self.search([]):
            try:
                with self.env.cr.savepoint():
                    if today_in_tz(company.tz).day == 1:
                        company._ribs_apply_month_first()
                    company._ribs_generate_first_saturdays()
            except Exception:
                _logger.exception("Month start job failed for %s", company.name)

    @api.model
    def _cron_ribs_holiday_timesheet_sync(self):
        """Daily 01:00: make sure every employee has holiday timesheet lines for today's
        company days off (public holidays, 1st Saturday, monthly off)."""
        Leave = self.env["resource.calendar.leaves"].sudo()
        for company in self.search([]):
            if not (company.internal_project_id and company.leave_timesheet_task_id):
                continue
            start, end = day_bounds_utc(today_in_tz(company.tz), company.tz)
            leaves = Leave.search([
                ("company_id", "=", company.id), ("resource_id", "=", False),
                ("date_from", "<=", end), ("date_to", ">=", start),
            ])
            if not leaves:
                continue
            employees = self.env["hr.employee"].sudo().search([("company_id", "=", company.id), ("active", "=", True)])
            try:
                with self.env.cr.savepoint():
                    leaves._generate_public_time_off_timesheets(employees)
            except Exception:
                _logger.exception("Holiday timesheet sync failed for %s", company.name)


class ResourceCalendarLeaves(models.Model):
    _inherit = "resource.calendar.leaves"

    ribs_auto_type = fields.Selection([
        ("first_saturday", "1st Saturday Off"),
        ("month_first", "1st of Month Off"),
    ], string="Generated By Rule", readonly=True, copy=False)
