import logging
from datetime import timedelta
from zoneinfo import ZoneInfo

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.ribs_ticket_sla.models.common import to_aware_utc, to_naive_utc

from .hd_config import HD_PHASE_KEYWORDS

_logger = logging.getLogger(__name__)

G_DEV = "ribs_helpdesk_flow.group_hd_developer"
G_SENIOR = "ribs_helpdesk_flow.group_hd_senior"
G_TL = "ribs_helpdesk_flow.group_hd_team_lead"
G_FUNC = "ribs_helpdesk_flow.group_hd_functional"
G_ADMIN = "ribs_helpdesk_flow.group_hd_admin"

HD_STATES = [
    ("created", "Un Assigned"),
    ("assigned", "Assigned"),
    ("in_dev", "In Development"),
    ("testing", "Unit Testing"),
    ("functional", "Functional Test Approval"),
    ("tested", "Functional Test Approved"),
    ("deployed", "Development Completed"),
    ("test_server", "Updated in Customer Test Server"),
    ("cus_accepted", "Customer Accepted (Test)"),
    ("cus_production", "Updated in Production"),
    ("final", "Closed"),
    ("cancel", "Cancelled"),
]
OPEN_STATES = ("created", "assigned", "in_dev", "testing", "functional", "tested", "deployed",
               "test_server", "cus_accepted", "cus_production")
CLOSED_STATES = ("final", "cancel")
# native project.task state that follows the work status
NATIVE_STATE = {"final": "1_done", "cancel": "1_canceled"}
# project stage phase that follows the work status
STATE_PHASE = {"created": "new", "assigned": "new", "final": "done", "cancel": "cancel"}  # others: progress
CUSTOMER_STATES = ("test_server", "cus_production")


