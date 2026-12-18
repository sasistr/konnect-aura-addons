from odoo import api, fields, models
from odoo.exceptions import UserError

from .common import LOCK_MESSAGE


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    def _ribs_check_lock(self):
        """Locked employees cannot create / change / delete timesheets.
        Automatic holiday lines, superuser jobs and managers acting for others pass."""
        if self.env.su or self.env.context.get("ribs_skip_lock"):
            return
        now = fields.Datetime.now()
        is_approver = None
        for line in self:
            if not line.project_id or not line.employee_id or line.holiday_id or line.global_leave_id:
                continue
            employee = line.employee_id.sudo()
            if not employee.is_timesheet_locked:
                continue
            if employee.unlock_grace_until and employee.unlock_grace_until > now:
                continue
            if employee.user_id != self.env.user:
                if is_approver is None:
                    is_approver = (self.env.user.has_group("hr_timesheet.group_hr_timesheet_approver")
                                   or self.env.user.has_group("ribs_ticket_sla.group_ticket_coordinator"))
                if is_approver:
                    continue
            raise UserError(self.env._(LOCK_MESSAGE, days=employee.timesheet_missing_days or employee.company_id.ribs_lock_days))

    def _ribs_after_change(self, tasks):
        # system bookkeeping on the ticket: the person logging time on a work task may not
        # have access to the parent ticket itself
        tasks = tasks.sudo().exists()
        # hours on a work task (sub-task) also count for its parent ticket
        tickets = (tasks | tasks.parent_id).filtered("is_ticket")
        if tickets:
            tickets._ribs_mark_responded()
            tickets._ribs_check_estimate_breach()

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._ribs_check_lock()
        self._ribs_after_change(lines.task_id)
        return lines

    def write(self, vals):
        self._ribs_check_lock()
        tasks = self.task_id
        res = super().write(vals)
        if {"employee_id", "project_id", "task_id"} & set(vals):
            self._ribs_check_lock()
        if {"unit_amount", "task_id"} & set(vals):
            self._ribs_after_change(tasks | self.task_id)
        return res

    def unlink(self):
        self._ribs_check_lock()
        tasks = self.task_id
        res = super().unlink()
        self._ribs_after_change(tasks)
        return res
