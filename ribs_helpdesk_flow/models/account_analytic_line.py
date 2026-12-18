from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

WORK_PHASES = [
    ("development", "Development"),
    ("rework", "Rework"),
    ("unit_test", "Unit Testing"),
    ("functional_test", "Functional Testing"),
    ("meeting", "Meeting"),
]
# fields of a timer line that only a Team Leader may change
TIMER_LOCKED_FIELDS = {"unit_amount", "date", "task_id", "project_id", "employee_id", "user_id",
                       "hd_work_phase", "hd_segment_start", "hd_segment_end",
                       "date_start", "date_end", "timer_duration", "using_timer"}
G_TL = "ribs_helpdesk_flow.group_hd_team_lead"


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    hd_work_phase = fields.Selection(WORK_PHASES, "Work Phase", index=True)
    hd_past_cycle = fields.Boolean(
        "Previous Cycle", help="Logged before a rework / reassignment: kept for history, "
        "not counted in the current development duration.")
    hd_segment_start = fields.Datetime("Segment Start")
    hd_segment_end = fields.Datetime("Segment End")
    hd_is_timer_line = fields.Boolean(
        "From Timer", compute="_compute_hd_is_timer_line", store=True,
        help="Logged by the Start / Pause / Complete buttons: hours, date and task are locked.")

    @api.depends("hd_segment_start")
    def _compute_hd_is_timer_line(self):
        for line in self:
            line.hd_is_timer_line = bool(line.hd_segment_start)

    # ------------------------------------------------------------------ manual time on work tasks
    @api.model
    def _hd_manual_phase(self, task):
        """Phase of time typed by hand on a work task, from its status and the user's role."""
        user = self.env.user
        state = task.hd_state
        if state in ("final", "cancel"):
            raise UserError(self.env._("Work task %s is closed: time can no longer be logged on it.", task.hd_ref))
        if state == "created":
            raise UserError(self.env._("Work task %s is not assigned yet: assign it before logging time.", task.hd_ref))
        if state == "testing" and task.hd_unit_tester_id == user:
            return "unit_test"
        if state == "functional" and task.hd_functional_tester_id == user:
            return "functional_test"
        return "rework" if task.hd_is_rework else "development"

    @api.model_create_multi
    def create(self, vals_list):
        Task = self.env["project.task"]
        for vals in vals_list:
            if vals.get("task_id") and not vals.get("hd_work_phase") and not self.env.su:
                task = Task.browse(vals["task_id"]).sudo()
                if task.hd_is_work_task:
                    vals["hd_work_phase"] = self._hd_manual_phase(task)
        lines = super().create(vals_list)
        lines._hd_check_ticket_project_rules()
        return lines

    def write(self, vals):
        self._hd_check_timer_lock(vals)
        res = super().write(vals)
        if {"project_id", "task_id", "hd_work_phase"} & set(vals):
            self._hd_check_ticket_project_rules()
        return res

    def unlink(self):
        self._hd_check_timer_lock()
        return super().unlink()

    def _hd_can_edit_timer_lines(self):
        # superuser jobs, Team Leaders, and manager decisions such as an overtime reduction
        return (self.env.su or self.env.context.get("ribs_skip_ts_limits")
                or self.env.user.has_group(G_TL)
                or self.env.user.has_group("hr_timesheet.group_hr_timesheet_approver"))

    def _hd_check_timer_lock(self, vals=None):
        """Timer lines are the measured work time: only a Team Leader / timesheet approver may change their
        hours / date / task or delete them. Description and history flags stay editable."""
        if vals is not None and not (TIMER_LOCKED_FIELDS & set(vals)):
            return
        if not self.filtered("hd_is_timer_line") or self._hd_can_edit_timer_lines():
            return
        raise AccessError(self.env._(
            "This time was recorded by the work task timer and cannot be changed or deleted. "
            "Ask your Team Leader / timesheet approver to correct it."))

    def _hd_check_ticket_project_rules(self):
        """Hours on a ticket project must be booked on a task (ticket / work task),
        except meetings. Leave / holiday lines and system jobs are exempt."""
        if self.env.su or self.env.context.get("ribs_skip_ts_limits"):
            return
        for line in self:
            if (line.project_id.is_ticket_project and not line.task_id and line.hd_work_phase != "meeting"
                    and not line.holiday_id and not line.global_leave_id):
                raise UserError(self.env._(
                    "On ticket project '%s' time must be logged on a ticket or work task "
                    "(or recorded as a Meeting).", line.project_id.name))

    @api.model
    def _hd_backfill_timer_times(self):
        """Upgrade step: show the timer segment in the Start / End Time columns
        (project_task_timer) for timer lines logged before they were filled.
        SQL on purpose: no recomputation of hours, no lock / approval side effects."""
        if "date_start" not in self._fields or "date_end" not in self._fields:
            return
        extra = ", using_timer = TRUE" if "using_timer" in self._fields else ""
        self.env.cr.execute(f"""
            UPDATE account_analytic_line
               SET date_start = hd_segment_start, date_end = hd_segment_end{extra}
             WHERE hd_segment_start IS NOT NULL AND hd_segment_end IS NOT NULL
               AND date_start IS NULL AND date_end IS NULL""")
        self.env["account.analytic.line"].invalidate_model(["date_start", "date_end"])

