"""Phase 3 - timesheet compliance: reminders, missing-timesheet report, overtime control."""
import logging
from collections import defaultdict
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .common import today_in_tz

_logger = logging.getLogger(__name__)
LEAVE_LINE_DOMAIN = [("holiday_id", "=", False), ("global_leave_id", "=", False)]


def _fmt_h(hours):
    hours = hours or 0.0
    return f"{int(hours)}:{int(round((hours - int(hours)) * 60)):02d}"


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    ribs_rem_prev_date = fields.Date(copy=False, groups="hr.group_hr_user")
    ribs_rem_today_date = fields.Date(copy=False, groups="hr.group_hr_user")

    # ------------------------------------------------------------------ helpers
    def _ribs_expected_hours(self, date_from, date_to):
        """{date: expected working hours} from the employee's own calendar: company days
        off (Sundays, 1st Saturday, holidays) and approved leave give 0."""
        self.ensure_one()
        calendar = self.resource_calendar_id or self.company_id.resource_calendar_id
        result = defaultdict(float)
        if not calendar or date_from > date_to:
            return result
        tz = ZoneInfo(self._ribs_tz())
        start = datetime.combine(date_from, time.min, tzinfo=tz)
        end = datetime.combine(date_to, time.max, tzinfo=tz)
        resource = self.resource_id
        for s, e, _m in calendar.with_company(self.company_id)._work_intervals_batch(
                start, end, resources_per_tz=resource._get_resources_per_tz())[resource.id]:
            result[s.astimezone(tz).date()] += (e - s).total_seconds() / 3600
        return result

    @api.model
    def _ribs_logged_by_day(self, employees, date_from, date_to):
        """{(employee_id, date): hours} of real work (leave / holiday lines excluded)."""
        rows = self.env["account.analytic.line"].sudo()._read_group(
            [("employee_id", "in", employees.ids), ("project_id", "!=", False),
             ("date", ">=", date_from), ("date", "<=", date_to)] + LEAVE_LINE_DOMAIN,
            ["employee_id", "date:day"], ["unit_amount:sum"])
        out = {}
        for employee, day, hours in rows:
            day = day.date() if isinstance(day, datetime) else day
            out[(employee.id, day)] = hours or 0.0
        return out

    def _ribs_previous_working_day(self, today, max_back=10):
        self.ensure_one()
        expected = self._ribs_expected_hours(today - timedelta(days=max_back), today - timedelta(days=1))
        days = sorted(d for d, h in expected.items() if h > 0)
        return (days[-1], expected[days[-1]]) if days else (None, 0.0)

    @api.model
    def _ribs_compliance_employees(self, company):
        return self.sudo().search([
            ("company_id", "=", company.id), ("active", "=", True),
            ("user_id", "!=", False), ("timesheet_lock_exempt", "=", False),
        ])

    # ------------------------------------------------------------------ reminders
    @api.model
    def _cron_ribs_ts_reminders(self):
        """Hourly: from the morning hour remind about a short previous working day; from the
        evening hour remind about a short today. Each reminder at most once per day."""
        for company in self.env["res.company"].search([("ribs_ts_reminder_enabled", "=", True)]):
            tz = ZoneInfo(company.tz or "UTC")
            now = datetime.now(tz)
            hour = now.hour + now.minute / 60
            today = now.date()
            employees = self._ribs_compliance_employees(company)
            logged = self._ribs_logged_by_day(employees, today - timedelta(days=10), today)
            for emp in employees:
                try:
                    with self.env.cr.savepoint():
                        if hour >= company.ribs_ts_reminder_morning and emp.ribs_rem_prev_date != today:
                            day, expected = emp._ribs_previous_working_day(today)
                            got = logged.get((emp.id, day), 0.0) if day else 0.0
                            if day and got + 0.01 < expected:
                                emp._ribs_notify(
                                    self.env._("Timesheet incomplete for %s", day.strftime("%d %b %Y")),
                                    self.env._("You logged %(got)s h of %(exp)s h on %(day)s. Please complete it today.",
                                               got=_fmt_h(got), exp=_fmt_h(expected), day=day.strftime("%A %d %b")))
                            emp.ribs_rem_prev_date = today
                        if hour >= company.ribs_ts_reminder_evening and emp.ribs_rem_today_date != today:
                            expected = emp._ribs_expected_hours(today, today).get(today, 0.0)
                            got = logged.get((emp.id, today), 0.0)
                            if expected and got + 0.01 < expected:
                                emp._ribs_notify(
                                    self.env._("Timesheet for today: %s h logged", _fmt_h(got)),
                                    self.env._("You logged %(got)s h of %(exp)s h today. Please update your timesheet before you leave.",
                                               got=_fmt_h(got), exp=_fmt_h(expected)))
                            emp.ribs_rem_today_date = today
                except Exception:
                    _logger.exception("Timesheet reminder failed for %s", emp.name)

    # ------------------------------------------------------------------ manager report
    @api.model
    def _cron_ribs_ts_report(self):
        """Daily: employees whose previous working day is missing / short -> report to the
        configured users (all) and to each manager (their team)."""
        for company in self.env["res.company"].search([]):
            today = today_in_tz(company.tz)
            employees = self._ribs_compliance_employees(company)
            logged = self._ribs_logged_by_day(employees, today - timedelta(days=10), today)
            rows = []
            for emp in employees:
                day, expected = emp._ribs_previous_working_day(today)
                if not day:
                    continue
                got = logged.get((emp.id, day), 0.0)
                if got + 0.01 < expected:
                    rows.append((emp, day, got, expected))
            if not rows:
                continue
            by_manager = defaultdict(list)
            for row in rows:
                manager = row[0].parent_id.user_id
                if manager and manager != row[0].user_id:
                    by_manager[manager].append(row)
            recipients = {u: rows for u in company.ribs_ts_report_user_ids}
            for manager, team_rows in by_manager.items():
                recipients.setdefault(manager, team_rows)
            for user, user_rows in recipients.items():
                self._ribs_send_report(company, user, user_rows)

    @api.model
    def _ribs_send_report(self, company, user, rows):
        if not user.partner_id.email:
            return
        body = "".join(
            f"<tr><td style='padding:4px 10px'>{escape(emp.name)}</td><td style='padding:4px 10px'>{day:%a %d %b}</td>"
            f"<td style='padding:4px 10px;text-align:right'>{_fmt_h(got)}</td><td style='padding:4px 10px;text-align:right'>{_fmt_h(exp)}</td></tr>"
            for emp, day, got, exp in sorted(rows, key=lambda r: r[0].name))
        html = Markup(
            "<p>{intro}</p><table style='border-collapse:collapse' border='1'>"
            "<tr style='background:#f3f4f6'><th style='padding:4px 10px'>Employee</th><th style='padding:4px 10px'>Day</th>"
            "<th style='padding:4px 10px'>Logged</th><th style='padding:4px 10px'>Expected</th></tr>{body}</table>"
        ).format(intro=self.env._("Employees with missing or incomplete timesheets (%s):", company.name), body=Markup(body))
        self.env["mail.mail"].sudo().create({
            "subject": self.env._("Missing timesheets - %(n)s employee(s) - %(c)s", n=len(rows), c=company.name),
            "body_html": html, "email_to": user.partner_id.email_formatted, "auto_delete": True,
        })


