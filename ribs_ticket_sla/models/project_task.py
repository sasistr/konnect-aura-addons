import logging
from zoneinfo import ZoneInfo

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import AccessError

from .common import (DONE_STATES, SLA_STATUS, TICKET_CATEGORIES, TICKET_PRIORITIES, fmt_dt,
                     to_aware_utc, to_naive_utc)

_logger = logging.getLogger(__name__)
COORDINATOR_GROUP = "ribs_ticket_sla.group_ticket_coordinator"


class ProjectTask(models.Model):
    _inherit = "project.task"

    is_ticket = fields.Boolean(
        compute="_compute_is_ticket", store=True, readonly=False, index=True,
        help="Set automatically for tasks of ticket projects.")
    ticket_ref = fields.Char("Ticket ID", readonly=True, copy=False, index=True)
    ticket_category = fields.Selection(TICKET_CATEGORIES, "Category", tracking=True)
    ticket_priority = fields.Selection(TICKET_PRIORITIES, "Ticket Priority", default="medium", tracking=True)
    ticket_intake_id = fields.Many2one("ribs.ticket.intake", "Source Email", readonly=True, copy=False)
    ticket_team_lead_id = fields.Many2one(
        "res.users", "Team Lead", compute="_compute_ticket_people", store=True, readonly=False,
        domain=[("share", "=", False)])
    ticket_coordinator_id = fields.Many2one(
        "res.users", "Coordinator", compute="_compute_ticket_people", store=True, readonly=False,
        domain=[("share", "=", False)])
    is_ticket_manager = fields.Boolean(compute="_compute_is_ticket_manager")

    # estimate
    ticket_estimated_hours = fields.Float("Estimated Hours", tracking=True, copy=False)
    is_estimate_breached = fields.Boolean(
        "Estimate Breached", compute="_compute_estimate_breach", store=True, index=True)
    overrun_hours = fields.Float("Overrun Hours", compute="_compute_estimate_breach", store=True)
    estimate_breach_notified = fields.Boolean(copy=False)

    # SLA
    sla_policy_id = fields.Many2one(
        "ribs.ticket.sla.policy", "SLA Policy", compute="_compute_sla_policy", store=True, readonly=False)
    sla_start_dt = fields.Datetime("SLA Start", copy=False)
    sla_response_deadline = fields.Datetime(
        "Response Deadline", compute="_compute_sla_deadlines", store=True, copy=False)
    sla_deadline = fields.Datetime("SLA Deadline", compute="_compute_sla_deadlines", store=True, copy=False)
    sla_response_dt = fields.Datetime("First Response", copy=False, readonly=True)
    sla_response_breached = fields.Boolean("Response SLA Breached", copy=False, readonly=True)
    sla_done_dt = fields.Datetime("Resolved On", copy=False, readonly=True)
    sla_status = fields.Selection(SLA_STATUS, "SLA Status", default="on_track", copy=False, readonly=True,
                                  index=True, tracking=True)
    sla_elapsed_pct = fields.Float("SLA Time Used (%)", copy=False, readonly=True)
    sla_warning_sent = fields.Boolean(copy=False)
    sla_breach_sent = fields.Boolean(copy=False)
    sla_paused_since = fields.Datetime(
        "SLA Paused Since", copy=False, readonly=True,
        help="The SLA clock stops while the ticket waits for the customer (e.g. testing on their server).")
    sla_paused_hours = fields.Float(
        "SLA Paused (working hours)", copy=False, readonly=True,
        help="Working hours spent waiting for the customer; added to the SLA deadline.")
    reassign_log_ids = fields.One2many("ribs.ticket.reassign.log", "task_id", "Reassignments")

    # ------------------------------------------------------------------ computes
    @api.depends("project_id.is_ticket_project", "parent_id")
    def _compute_is_ticket(self):
        for task in self:
            if task.parent_id:
                task.is_ticket = False  # sub-tasks (work tasks) are not tickets themselves
            elif task.project_id.is_ticket_project:
                task.is_ticket = True
            elif not task.is_ticket:
                task.is_ticket = False

    @api.depends("project_id")
    def _compute_ticket_people(self):
        for task in self:
            if not task.ticket_team_lead_id:
                task.ticket_team_lead_id = task.project_id.ticket_team_lead_id
            if not task.ticket_coordinator_id:
                task.ticket_coordinator_id = task.project_id.ticket_coordinator_id

    @api.depends_context("uid")
    def _compute_is_ticket_manager(self):
        value = self.env.user.has_group(COORDINATOR_GROUP)
        for task in self:
            task.is_ticket_manager = value

    @api.depends("effective_hours", "subtask_effective_hours", "ticket_estimated_hours")
    def _compute_estimate_breach(self):
        for task in self:
            # a ticket's work happens on its work tasks (sub-tasks): count both
            over = task.effective_hours + task.subtask_effective_hours - task.ticket_estimated_hours
            task.is_estimate_breached = bool(task.ticket_estimated_hours) and over > 0
            task.overrun_hours = over if task.is_estimate_breached else 0.0

    @api.depends("ticket_category", "ticket_priority", "company_id")
    def _compute_sla_policy(self):
        Policy = self.env["ribs.ticket.sla.policy"]
        for task in self:
            task.sla_policy_id = Policy._find(task.ticket_category, task.ticket_priority, task.company_id or self.env.company)

    def _ribs_calendar(self):
        self.ensure_one()
        company = self.company_id or self.env.company
        return company._ribs_calendar().with_company(company)

    @api.depends("sla_policy_id", "sla_policy_id.response_hours", "sla_policy_id.resolution_hours", "sla_start_dt",
                 "sla_paused_hours")
    def _compute_sla_deadlines(self):
        for task in self:
            task.sla_response_deadline = task.sla_deadline = False
            if not (task.is_ticket and task.sla_policy_id and task.sla_start_dt):
                continue
            calendar = task._ribs_calendar()
            if not calendar:
                continue
            start = to_aware_utc(task.sla_start_dt)
            policy = task.sla_policy_id
            try:
                if policy.response_hours:
                    task.sla_response_deadline = to_naive_utc(calendar.plan_hours(policy.response_hours, start, compute_leaves=True)) or False
                # time spent waiting for the customer does not count against the SLA
                task.sla_deadline = to_naive_utc(calendar.plan_hours(
                    policy.resolution_hours + (task.sla_paused_hours or 0.0), start, compute_leaves=True)) or False
            except Exception:
                _logger.exception("SLA deadline computation failed for task %s", task.id)

    # ------------------------------------------------------------------ CRUD
    @api.model_create_multi
    def create(self, vals_list):
        now = fields.Datetime.now()
        for vals in vals_list:
            if vals.get("parent_id"):
                # sub-tasks (work tasks) are never tickets, even when created from a
                # screen whose context carries default_is_ticket
                vals["is_ticket"] = False
            if "ticket_estimated_hours" in vals and vals["ticket_estimated_hours"]:
                self._ribs_check_estimate_rights()
                vals.setdefault("allocated_hours", vals["ticket_estimated_hours"])
        tasks = super().create(vals_list)
        for task in tasks.filtered("is_ticket"):
            vals = {}
            if not task.ticket_ref:
                vals["ticket_ref"] = self.env["ir.sequence"].with_company(task.company_id).next_by_code("ribs.ticket") or "/"
            if not task.sla_start_dt:
                vals["sla_start_dt"] = task.create_date or now
            if vals:
                task.write(vals)
        tickets = tasks.filtered("is_ticket")
        tickets._ribs_update_sla()
        for task in tickets.filtered("user_ids"):
            task._ribs_notify_assignment(task.user_ids)
        return tasks

    def write(self, vals):
        if "ticket_estimated_hours" in vals and any(t.is_ticket for t in self):
            self._ribs_check_estimate_rights()
            vals = dict(vals, allocated_hours=vals["ticket_estimated_hours"])
        old_users = {t.id: t.user_ids for t in self} if "user_ids" in vals else {}
        old_stage = {t.id: t.stage_id for t in self} if "stage_id" in vals else {}
        res = super().write(vals)
        tickets = self.filtered("is_ticket")
        if not tickets:
            return res
        # ticket reference / SLA start for tasks that just became tickets
        for task in tickets:
            fix = {}
            if not task.ticket_ref:
                fix["ticket_ref"] = self.env["ir.sequence"].with_company(task.company_id).next_by_code("ribs.ticket") or "/"
            if not task.sla_start_dt:
                fix["sla_start_dt"] = fields.Datetime.now()
            if fix:
                super(ProjectTask, task).write(fix)
        now = fields.Datetime.now()
        if "stage_id" in vals:
            moved = tickets.filtered(lambda t: not t.sla_response_dt and old_stage.get(t.id) != t.stage_id)
            if moved:
                super(ProjectTask, moved).write({"sla_response_dt": now})
        if "state" in vals or "stage_id" in vals:
            done = tickets.filtered(lambda t: t.state in DONE_STATES and not t.sla_done_dt)
            done.filtered("sla_paused_since")._ribs_sla_resume()
            if done:
                super(ProjectTask, done).write({"sla_done_dt": now})
                super(ProjectTask, done.filtered(lambda t: not t.sla_response_dt)).write({"sla_response_dt": now})
            reopened = tickets.filtered(lambda t: t.state not in DONE_STATES and t.sla_done_dt)
            if reopened:
                super(ProjectTask, reopened).write({"sla_done_dt": False})
        if {"state", "stage_id", "sla_start_dt", "ticket_category", "ticket_priority", "sla_policy_id"} & set(vals):
            tickets._ribs_update_sla()
        if "ticket_estimated_hours" in vals:
            tickets._ribs_check_estimate_breach()
        if old_users:
            for task in tickets:
                new = task.user_ids - old_users.get(task.id, self.env["res.users"])
                if new:
                    task._ribs_notify_assignment(new)
        return res

    def _ribs_check_estimate_rights(self):
        if not (self.env.su or self.env.user.has_group(COORDINATOR_GROUP)):
            raise AccessError(self.env._("Only a Ticket Coordinator / Team Lead can set the Estimated Hours of a ticket."))

    # ------------------------------------------------------------------ SLA
    def _ribs_update_sla(self, now=None):
        """Recompute SLA status (working-calendar aware) and send escalations once per level."""
        now = now or fields.Datetime.now()
        for task in self.filtered(lambda t: t.is_ticket and t.sla_deadline):
            vals = {}
            calendar = task._ribs_calendar()
            if task.state in DONE_STATES:
                end = task.sla_done_dt or now
                vals["sla_status"] = "met" if end <= task.sla_deadline else "breached"
            else:
                total = task.sla_policy_id.resolution_hours or 0.0
                end = task.sla_paused_since or now
                elapsed = max(task._ribs_work_hours(task.sla_start_dt, end) - (task.sla_paused_hours or 0.0), 0.0)
                pct = (elapsed / total * 100.0) if total else 0.0
                warn = (task.company_id or self.env.company).ribs_sla_warning_pct or 75.0
                vals["sla_elapsed_pct"] = round(min(pct, 999.0), 1)
                if task.sla_paused_since:
                    vals["sla_status"] = "paused"
                elif now > task.sla_deadline:
                    vals["sla_status"] = "breached"
                elif pct >= warn:
                    vals["sla_status"] = "at_risk"
                else:
                    vals["sla_status"] = "on_track"
            if task.sla_response_deadline and not task.sla_response_breached:
                responded = task.sla_response_dt or (now if task.state in DONE_STATES else False)
                if (responded and responded > task.sla_response_deadline) or (not responded and now > task.sla_response_deadline):
                    vals["sla_response_breached"] = True
            changed = {k: v for k, v in vals.items() if task[k] != v}
            if changed:
                super(ProjectTask, task).write(changed)
            if task.state not in DONE_STATES:
                if task.sla_status == "breached" and not task.sla_breach_sent:
                    task._ribs_escalate("breached")
                    super(ProjectTask, task).write({"sla_breach_sent": True, "sla_warning_sent": True})
                elif task.sla_status == "at_risk" and not task.sla_warning_sent:
                    task._ribs_escalate("at_risk")
                    super(ProjectTask, task).write({"sla_warning_sent": True})

    def _ribs_work_hours(self, start, end):
        """Working hours between two naive UTC datetimes on the ticket's SLA calendar."""
        self.ensure_one()
        calendar = self._ribs_calendar()
        if not (calendar and start and end and end > start):
            return 0.0
        try:
            # attendances are read in the timezone of the given datetimes:
            # pass them in the company timezone (9:30-18:30 local, not UTC)
            tz = ZoneInfo((self.company_id or self.env.company).tz or "UTC")
            return calendar.get_work_hours_count(
                to_aware_utc(start).astimezone(tz), to_aware_utc(end).astimezone(tz), compute_leaves=True)
        except Exception:
            _logger.exception("SLA working hours computation failed for task %s", self.id)
            return 0.0

    def _ribs_sla_pause(self, reason=None):
        """Stop the SLA clock (ticket waiting for the customer)."""
        todo = self.filtered(lambda t: t.is_ticket and not t.sla_paused_since and t.state not in DONE_STATES)
        if not todo:
            return
        super(ProjectTask, todo).write({"sla_paused_since": fields.Datetime.now()})
        for task in todo:
            task.message_post(body=self.env._("SLA paused: %s", reason or self.env._("waiting for the customer")),
                              subtype_xmlid="mail.mt_note")
        todo._ribs_update_sla()

    def _ribs_sla_resume(self):
        """Restart the SLA clock: the waiting time (working hours) extends the deadline."""
        now = fields.Datetime.now()
        for task in self.filtered("sla_paused_since"):
            waited = task._ribs_work_hours(task.sla_paused_since, now)
            super(ProjectTask, task).write({
                "sla_paused_since": False,
                "sla_paused_hours": (task.sla_paused_hours or 0.0) + waited,
            })
            task.message_post(body=self.env._("SLA resumed: %(h).2f working hour(s) of waiting added to the deadline.",
                                              h=waited), subtype_xmlid="mail.mt_note")
            if task.state not in DONE_STATES:
                task._ribs_update_sla()

    @api.model
    def _cron_ribs_sla_monitor(self):
        tickets = self.search([("is_ticket", "=", True), ("sla_deadline", "!=", False), ("state", "not in", DONE_STATES)])
        for task in tickets:
            try:
                with self.env.cr.savepoint():
                    task._ribs_update_sla()
            except Exception:
                _logger.exception("SLA monitor failed for task %s", task.id)

    def _ribs_mark_responded(self):
        todo = self.filtered(lambda t: t.is_ticket and not t.sla_response_dt)
        if todo:
            super(ProjectTask, todo).write({"sla_response_dt": fields.Datetime.now()})

    # ------------------------------------------------------------------ estimate
    def _ribs_check_estimate_breach(self):
        for task in self.filtered("is_ticket"):
            if task.is_estimate_breached and not task.estimate_breach_notified:
                task._ribs_escalate("estimate")
                super(ProjectTask, task).write({"estimate_breach_notified": True})
            elif not task.is_estimate_breached and task.estimate_breach_notified:
                super(ProjectTask, task).write({"estimate_breach_notified": False})

    # ------------------------------------------------------------------ notifications
    def _ribs_summary_html(self, partner=None):
        self.ensure_one()
        cats, prios = dict(TICKET_CATEGORIES), dict(TICKET_PRIORITIES)
        rows = [
            ("Ticket ID", self.ticket_ref or ""),
            ("Title", self.name),
            ("Customer", self.partner_id.display_name or ""),
            ("Category", cats.get(self.ticket_category, "")),
            ("Priority", prios.get(self.ticket_priority, "")),
            ("Estimated Hours", f"{self.ticket_estimated_hours:.2f}"),
            ("Logged Hours", f"{self.effective_hours:.2f}"),
            ("SLA Deadline", fmt_dt(self.env, self.sla_deadline, partner)),
            ("SLA Status", dict(SLA_STATUS).get(self.sla_status, "")),
            ("Assigned To", ", ".join(self.user_ids.mapped("name"))),
        ]
        body = "".join(
            f"<tr><td style='padding:2px 12px 2px 0;color:#6b7280'>{escape(k)}</td><td><b>{escape(v)}</b></td></tr>"
            for k, v in rows)
        return Markup(f"<table>{body}</table>")

    def _ribs_send(self, users, subject, intro):
        """Odoo notification (inbox or email, per user preference) + an email for inbox users."""
        self.ensure_one()
        partners = users.filtered(lambda u: u.active).partner_id
        if not partners:
            return
        for partner in partners:
            body = Markup("<p>%s</p>") % intro + self._ribs_summary_html(partner) + \
                Markup("<p>%s</p>") % self._get_html_link(title=self.ticket_ref or self.name)
            self.message_notify(
                partner_ids=partner.ids, subject=subject, body=body,
                subtype_xmlid="mail.mt_comment", email_layout_xmlid="mail.mail_notification_light",
                model_description="Ticket")
            user = partner.user_ids[:1]
            if user and user.notification_type == "inbox" and partner.email:
                self.env["mail.mail"].sudo().create({
                    "subject": subject, "body_html": body, "email_to": partner.email_formatted,
                    "auto_delete": True, "model": self._name, "res_id": self.id,
                })

    def _ribs_notify_assignment(self, users):
        self.ensure_one()
        subject = self.env._("New ticket assigned: %(ref)s %(name)s", ref=self.ticket_ref or "", name=self.name)
        self._ribs_send(users, subject, self.env._("A ticket has been assigned to you."))

    def _ribs_escalate(self, kind):
        self.ensure_one()
        users = (self.ticket_team_lead_id | self.ticket_coordinator_id) or self.project_id.user_id
        texts = {
            "at_risk": (self.env._("SLA at risk: %s"), self.env._("This ticket has used %(pct)s%% of its SLA time.", pct=round(self.sla_elapsed_pct))),
            "breached": (self.env._("SLA breached: %s"), self.env._("The SLA deadline of this ticket has passed.")),
            "estimate": (self.env._("Estimate breached: %s"), self.env._(
                "Logged hours exceed the estimate by %(h).2f h. Reassign the ticket if needed.", h=self.overrun_hours)),
        }
        subject, intro = texts[kind]
        subject = subject % (self.ticket_ref or self.name)
        self.message_post(body=Markup("<b>%s</b> %s") % (subject, intro), message_type="comment",
                          subtype_xmlid="mail.mt_note")
        self._ribs_send(users, subject, intro)

    # ------------------------------------------------------------------ actions
    def action_ribs_reassign(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Reassign Ticket"),
            "res_model": "ribs.ticket.reassign",
            "view_mode": "form",
            "target": "new",
            "context": {"default_task_id": self.id},
        }

    def action_ribs_recompute_sla(self):
        self._compute_sla_deadlines()
        self._ribs_update_sla()
        return True


class TicketReassignLog(models.Model):
    _name = "ribs.ticket.reassign.log"
    _description = "Ticket Reassignment History"
    _order = "date desc, id desc"

    task_id = fields.Many2one("project.task", required=True, ondelete="cascade", index=True)
    date = fields.Datetime(default=fields.Datetime.now, required=True)
    by_user_id = fields.Many2one("res.users", "Reassigned By", default=lambda self: self.env.user)
    from_user_ids = fields.Many2many("res.users", "ribs_reassign_from_rel", "log_id", "user_id", "From")
    to_user_ids = fields.Many2many("res.users", "ribs_reassign_to_rel", "log_id", "user_id", "To")
    hours_by_previous = fields.Float("Hours Logged by Previous Assignee(s)")
    estimated_hours = fields.Float()
    total_logged_hours = fields.Float()
    was_estimate_breached = fields.Boolean("Estimate Breached at Reassignment")
    sla_status = fields.Selection(SLA_STATUS)
    reason = fields.Text()
