"""Phase 5 - development project planning (Community replacement of the reference's
project.management.development / project.plan / ticket.page.line + gantt)."""
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

PLAN_STATUS = [
    ("not_started", "Not Started"),
    ("planned", "Tasks Planned"),
    ("in_dev", "In Development"),
    ("testing", "Testing"),
    ("live", "Test / Live Server"),
    ("done", "Completed"),
]
GROUPS = {
    "assigned": ("assigned",),
    "in_dev": ("in_dev",),
    "testing": ("testing", "functional"),
    "tested": ("tested", "deployed"),
    "test_server": ("test_server", "cus_accepted"),
    "live": ("cus_production",),
    "closed": ("final",),
}


class HdDevProject(models.Model):
    _name = "ribs.hd.dev.project"
    _description = "Development Project"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(required=True, tracking=True)
    project_id = fields.Many2one("project.project", "Ticket Project", required=True, tracking=True,
                                 domain=[("is_ticket_project", "=", True)])
    partner_id = fields.Many2one("res.partner", "Customer", compute="_compute_partner", store=True, readonly=False)
    company_id = fields.Many2one(related="project_id.company_id", store=True)
    state = fields.Selection([("draft", "New"), ("approved", "Approved"), ("cancel", "Cancelled")],
                             default="draft", required=True, tracking=True)
    document = fields.Binary("Project Document", attachment=True)
    document_name = fields.Char()
    description = fields.Html()
    line_ids = fields.One2many("ribs.hd.plan.line", "dev_project_id", "Project Plan")
    planned_start = fields.Date(compute="_compute_summary", store=True)
    planned_end = fields.Date(compute="_compute_summary", store=True)
    task_total = fields.Integer("Work Tasks", compute="_compute_summary", store=True)
    task_closed = fields.Integer("Closed Tasks", compute="_compute_summary", store=True)
    progress = fields.Float("Progress (%)", compute="_compute_summary", store=True, aggregator="avg")
    status = fields.Selection(PLAN_STATUS, compute="_compute_summary", store=True)
    module_count = fields.Integer("Modules", compute="_compute_summary", store=True)

    @api.depends("project_id")
    def _compute_partner(self):
        for rec in self:
            if not rec.partner_id:
                rec.partner_id = rec.project_id.hd_customer_id or rec.project_id.partner_id

    @api.depends("line_ids.planned_start", "line_ids.planned_end", "line_ids.task_total",
                 "line_ids.task_closed", "line_ids.status")
    def _compute_summary(self):
        order = [s for s, _l in PLAN_STATUS]
        for rec in self:
            lines = rec.line_ids
            starts = [d for d in lines.mapped("planned_start") if d]
            ends = [d for d in lines.mapped("planned_end") if d]
            rec.planned_start = min(starts) if starts else False
            rec.planned_end = max(ends) if ends else False
            rec.task_total = sum(lines.mapped("task_total"))
            rec.task_closed = sum(lines.mapped("task_closed"))
            rec.progress = round(100.0 * rec.task_closed / rec.task_total, 1) if rec.task_total else 0.0
            rec.module_count = len(lines)
            statuses = lines.mapped("status")
            remaining = [s for s in statuses if s != "done"]
            active = [s for s in remaining if s != "not_started"]
            if statuses and not remaining:
                rec.status = "done"
            elif active:
                # the least advanced unfinished module drives the project status
                rec.status = min(active, key=order.index)
            elif "done" in statuses:
                rec.status = "in_dev"  # some modules finished, the others not started yet
            else:
                rec.status = "not_started"

    @api.constrains("project_id", "state")
    def _check_one_open(self):
        for rec in self.filtered(lambda r: r.state != "cancel"):
            other = self.search_count([("project_id", "=", rec.project_id.id), ("state", "!=", "cancel"), ("id", "!=", rec.id)])
            if other:
                raise ValidationError(self.env._("A development project is already running for %s.", rec.project_id.name))

    def action_approve(self):
        for rec in self:
            if not rec.line_ids:
                raise UserError(self.env._("Add at least one module to the project plan before approving."))
            rec.state = "approved"

    def action_cancel(self):
        self.write({"state": "cancel"})

    def action_reset(self):
        self.write({"state": "draft"})

    def action_view_tasks(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("ribs_helpdesk_flow.action_hd_work_tasks")
        action["domain"] = [("hd_is_work_task", "=", True), ("parent_id", "in", self.line_ids.ticket_id.ids)]
        action["context"] = {}
        return action

    def action_view_timeline(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("ribs_helpdesk_flow.action_hd_plan_timeline")
        action["domain"] = [("dev_project_id", "=", self.id)]
        return action


class HdPlanLine(models.Model):
    """One module of a development project: planned dates, its ticket and progress."""

    _name = "ribs.hd.plan.line"
    _description = "Project Plan Line (Module)"
    _order = "dev_project_id, sequence, planned_start, id"

    sequence = fields.Integer(default=10)
    dev_project_id = fields.Many2one("ribs.hd.dev.project", required=True, ondelete="cascade", index=True)
    project_id = fields.Many2one(related="dev_project_id.project_id", store=True)
    state = fields.Selection(related="dev_project_id.state", store=True)
    module_id = fields.Many2one("ribs.hd.module", "Module", required=True,
                                domain="['|', ('project_id', '=', False), ('project_id', '=', project_id)]")
    name = fields.Char(compute="_compute_name", store=True)
    planned_start = fields.Date(required=True)
    planned_end = fields.Date(required=True)
    document = fields.Binary(attachment=True)
    document_name = fields.Char()
    remarks = fields.Text()
    request_type_id = fields.Many2one(
        "ribs.hd.request.type", "Request Type",
        default=lambda self: self.env.ref("ribs_helpdesk_flow.rtype_new_dev", raise_if_not_found=False))
    ticket_id = fields.Many2one("project.task", "Ticket", readonly=True, copy=False)

    # progress per stage (stored for kanban / list / grouping)
    count_assigned = fields.Integer("Assigned", compute="_compute_progress", store=True)
    count_in_dev = fields.Integer("Development", compute="_compute_progress", store=True)
    count_testing = fields.Integer("Testing", compute="_compute_progress", store=True)
    count_tested = fields.Integer("Tested / Dev Done", compute="_compute_progress", store=True)
    count_test_server = fields.Integer("Test Server", compute="_compute_progress", store=True)
    count_live = fields.Integer("Live", compute="_compute_progress", store=True)
    count_rework = fields.Integer("Rework", compute="_compute_progress", store=True)
    task_total = fields.Integer("Tasks", compute="_compute_progress", store=True)
    task_closed = fields.Integer("Closed", compute="_compute_progress", store=True)
    progress = fields.Float("Progress (%)", compute="_compute_progress", store=True, aggregator="avg")
    status = fields.Selection(PLAN_STATUS, compute="_compute_progress", store=True, index=True)
    est_start = fields.Datetime("Estimated Start", compute="_compute_progress", store=True)
    est_end = fields.Datetime("Estimated End", compute="_compute_progress", store=True)
    actual_start = fields.Datetime("Actual Start", compute="_compute_progress", store=True)
    actual_end = fields.Datetime("Actual End", compute="_compute_progress", store=True)
    is_late = fields.Boolean("Behind Plan", compute="_compute_progress", store=True)

    _module_uniq = models.Constraint("UNIQUE(dev_project_id, module_id)", "Each module can be planned only once per project.")

    @api.depends("module_id", "dev_project_id.name")
    def _compute_name(self):
        for line in self:
            line.name = f"{line.dev_project_id.name or ''} - {line.module_id.name or ''}"

    @api.constrains("planned_start", "planned_end")
    def _check_dates(self):
        for line in self:
            if line.planned_start and line.planned_end and line.planned_end < line.planned_start:
                raise ValidationError(self.env._("Planned end cannot be before planned start (%s).", line.module_id.name))

    @api.depends("ticket_id.hd_work_task_ids.hd_state", "ticket_id.hd_work_task_ids.hd_is_rework",
                 "ticket_id.hd_work_task_ids.hd_expected_start", "ticket_id.hd_work_task_ids.hd_due_date",
                 "ticket_id.hd_work_task_ids.hd_dev_start", "ticket_id.hd_work_task_ids.date_last_stage_update",
                 "planned_end")
    def _compute_progress(self):
        today = fields.Date.context_today(self)
        for line in self:
            tasks = line.ticket_id.hd_work_task_ids.filtered(lambda t: t.hd_state != "cancel")
            states = tasks.mapped("hd_state")
            count = lambda key: sum(1 for s in states if s in GROUPS[key])
            line.count_assigned = count("assigned")
            line.count_in_dev = count("in_dev")
            line.count_testing = count("testing")
            line.count_tested = count("tested")
            line.count_test_server = count("test_server")
            line.count_live = count("live")
            line.count_rework = len(tasks.filtered("hd_is_rework"))
            line.task_total = len(tasks)
            line.task_closed = count("closed")
            line.progress = round(100.0 * line.task_closed / len(tasks), 1) if tasks else 0.0
            starts = [d for d in tasks.mapped("hd_expected_start") if d]
            dues = [d for d in tasks.mapped("hd_due_date") if d]
            actual = [d for d in tasks.mapped("hd_dev_start") if d]
            line.est_start = min(starts) if starts else False
            line.est_end = max(dues) if dues else False
            line.actual_start = min(actual) if actual else False
            closed = tasks.filtered(lambda t: t.hd_state == "final")
            line.actual_end = max(closed.mapped("date_last_stage_update") or [False]) if tasks and len(closed) == len(tasks) else False
            if not tasks:
                line.status = "not_started"
            elif len(closed) == len(tasks):
                line.status = "done"
            elif line.count_in_dev or line.count_rework:
                line.status = "in_dev"
            elif line.count_testing:
                line.status = "testing"
            elif line.count_tested or line.count_test_server or line.count_live:
                line.status = "live"
            else:
                line.status = "planned"
            line.is_late = bool(line.planned_end and line.status != "done" and today > line.planned_end)

    # ------------------------------------------------------------------ actions
    def _check_approved(self):
        for line in self:
            if line.dev_project_id.state != "approved":
                raise UserError(self.env._("Approve the development project first."))

    def action_create_ticket(self):
        """Internal ticket for this module (no customer stage emails)."""
        self._check_approved()
        for line in self.filtered(lambda l: not l.ticket_id):
            project = line.dev_project_id.project_id
            ticket = self.env["project.task"].create({
                "name": f"{line.module_id.name} - Development ({line.dev_project_id.name})",
                "project_id": project.id,
                "partner_id": line.dev_project_id.partner_id.id,
                "description": Markup("<p>%s</p>") % (line.remarks or ""),
                "ticket_category": "development",
                "hd_notify_customer": False,
                "hd_request_stage_id": line.request_type_id.stage_id.id,
                "hd_request_type_id": line.request_type_id.id,
                "hd_module_id": line.module_id.id,
                "date_deadline": line.planned_end,
                "user_ids": [fields.Command.clear()],
            })
            line.ticket_id = ticket
            line.dev_project_id.message_post(
                body=Markup("<p>%s %s</p>") % (self.env._("Ticket created for module %s:", line.module_id.name), ticket._get_html_link()),
                subtype_xmlid="mail.mt_note")
        return True

    def action_plan_tasks(self):
        self.ensure_one()
        self._check_approved()
        return {
            "type": "ir.actions.act_window", "name": self.env._("Plan Tasks - %s", self.module_id.name),
            "res_model": "ribs.hd.plan.tasks", "view_mode": "form", "target": "new",
            "context": {"default_plan_line_id": self.id},
        }

    def action_open_ticket(self):
        self.ensure_one()
        return self.ticket_id.get_record_default_action() if self.ticket_id else False

    def action_view_tasks(self):
        self.ensure_one()
        return self.ticket_id.action_hd_view_work_tasks() if self.ticket_id else False