class TimesheetOvertime(models.Model):
    """A day with more hours than allowed: employee may correct, else manager decides."""

    _name = "ribs.timesheet.overtime"
    _description = "Timesheet Overtime Correction"
    _inherit = ["mail.thread"]
    _order = "date desc, id desc"

    name = fields.Char(compute="_compute_name", store=True)
    employee_id = fields.Many2one("hr.employee", required=True, index=True, ondelete="cascade")
    employee_user_id = fields.Many2one(related="employee_id.user_id", store=True)
    company_id = fields.Many2one(related="employee_id.company_id", store=True)
    date = fields.Date(required=True, index=True)
    logged_hours = fields.Float("Logged Hours", readonly=True)
    threshold = fields.Float("Allowed Hours", readonly=True)
    excess_hours = fields.Float("Overtime", compute="_compute_excess", store=True)
    state = fields.Selection([
        ("warned", "Employee Warned"),
        ("pending", "Waiting Manager"),
        ("approved", "Approved (kept)"),
        ("reduced", "Reduced to Allowed"),
        ("resolved", "Corrected by Employee"),
    ], default="warned", required=True, tracking=True, index=True)
    deadline = fields.Datetime("Correct Before", readonly=True)
    approver_id = fields.Many2one("res.users", "Approver", compute="_compute_approver", store=True, readonly=False)
    decided_by_id = fields.Many2one("res.users", readonly=True)
    decided_date = fields.Datetime(readonly=True)
    line_ids = fields.Many2many("account.analytic.line", string="Timesheet Lines", readonly=True)
    can_decide = fields.Boolean(compute="_compute_can_decide")

    _employee_date_uniq = models.Constraint("UNIQUE(employee_id, date)", "One overtime record per employee and day.")

    @api.depends("employee_id", "date")
    def _compute_name(self):
        for rec in self:
            rec.name = f"{rec.employee_id.name or ''} - {rec.date or ''}"

    @api.depends("logged_hours", "threshold")
    def _compute_excess(self):
        for rec in self:
            rec.excess_hours = max(rec.logged_hours - rec.threshold, 0.0)

    @api.depends("employee_id")
    def _compute_approver(self):
        for rec in self:
            if not rec.approver_id:
                rec.approver_id = rec.employee_id.sudo()._ribs_approver_users()[:1]

    @api.depends_context("uid")
    def _compute_can_decide(self):
        user = self.env.user
        for rec in self:
            rec.can_decide = rec.state == "pending" and user != rec.employee_user_id and (
                user == rec.approver_id or user.has_group("hr_timesheet.group_hr_timesheet_approver")
                or user.has_group("ribs_ticket_sla.group_ticket_coordinator") or user.has_group("hr.group_hr_user"))

    def _check_decider(self):
        for rec in self:
            if not (self.env.su or rec.can_decide):
                raise AccessError(self.env._("Only the employee's manager / a timesheet approver can decide on overtime."))

    def _lines_of_day(self):
        self.ensure_one()
        return self.env["account.analytic.line"].sudo().search(
            [("employee_id", "=", self.employee_id.id), ("date", "=", self.date), ("project_id", "!=", False)]
            + LEAVE_LINE_DOMAIN)

    def action_approve(self):
        self._check_decider()
        for rec in self:
            rec.write({"state": "approved", "decided_by_id": self.env.uid, "decided_date": fields.Datetime.now()})
            rec.employee_id._ribs_notify(self.env._("Overtime approved"),
                                         self.env._("Your %(h)s h on %(d)s were approved.", h=_fmt_h(rec.logged_hours), d=rec.date))

    def action_reduce(self):
        """Scale the day's lines proportionally so they total the allowed hours."""
        self._check_decider()
        for rec in self:
            lines = rec._lines_of_day()
            total = sum(lines.mapped("unit_amount"))
            if total > rec.threshold > 0:
                factor = rec.threshold / total
                remaining = rec.threshold
                ordered = lines.sorted("id")
                for i, line in enumerate(ordered):
                    new = remaining if i == len(ordered) - 1 else round(line.unit_amount * factor, 4)
                    remaining -= new
                    line.with_context(ribs_skip_lock=True, ribs_skip_ts_limits=True).write({
                        "ribs_ot_original_hours": line.ribs_ot_original_hours or line.unit_amount,
                        "unit_amount": max(new, 0.0)})
            rec.write({"state": "reduced", "decided_by_id": self.env.uid, "decided_date": fields.Datetime.now()})
            rec.employee_id._ribs_notify(self.env._("Overtime not approved"),
                                         self.env._("Your timesheet of %(d)s was reduced to %(h)s h.", d=rec.date, h=_fmt_h(rec.threshold)))

    @api.model
    def _cron_ribs_overtime(self):
        """Every 30 min: detect days above the threshold (today and the last 3 days),
        warn the employee, escalate to the manager after the grace period."""
        now = fields.Datetime.now()
        Emp = self.env["hr.employee"]
        for company in self.env["res.company"].search([("ribs_ot_enabled", "=", True)]):
            today = today_in_tz(company.tz)
            employees = Emp._ribs_compliance_employees(company)
            logged = Emp._ribs_logged_by_day(employees, today - timedelta(days=3), today)
            existing = {(r.employee_id.id, r.date): r for r in self.sudo().search(
                [("employee_id", "in", employees.ids), ("date", ">=", today - timedelta(days=3))])}
            for (emp_id, day), hours in logged.items():
                rec = existing.get((emp_id, day))
                emp = Emp.sudo().browse(emp_id)
                try:
                    with self.env.cr.savepoint():
                        if hours > company.ribs_ot_threshold + 0.01:
                            if not rec:
                                rec = self.sudo().create({
                                    "employee_id": emp_id, "date": day, "logged_hours": hours,
                                    "threshold": company.ribs_ot_threshold,
                                    "deadline": now + timedelta(minutes=company.ribs_ot_grace_minutes or 0),
                                })
                                emp._ribs_notify(
                                    self.env._("Overtime on %s: please check", day),
                                    self.env._("You logged %(h)s h on %(d)s (allowed %(a)s h). Correct it within %(m)s minutes "
                                               "or it goes to your manager for approval.",
                                               h=_fmt_h(hours), d=day, a=_fmt_h(company.ribs_ot_threshold), m=company.ribs_ot_grace_minutes))
                            elif rec.state == "warned":
                                rec.logged_hours = hours
                                if rec.deadline and now >= rec.deadline:
                                    rec.write({"state": "pending",
                                               "line_ids": [fields.Command.set(rec._lines_of_day().ids)]})
                                    users = rec.approver_id | company.ribs_ot_notify_user_ids
                                    if users:
                                        rec.message_post(
                                            body=Markup("<p>%s</p>") % self.env._(
                                                "%(e)s logged %(h)s h on %(d)s (allowed %(a)s h). Approve or reduce.",
                                                e=emp.name, h=_fmt_h(hours), d=day, a=_fmt_h(rec.threshold)),
                                            partner_ids=users.partner_id.ids, subtype_xmlid="mail.mt_comment")
                        elif rec and rec.state in ("warned", "pending"):
                            rec.write({"state": "resolved", "logged_hours": hours})
                except Exception:
                    _logger.exception("Overtime check failed for employee %s", emp_id)


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    ribs_ot_original_hours = fields.Float("Hours Before Overtime Correction", readonly=True, copy=False)

    def _ribs_check_date_limits(self):
        """Employees may not log too far back or ahead (company settings).
        Leave / holiday lines, system jobs and timesheet approvers are exempt."""
        if self.env.su or self.env.context.get("ribs_skip_ts_limits"):
            return
        user = self.env.user
        if user.has_group("hr_timesheet.group_hr_timesheet_approver"):
            return
        for line in self:
            if not line.project_id or not line.date or line.holiday_id or line.global_leave_id:
                continue
            company = line.company_id or line.employee_id.company_id or self.env.company
            today = today_in_tz(company.tz)
            if company.ribs_ts_past_days and line.date < today - timedelta(days=company.ribs_ts_past_days):
                raise UserError(self.env._(
                    "You can log time at most %(n)s day(s) back (oldest allowed: %(d)s). Ask your manager for older days.",
                    n=company.ribs_ts_past_days, d=today - timedelta(days=company.ribs_ts_past_days)))
            if line.date > today + timedelta(days=company.ribs_ts_future_days or 0):
                raise UserError(self.env._("You cannot log time for a future date (%s).", line.date))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._ribs_check_date_limits()
        return lines

    def write(self, vals):
        if {"date", "unit_amount", "employee_id", "project_id", "task_id"} & set(vals):
            self._ribs_check_date_limits()
        res = super().write(vals)
        if "date" in vals:
            self._ribs_check_date_limits()
        return res
