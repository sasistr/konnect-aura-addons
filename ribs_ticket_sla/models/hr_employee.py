import logging
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from markupsafe import Markup

from odoo import api, fields, models

from .common import today_in_tz

_logger = logging.getLogger(__name__)


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    is_timesheet_locked = fields.Boolean("Timesheet Locked", readonly=True, copy=False, groups="hr.group_hr_user,hr_timesheet.group_hr_timesheet_user", tracking=True)
    timesheet_locked_since = fields.Datetime(readonly=True, copy=False, groups="hr.group_hr_user,hr_timesheet.group_hr_timesheet_user")
    last_timesheet_date = fields.Date("Last Timesheet Date", readonly=True, copy=False, groups="hr.group_hr_user,hr_timesheet.group_hr_timesheet_user")
    timesheet_missing_days = fields.Integer("Missing Working Days", readonly=True, copy=False, groups="hr.group_hr_user,hr_timesheet.group_hr_timesheet_user")
    unlock_grace_until = fields.Datetime("Unlocked Until", readonly=True, copy=False, groups="hr.group_hr_user,hr_timesheet.group_hr_timesheet_user")
    timesheet_lock_exempt = fields.Boolean(
        "Exempt from Timesheet Lock", copy=False, groups="hr.group_hr_user",
        help="Never lock this employee (e.g. directors, part-time staff without timesheets).")

    # ------------------------------------------------------------------ helpers
    def _ribs_tz(self):
        self.ensure_one()
        return self.resource_id.tz or self.tz or self.company_id.tz or "UTC"

    def _ribs_working_days(self, date_from, date_to):
        """Set of dates between date_from and date_to (inclusive) on which the employee
        is expected to work: calendar attendance minus company days off, public holidays
        and the employee's own approved time off."""
        self.ensure_one()
        if date_from > date_to:
            return set()
        calendar = self.resource_calendar_id or self.company_id.resource_calendar_id
        if not calendar:
            return set()
        tz = ZoneInfo(self._ribs_tz())
        start = datetime.combine(date_from, time.min, tzinfo=tz)
        end = datetime.combine(date_to, time.max, tzinfo=tz)
        resource = self.resource_id
        intervals = calendar.with_company(self.company_id)._work_intervals_batch(
            start, end, resources_per_tz=resource._get_resources_per_tz())[resource.id]
        return {s.astimezone(tz).date() for s, e, _m in intervals if (e - s).total_seconds() > 0}

    @api.model
    def _ribs_last_filled_dates(self, employees, min_hours):
        """{employee_id: last date with real (non holiday) timesheet hours >= min_hours}."""
        groups = self.env["account.analytic.line"].sudo()._read_group(
            [("employee_id", "in", employees.ids), ("project_id", "!=", False),
             ("holiday_id", "=", False), ("global_leave_id", "=", False)],
            ["employee_id", "date:day"], ["unit_amount:sum"])
        result = {}
        for employee, day, hours in groups:
            if (hours or 0) > 0 and (hours or 0) >= (min_hours or 0):
                day = day.date() if isinstance(day, datetime) else day
                if day > result.get(employee.id, day - timedelta(days=1)):
                    result[employee.id] = day
        return result

    def _ribs_notify(self, subject, body, extra_users=None):
        self.ensure_one()
        partners = (self.user_id | (extra_users or self.env["res.users"])).partner_id
        if partners:
            self.sudo().message_notify(partner_ids=partners.ids, subject=subject,
                                       body=Markup("<p>%s</p>") % body,
                                       subtype_xmlid="mail.mt_comment",
                                       email_layout_xmlid="mail.mail_notification_light")

    def _ribs_approver_users(self):
        self.ensure_one()
        users = self.parent_id.user_id | self.leave_manager_id
        return users.filtered(lambda u: u != self.user_id) or self.parent_id.user_id

    # ------------------------------------------------------------------ cron
    @api.model
    def _cron_ribs_timesheet_lock(self):
        """Daily 10:00: lock employees with N consecutive working days without timesheets."""
        now = fields.Datetime.now()
        Log = self.env["ribs.timesheet.lock.log"].sudo()
        for company in self.env["res.company"].search([("ribs_lock_enabled", "=", True)]):
            today = today_in_tz(company.tz)
            limit = max(company.ribs_lock_days or 3, 1)
            employees = self.sudo().search([
                ("company_id", "=", company.id), ("active", "=", True),
                ("user_id", "!=", False), ("timesheet_lock_exempt", "=", False),
            ])
            last_dates = self._ribs_last_filled_dates(employees, company.ribs_lock_min_hours)
            for employee in employees:
                try:
                    with self.env.cr.savepoint():
                        last = last_dates.get(employee.id)
                        start = last + timedelta(days=1) if last else company.ribs_lock_start_date or today
                        if company.ribs_lock_start_date:
                            start = max(start, company.ribs_lock_start_date)
                        missing = len(employee._ribs_working_days(start, today - timedelta(days=1)))
                        vals = {"last_timesheet_date": last or False, "timesheet_missing_days": missing}
                        in_grace = employee.unlock_grace_until and employee.unlock_grace_until > now
                        if missing >= limit and not employee.is_timesheet_locked and not in_grace:
                            vals.update(is_timesheet_locked=True, timesheet_locked_since=now, unlock_grace_until=False)
                            employee.write(vals)
                            Log.create({"employee_id": employee.id, "company_id": company.id,
                                        "missing_days": missing, "last_timesheet_date": last or False})
                            employee._ribs_notify(
                                self.env._("Timesheet locked"),
                                self.env._("Your timesheet is locked: %(n)s working days without timesheet entries. "
                                           "Use 'Request Unlock' and your Team Lead / Manager will review it.", n=missing),
                                extra_users=employee._ribs_approver_users())
                        else:
                            employee.write(vals)
                except Exception:
                    _logger.exception("Timesheet lock check failed for %s", employee.name)

    def _ribs_unlock(self, request=None):
        now = fields.Datetime.now()
        for employee in self.sudo():
            hours = employee.company_id.ribs_unlock_grace_hours or 24
            employee.write({
                "is_timesheet_locked": False,
                "timesheet_locked_since": False,
                "unlock_grace_until": now + timedelta(hours=hours),
            })
            self.env["ribs.timesheet.lock.log"].sudo().search(
                [("employee_id", "=", employee.id), ("state", "=", "locked")]).write(
                {"state": "unlocked", "unlock_date": now, "request_id": request.id if request else False})

    def action_ribs_unlock_now(self):
        """Manager shortcut on the employee form."""
        self._ribs_unlock()
        return True