class ProjectTask(models.Model):
    _inherit = "project.task"

    # ------------------------------------------------------------------ ticket level
    hd_request_stage_id = fields.Many2one("ribs.hd.request.stage", "Present Stage", tracking=True)
    hd_request_type_id = fields.Many2one(
        "ribs.hd.request.type", "Request Type", tracking=True,
        domain="[('stage_id', '=', hd_request_stage_id)]")
    hd_module_id = fields.Many2one(
        "ribs.hd.module", "Module", tracking=True,
        domain="['|', ('project_id', '=', False), ('project_id', '=', project_id)]")
    hd_work_task_ids = fields.One2many("project.task", "parent_id", "Work Tasks",
                                       domain=[("hd_is_work_task", "=", True)])
    hd_work_task_count = fields.Integer(compute="_compute_hd_work_task_count")

    # ------------------------------------------------------------------ work task
    hd_is_work_task = fields.Boolean("Work Task", index=True, copy=False)
    hd_ref = fields.Char("Task ID", readonly=True, copy=False, index=True)
    hd_state = fields.Selection(HD_STATES, "Work Status", default="created", tracking=True, index=True, copy=False)
    hd_activity_type_id = fields.Many2one(related="hd_request_type_id.activity_type_id", store=True, string="Activity Type")
    hd_is_testing = fields.Boolean(related="hd_activity_type_id.is_testing")
    hd_is_test_server = fields.Boolean(related="hd_activity_type_id.is_test_server")
    hd_is_production_server = fields.Boolean(related="hd_activity_type_id.is_production_server")

    hd_developer_id = fields.Many2one("res.users", "Developer", tracking=True, copy=False, index=True)
    hd_assigned_by_id = fields.Many2one("res.users", "Assigned By", readonly=True, copy=False)
    hd_expected_start = fields.Datetime("Expected Start", copy=False, tracking=True)
    hd_estimate_hours = fields.Float("Task Estimate (h)", copy=False, tracking=True)
    hd_due_date = fields.Datetime("Due Date", copy=False, tracking=True,
                                  help="Expected start + estimate on the developer's working calendar.")
    hd_dev_start = fields.Datetime("Development Start", copy=False, readonly=True)
    hd_dev_end = fields.Datetime("Development End", copy=False, readonly=True)
    hd_segment_start = fields.Datetime("Running Since", copy=False, readonly=True)
    hd_is_paused = fields.Boolean("Paused", copy=False, readonly=True)

    hd_unit_tester_id = fields.Many2one("res.users", "Unit Tester", copy=False, tracking=True)
    hd_functional_tester_id = fields.Many2one("res.users", "Functional Tester", copy=False, tracking=True)
    hd_test_url = fields.Char("Test Server URL", copy=False)
    hd_test_db = fields.Char("Test Database", copy=False)
    hd_test_login = fields.Char("Test Login", copy=False)
    hd_test_password = fields.Char("Test Password", copy=False, groups=G_DEV)
    hd_code_document = fields.Binary("Code Document", copy=False, attachment=True)
    hd_code_document_name = fields.Char(copy=False)
    hd_workflow_document = fields.Binary("Workflow Document", copy=False, attachment=True)
    hd_workflow_document_name = fields.Char(copy=False)
    hd_unit_estimate_hours = fields.Float("Unit Test Estimate (h)", copy=False)
    hd_unit_start = fields.Datetime("Unit Test Start", copy=False, readonly=True)
    hd_unit_test_ok = fields.Boolean("Unit Test Passed", copy=False, tracking=True)
    hd_unit_test_notes = fields.Html("Unit Test Notes", copy=False)

    hd_is_rework = fields.Boolean("Rework", copy=False, readonly=True)
    hd_rework_reason = fields.Text("Rework / Reassign Reason", copy=False, readonly=True)
    hd_rework_count = fields.Integer(compute="_compute_hd_counts", store=True)
    hd_cycle_ids = fields.One2many("ribs.hd.cycle", "task_id", "Development Cycles")
    hd_live_date = fields.Datetime("Pushed to Production", copy=False, readonly=True)

    hd_dev_hours = fields.Float("Development Hours", compute="_compute_hd_hours", store=True)
    hd_unit_test_hours = fields.Float("Unit Test Hours", compute="_compute_hd_hours", store=True)
    hd_duration_exceeded = fields.Boolean("Over Estimate", compute="_compute_hd_hours", store=True)

    # current-user helpers for the buttons
    hd_is_my_dev = fields.Boolean(compute="_compute_hd_me")
    hd_is_my_unit = fields.Boolean(compute="_compute_hd_me")
    hd_is_my_func = fields.Boolean(compute="_compute_hd_me")
    hd_can_lead = fields.Boolean(compute="_compute_hd_me")
    hd_is_admin = fields.Boolean(compute="_compute_hd_me",
                                 help="Helpdesk Administrators can do every step on behalf of the person in the role.")

    # ------------------------------------------------------------------ computes
    def _compute_hd_work_task_count(self):
        data = dict(self._read_group([("parent_id", "in", self.ids), ("hd_is_work_task", "=", True)],
                                     ["parent_id"], ["__count"]))
        for task in self:
            task.hd_work_task_count = data.get(task, 0)

    @api.depends("hd_cycle_ids.kind")
    def _compute_hd_counts(self):
        for task in self:
            task.hd_rework_count = len(task.hd_cycle_ids.filtered(lambda c: c.kind == "rework"))

    @api.depends("timesheet_ids.unit_amount", "timesheet_ids.hd_work_phase", "timesheet_ids.hd_past_cycle",
                 "hd_estimate_hours")
    def _compute_hd_hours(self):
        for task in self:
            current = task.timesheet_ids.filtered(lambda l: not l.hd_past_cycle)
            dev = sum(current.filtered(lambda l: l.hd_work_phase in ("development", "rework")).mapped("unit_amount"))
            unit = sum(current.filtered(lambda l: l.hd_work_phase == "unit_test").mapped("unit_amount"))
            task.hd_dev_hours = dev
            task.hd_unit_test_hours = unit
            task.hd_duration_exceeded = bool(task.hd_estimate_hours) and dev > task.hd_estimate_hours

    @api.depends_context("uid")
    def _compute_hd_me(self):
        user = self.env.user
        can_lead = user.has_group(G_TL)
        is_admin = user.has_group(G_ADMIN)
        for task in self:
            task.hd_is_admin = is_admin
            task.hd_is_my_dev = task.hd_developer_id == user
            task.hd_is_my_unit = task.hd_unit_tester_id == user
            task.hd_is_my_func = task.hd_functional_tester_id == user
            task.hd_can_lead = can_lead

    # ------------------------------------------------------------------ CRUD
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("hd_is_work_task") and not vals.get("hd_ref"):
                vals["hd_ref"] = self.env["ir.sequence"].next_by_code("ribs.hd.task") or "/"
        tasks = super().create(vals_list)
        work = tasks.filtered("hd_is_work_task")
        work._hd_show_in_project()
        work.parent_id.sudo()._hd_sync_customer_wait()  # new work: no longer only waiting for the customer
        return tasks

    def _hd_show_in_project(self):
        """Odoo hides sub-tasks from their project's task views when they share the
        parent's project. Work tasks are real project work: show them in the project."""
        hidden = self.filtered(lambda t: t.hd_is_work_task and not t.display_in_project)
        if hidden:
            hidden.sudo().write({"display_in_project": True})

    @api.model
    def _hd_show_work_tasks_in_project(self):
        """Upgrade step for existing work tasks: visible in their project, stage and Allocated
        Time following the work, customer-step people able to open them, and tickets whose
        customer was already told work started not told again."""
        work = self.sudo().search([("hd_is_work_task", "=", True)])
        work._hd_show_in_project()
        work._hd_sync_stage()
        work._hd_sync_allocated()
        work.filtered(lambda t: t.hd_state in CUSTOMER_STATES)._hd_open_for_acceptance()
        started = work.filtered(lambda t: t.hd_developer_id).parent_id.filtered(
            lambda t: not t.hd_customer_assigned_sent)
        if started:
            started.write({"hd_customer_assigned_sent": True})
        closed = work.filtered(lambda t: t.hd_state in CLOSED_STATES and t.hd_test_password)
        if closed:
            closed.write({"hd_test_password": False})
        work.parent_id._hd_sync_customer_wait()

    def write(self, vals):
        if vals.get("hd_state") in NATIVE_STATE and "state" not in vals:
            vals = dict(vals, state=NATIVE_STATE[vals["hd_state"]])
        res = super().write(vals)
        work = self.filtered("hd_is_work_task")
        if "hd_state" in vals and work:
            work._hd_sync_stage()
            if vals["hd_state"] in CUSTOMER_STATES:
                work._hd_open_for_acceptance()
            if vals["hd_state"] in CLOSED_STATES:
                # test server credentials are not kept once the work is finished
                work.sudo().write({"hd_test_password": False})
            # the actor (developer, tester) may not have write access on the ticket itself
            work.parent_id.sudo()._hd_check_close_ticket()
            work.parent_id.sudo()._hd_sync_customer_wait()
        if {"hd_estimate_hours", "hd_unit_estimate_hours"} & set(vals) and work:
            work._hd_sync_allocated()
        return res

    # ------------------------------------------------------------------ stage / allocated time
    def _hd_stage_for(self, phase):
        """Stage of the task's project for a phase: explicit Helpdesk Phase, else the stage
        name, else the stage position (first = new, folded = cancel, last open = done)."""
        self.ensure_one()
        stages = self.project_id.sudo().type_ids.sorted(lambda s: (s.sequence, s.id))
        if not stages:
            return stages
        explicit = stages.filtered(lambda s: s.hd_phase == phase)[:1]
        if explicit:
            return explicit
        free = stages.filtered(lambda s: not s.hd_phase)
        named = free.filtered(lambda s: any(k in (s.name or "").lower() for k in HD_PHASE_KEYWORDS[phase]))[:1]
        if named:
            return named
        open_stages = free.filtered(lambda s: not s.fold)
        if phase == "new":
            return free[:1]
        if phase == "progress":
            return open_stages[1:2] or open_stages[:1]
        if phase == "done":
            return open_stages[-1:]
        return free.filtered("fold")[:1] or open_stages[-1:]

    def _hd_sync_stage(self):
        """The Odoo stage (kanban column) follows the work status."""
        for task in self.filtered("hd_is_work_task"):
            stage = task._hd_stage_for(STATE_PHASE.get(task.hd_state, "progress"))
            if stage and task.stage_id != stage:
                # keep the native state: a stage change must not reopen a closed task
                super(ProjectTask, task.sudo()).write({"stage_id": stage.id, "state": task.state})

    def _hd_sync_allocated(self):
        """Allocated Time = development estimates of every cycle (first development, rework,
        reassignment) + the unit test estimate, so Odoo's progress compares with all logged time."""
        for task in self.filtered("hd_is_work_task"):
            cycles = task.sudo().hd_cycle_ids
            dev = sum(cycles.mapped("estimate_hours")) if cycles else task.hd_estimate_hours
            allocated = round(dev + task.hd_unit_estimate_hours, 4)
            if task.allocated_hours != allocated:
                super(ProjectTask, task.sudo()).write({"allocated_hours": allocated})

    def _hd_open_for_acceptance(self):
        """Customer test server / production: the ticket's Team Lead, Coordinator and the
        person who assigned the task record the customer's answer. Make them assignees so
        they can open the task (the database may only show tasks assigned to a user)."""
        for task in self:
            ticket = task.parent_id.sudo()
            users = (ticket.ticket_team_lead_id | ticket.ticket_coordinator_id | task.hd_assigned_by_id).filtered(
                lambda u: u.active and not u.share)
            missing = users - task.user_ids
            if missing:
                task.sudo().write({"user_ids": [fields.Command.link(u.id) for u in missing]})
                task.sudo().message_subscribe(partner_ids=missing.partner_id.ids)

    def _hd_sync_customer_wait(self):
        """Ticket SLA clock: paused while every open work task waits for the customer
        (customer test server / production), running again as soon as one does not."""
        for ticket in self.filtered(lambda t: t.is_ticket and t.state not in ("1_done", "1_canceled")):
            open_work = ticket.hd_work_task_ids.filtered(lambda w: w.hd_state not in CLOSED_STATES)
            if open_work and all(w.hd_state in CUSTOMER_STATES for w in open_work):
                ticket._ribs_sla_pause(self.env._("waiting for the customer to test / confirm %s",
                                                  ", ".join(open_work.mapped("hd_ref"))))
            elif ticket.sla_paused_since:
                ticket._ribs_sla_resume()

    def action_hd_reopen_ticket(self):
        self.ensure_one()
        if not (self.env.su or self.env.user.has_group(G_TL)
                or self.env.user.has_group("ribs_ticket_sla.group_ticket_coordinator")):
            raise AccessError(self.env._("Only a Team Leader / Coordinator can reopen a ticket."))
        if not self.is_ticket or self.state not in ("1_done", "1_canceled"):
            raise UserError(self.env._("Only a closed ticket can be reopened."))
        return {
            "type": "ir.actions.act_window", "name": self.env._("Reopen Ticket"),
            "res_model": "ribs.hd.reopen", "view_mode": "form", "target": "new",
            "context": {"default_ticket_id": self.id},
        }

    def _hd_check_close_ticket(self):
        """A ticket closes itself when every one of its work tasks is closed / cancelled
        (cancelled when all of them are cancelled)."""
        for ticket in self.filtered(lambda t: t.is_ticket and t.state not in ("1_done", "1_canceled")):
            work = ticket.hd_work_task_ids
            if work and all(w.hd_state in CLOSED_STATES for w in work):
                all_cancelled = all(w.hd_state == "cancel" for w in work)
                ticket.write({"state": "1_canceled" if all_cancelled else "1_done"})
                ticket.message_post(
                    body=self.env._("All work tasks are cancelled: ticket cancelled automatically.") if all_cancelled
                    else self.env._("All work tasks are closed: ticket closed automatically."),
                    subtype_xmlid="mail.mt_note")

    # ------------------------------------------------------------------ guards
    def _hd_require(self, states, who=None, group=None):
        """Check state and actor. who: 'dev' | 'unit' | 'func'; group: xmlid alternative."""
        user = self.env.user
        for task in self:
            if not task.hd_is_work_task:
                raise UserError(self.env._("This action is only available on work tasks."))
            if states and task.hd_state not in states:
                raise UserError(self.env._("'%(t)s' is in status '%(s)s': action not allowed.",
                                           t=task.hd_ref or task.name, s=dict(HD_STATES).get(task.hd_state)))
            if self.env.su:
                continue
            allowed = False
            if who == "dev":
                allowed = task.hd_developer_id == user
            elif who == "unit":
                allowed = task.hd_unit_tester_id == user
            elif who == "func":
                allowed = task.hd_functional_tester_id == user
            if group and user.has_group(group):
                allowed = True
            if (who or group) and not allowed and user.has_group(G_ADMIN):
                allowed = True
                holder = {"dev": task.hd_developer_id, "unit": task.hd_unit_tester_id,
                          "func": task.hd_functional_tester_id}.get(who)
                if holder:
                    task._hd_note(self.env._("%(admin)s acted on behalf of %(holder)s.",
                                             admin=user.name, holder=holder.name))
            if (who or group) and not allowed:
                role = {"dev": "the assigned developer", "unit": "the unit tester", "func": "the functional tester"}.get(who, "a Team Leader")
                raise AccessError(self.env._("Only %s can do this.", role))

    # ------------------------------------------------------------------ helpers
    def _hd_tz(self, user=None):
        user = user or self.env.user
        return ZoneInfo(user.tz or (self.company_id or self.env.company).tz or "UTC")

    def _hd_employee(self, user):
        self.ensure_one()
        company = self.company_id or self.env.company
        employee = user.employee_ids.filtered(lambda e: e.company_id == company)[:1] or user.employee_id
        if not employee:
            raise UserError(self.env._("%s has no employee record in %s: timesheets cannot be logged.",
                                       user.name, company.name))
        return employee

    def _hd_log_segment(self, start, end, phase, user=None):
        """Log a worked segment as a standard timesheet line (split at midnight)."""
        self.ensure_one()
        user = user or self.env.user
        if not start or not end or end <= start:
            return self.env["account.analytic.line"]
        employee = self._hd_employee(user)
        tz = self._hd_tz(user)
        lines = Line = self.env["account.analytic.line"]
        if user != self.env.user:
            # an administrator (or the auto-pause job) logs time for the role holder:
            # Odoo only lets timesheet approvers create lines for other employees
            Line = Line.sudo()
        cur = to_aware_utc(start)
        stop = to_aware_utc(end)
        label = dict(self.env["account.analytic.line"]._fields["hd_work_phase"].selection).get(phase, phase)
        # Start / End Time columns of the timesheet list (project_task_timer), when installed
        timer_cols = "date_start" in Line._fields and "date_end" in Line._fields
        while cur < stop:
            local = cur.astimezone(tz)
            next_midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            piece_end = min(stop, next_midnight.astimezone(cur.tzinfo))
            hours = (piece_end - cur).total_seconds() / 3600
            if hours > 0.0:
                # timer lines are system-generated: the "days back allowed" rule must not
                # block a pause / completion of a timer that ran for a long time
                vals = {
                    "name": f"{self.hd_ref or self.name} - {label}",
                    "task_id": self.id,
                    "project_id": self.project_id.id,
                    "employee_id": employee.id,
                    "user_id": user.id,
                    "date": local.date(),
                    "unit_amount": round(hours, 4),
                    "hd_work_phase": phase,
                    "hd_segment_start": to_naive_utc(cur),
                    "hd_segment_end": to_naive_utc(piece_end),
                }
                if timer_cols:
                    vals.update({"date_start": vals["hd_segment_start"], "date_end": vals["hd_segment_end"]})
                    if "using_timer" in Line._fields:
                        vals["using_timer"] = True
                    if "timer_duration" in Line._fields:
                        vals["timer_duration"] = round(hours * 60, 2)
                lines |= Line.with_context(ribs_skip_ts_limits=True).create(vals)
            cur = piece_end
        return lines

    def _hd_compute_due(self, developer, start, hours):
        """Due date = start + estimate on the developer's calendar (lunch, weekends,
        company holidays and the developer's leave respected)."""
        if not (developer and start and hours):
            return False
        company = self.company_id or self.env.company
        employee = developer.employee_ids.filtered(lambda e: e.company_id == company)[:1] or developer.employee_id
        calendar = employee.resource_calendar_id or company._ribs_calendar()
        if not calendar:
            return to_naive_utc(to_aware_utc(start) + timedelta(hours=hours))
        due = calendar.with_company(company).plan_hours(
            hours, to_aware_utc(start), compute_leaves=True, resource=employee.resource_id or None)
        return to_naive_utc(due) if due else False

    def _hd_notify(self, users, subject, body):
        """Odoo notification (+ email per user preference) to the given users."""
        self.ensure_one()
        partners = users.filtered(lambda u: u.active and not u.share).partner_id
        if not partners:
            return
        html = Markup("<p>%s</p><p>%s</p>") % (body, self._get_html_link(title=self.hd_ref or self.name))
        self.sudo().message_notify(partner_ids=partners.ids, subject=subject, body=html,
                            subtype_xmlid="mail.mt_comment", email_layout_xmlid="mail.mail_notification_light",
                            model_description="Task")

    def _hd_timer_user(self):
        """Whose time the timer measures: the developer, or the unit tester while testing."""
        self.ensure_one()
        return self.hd_unit_tester_id if self.hd_state == "testing" else self.hd_developer_id

    def _hd_timer_phase(self):
        self.ensure_one()
        if self.hd_state == "testing":
            return "unit_test"
        return "rework" if self.hd_is_rework else "development"

    def _hd_stop_timer(self, end=None):
        """Log the running segment for the role holder (also when an administrator presses
        the button) and stop the clock."""
        self.ensure_one()
        lines = self.env["account.analytic.line"]
        if self.hd_segment_start:
            lines = self._hd_log_segment(self.hd_segment_start, end or fields.Datetime.now(),
                                         self._hd_timer_phase(), user=self._hd_timer_user())
        return lines

    def _hd_check_no_other_timer(self, user=None):
        """One running timer per person: development and unit testing timers
        on other work tasks would log the same hours twice."""
        self.ensure_one()
        user = user or self._hd_timer_user() or self.env.user
        running = self.sudo().search([
            ("id", "!=", self.id), ("hd_is_work_task", "=", True), ("hd_segment_start", "!=", False),
            "|", "&", ("hd_state", "=", "in_dev"), ("hd_developer_id", "=", user.id),
            "&", ("hd_state", "=", "testing"), ("hd_unit_tester_id", "=", user.id),
        ], limit=1)
        if running:
            raise UserError(self.env._(
                "%(user)s's timer is already running on %(task)s. Pause it before starting another task.",
                user=user.name, task=running.hd_ref or running.name))

    def _hd_set(self, vals):
        """Save a workflow step. Called only after _hd_require() has checked state and role,
        so it runs with elevated rights: the database may only let users open tasks assigned
        to them (e.g. a Senior recording customer acceptance). The real user stays the author."""
        return self.sudo().write(vals)

    def _hd_note(self, text):
        self.sudo().message_post(body=Markup("<p>%s</p>") % text, subtype_xmlid="mail.mt_note")

    def _hd_open_cycle(self, kind="development", reason=False):
        self.ensure_one()
        cycle = self.env["ribs.hd.cycle"].sudo().create({
            "task_id": self.id, "sequence": len(self.sudo().hd_cycle_ids) + 1, "kind": kind, "reason": reason,
            "developer_id": self.hd_developer_id.id, "expected_start": self.hd_expected_start,
            "due_date": self.hd_due_date, "estimate_hours": self.hd_estimate_hours,
        })
        self._hd_sync_allocated()
        return cycle

    def _hd_current_cycle(self):
        self.ensure_one()
        cycles = self.sudo().hd_cycle_ids
        return cycles.sorted("sequence")[-1:] if cycles else self.env["ribs.hd.cycle"]

    def _hd_close_cycle(self):
        for task in self:
            cycle = task._hd_current_cycle()
            if cycle:
                cycle.sudo().write({
                    "actual_start": task.hd_dev_start, "actual_end": task.hd_dev_end or fields.Datetime.now(),
                    "dev_hours": task.hd_dev_hours, "unit_test_hours": task.hd_unit_test_hours,
                    "unit_tester_id": task.hd_unit_tester_id.id,
                    "functional_tester_id": task.hd_functional_tester_id.id,
                })

    def _hd_archive_cycle_hours(self):
        """Timesheets of the finished cycle stay for history but stop counting.
        sudo: testers / team leads only see their own timesheet lines."""
        self.sudo().timesheet_ids.filtered(lambda l: l.hd_work_phase and not l.hd_past_cycle).sudo().with_context(
            ribs_skip_lock=True).write({"hd_past_cycle": True})

    # ------------------------------------------------------------------ ticket actions
    def action_hd_open_create_task(self):
        self.ensure_one()
        if not self.is_ticket:
            raise UserError(self.env._("Work tasks are created from a ticket."))
        return {
            "type": "ir.actions.act_window", "name": self.env._("Create Work Task"),
            "res_model": "ribs.hd.create.task", "view_mode": "form", "target": "new",
            "context": {"default_ticket_id": self.id},
        }

    def action_hd_view_work_tasks(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("ribs_helpdesk_flow.action_hd_work_tasks")
        action["domain"] = [("parent_id", "=", self.id), ("hd_is_work_task", "=", True)]
        action["context"] = {"default_parent_id": self.id}
        return action

    def action_hd_close_ticket(self):
        if not (self.env.su or self.env.user.has_group(G_TL)):
            raise AccessError(self.env._("Only a Team Leader can close a ticket."))
        for ticket in self:
            open_work = ticket.hd_work_task_ids.filtered(lambda w: w.hd_state not in ("final", "cancel"))
            if open_work:
                raise UserError(self.env._("Close all work tasks first: %s", ", ".join(open_work.mapped("hd_ref"))))
            ticket.write({"state": "1_done"})

    # ------------------------------------------------------------------ assign
    def _hd_wizard(self, mode):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": {"assign": self.env._("Assign Task"), "reassign": self.env._("Assign Another Employee"),
                     "rework_start": self.env._("Start Rework"), "testers": self.env._("Testers & Test Server"),
                     "rework": self.env._("Rework Required")}[mode],
            "res_model": "ribs.hd.rework" if mode == "rework" else
                         "ribs.hd.testers" if mode == "testers" else "ribs.hd.assign",
            "view_mode": "form", "target": "new",
            "context": {"default_task_id": self.id, "default_mode": mode},
        }

    def action_hd_assign(self):
        self._hd_require(("created",), group=G_TL)
        if not self.hd_request_type_id:
            raise UserError(self.env._("Set the Request Type (activity) first."))
        return self._hd_wizard("assign")

    def action_hd_reassign(self):
        self._hd_require(("assigned", "in_dev"), group=G_TL)
        if self.hd_state == "in_dev" and not self.hd_is_paused:
            raise UserError(self.env._("Pause the development before assigning another employee."))
        return self._hd_wizard("reassign")

    # ------------------------------------------------------------------ development timer
    def action_hd_start(self):
        self._hd_require(("assigned",), who="dev")
        if self.hd_is_rework and not self.hd_estimate_hours:
            return self._hd_wizard("rework_start")
        self._hd_check_no_other_timer()
        now = fields.Datetime.now()
        self._hd_set({"hd_state": "in_dev", "hd_dev_start": self.hd_dev_start or now,
                    "hd_segment_start": now, "hd_is_paused": False})
        self._hd_note(self.env._("Development started."))
        return True

    def action_hd_pause(self):
        self._hd_require(("in_dev",), who="dev")
        if self.hd_is_paused:
            raise UserError(self.env._("Already paused."))
        now = fields.Datetime.now()
        self._hd_stop_timer(now)
        self._hd_set({"hd_is_paused": True, "hd_segment_start": False})
        return True

    def action_hd_resume(self):
        self._hd_require(("in_dev",), who="dev")
        if not self.hd_is_paused:
            raise UserError(self.env._("The timer is already running."))
        self._hd_check_no_other_timer()
        self._hd_set({"hd_is_paused": False, "hd_segment_start": fields.Datetime.now()})
        return True

    def action_hd_complete(self):
        self._hd_require(("in_dev",), who="dev")
        if self.hd_is_paused:
            raise UserError(self.env._("Resume the task before completing it."))
        if self.hd_is_testing:
            return self._hd_wizard("testers")
        self._hd_finish_development()
        self._hd_set({"hd_state": "deployed"})
        self._hd_note(self.env._("Development completed (no testing for this activity)."))
        return True

    def _hd_finish_development(self):
        self.ensure_one()
        now = fields.Datetime.now()
        self._hd_stop_timer(now)
        self._hd_set({"hd_dev_end": now, "hd_segment_start": False, "hd_is_paused": False})
        self._hd_close_cycle()

    # ------------------------------------------------------------------ unit testing
    def action_hd_unit_start(self):
        self._hd_require(("testing",), who="unit")
        if not self.hd_unit_estimate_hours:
            raise UserError(self.env._("Enter the Unit Test Estimate (hours) first."))
        if self.hd_segment_start:
            raise UserError(self.env._("The unit test timer is already running."))
        self._hd_check_no_other_timer()
        self._hd_set({"hd_unit_start": self.hd_unit_start or fields.Datetime.now(),
                    "hd_segment_start": fields.Datetime.now(), "hd_is_paused": False})
        return True

    def action_hd_unit_pause(self):
        self._hd_require(("testing",), who="unit")
        self._hd_stop_timer()
        self._hd_set({"hd_is_paused": True, "hd_segment_start": False})
        return True

    def action_hd_unit_resume(self):
        self._hd_require(("testing",), who="unit")
        if self.hd_segment_start:
            raise UserError(self.env._("The unit test timer is already running."))
        self._hd_check_no_other_timer()
        self._hd_set({"hd_is_paused": False, "hd_segment_start": fields.Datetime.now()})
        return True

    def action_hd_unit_complete(self):
        self._hd_require(("testing",), who="unit")
        if not self.hd_unit_start:
            raise UserError(self.env._("Start the unit test first."))
        if not self.hd_unit_test_ok:
            raise UserError(self.env._("You cannot move to functional test because the unit test did not pass. "
                                       "Tick 'Unit Test Passed' or send the task to rework."))
        self._hd_stop_timer()
        self._hd_set({"hd_state": "functional", "hd_segment_start": False, "hd_is_paused": False})
        self._hd_close_cycle()
        self._hd_notify(self.hd_functional_tester_id,
                        self.env._("Please approve functional testing: %s", self.hd_ref),
                        self.env._("Unit testing passed. Please perform and approve the functional test "
                                   "(test server details are on the task)."))
        return True

    def action_hd_unit_rework(self):
        self._hd_require(("testing",), who="unit")
        return self._hd_wizard("rework")

    # ------------------------------------------------------------------ functional approval
    def action_hd_func_approve(self):
        self._hd_require(("functional",), who="func")
        self._hd_set({"hd_state": "tested"})
        self._hd_notify(self.hd_developer_id, self.env._("Push code to live server: %s", self.hd_ref),
                        self.env._("Functional testing approved. Please deploy the change."))
        return True

    def action_hd_func_reject(self):
        self._hd_require(("functional",), who="func")
        return self._hd_wizard("rework")

    # ------------------------------------------------------------------ servers & customer
    def _hd_require_dev_or_lead(self, states):
        self._hd_require(states, who="dev", group=G_TL)

    def action_hd_test_server(self):
        self._hd_require_dev_or_lead(("deployed", "tested"))
        if not self.hd_is_test_server:
            raise UserError(self.env._("This activity has no customer test server step."))
        self._hd_set({"hd_state": "test_server"})
        self._hd_note(self.env._("Updated in the customer test server."))
        return True

    def action_hd_production(self):
        self._hd_require_dev_or_lead(("deployed", "tested", "cus_accepted"))
        if not self.hd_is_production_server:
            raise UserError(self.env._("This activity has no production server step."))
        if self.hd_is_test_server and self.hd_state != "cus_accepted":
            raise UserError(self.env._("Update the customer test server and get the customer's acceptance "
                                       "before updating production."))
        self._hd_set({"hd_state": "cus_production", "hd_live_date": fields.Datetime.now()})
        self._hd_note(self.env._("Updated in the production (live) server."))
        return True

    def action_hd_customer_accept(self):
        self._hd_require(("test_server", "cus_production"), group=G_SENIOR)
        if self.hd_state == "test_server" and self.hd_is_production_server:
            self._hd_set({"hd_state": "cus_accepted"})
            self._hd_note(self.env._("Customer accepted the change on the test server."))
        else:
            self._hd_set({"hd_state": "final"})
            self._hd_note(self.env._("Customer accepted: task closed."))
        return True

    def action_hd_customer_reject(self):
        self._hd_require(("test_server", "cus_production"), group=G_SENIOR)
        return self._hd_wizard("rework")

    def action_hd_close(self):
        """Close when no further server / customer step applies."""
        self._hd_require(("deployed", "tested", "cus_accepted"), who="dev", group=G_TL)
        if self.hd_state in ("deployed", "tested") and (self.hd_is_test_server or self.hd_is_production_server):
            raise UserError(self.env._("Update the test / production server first."))
        if self.hd_state == "cus_accepted" and self.hd_is_production_server:
            raise UserError(self.env._("Update the production server first."))
        self._hd_set({"hd_state": "final"})
        self._hd_note(self.env._("Task closed."))
        return True

    def action_hd_cancel(self):
        self._hd_require(OPEN_STATES, group=G_TL)
        if self.hd_segment_start:
            raise UserError(self.env._("Pause the running timer first."))
        self._hd_set({"hd_state": "cancel"})
        return True
