from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.misc import clean_context

from ..models.project_task import G_DEV, G_TL


class HdPlanTasks(models.TransientModel):
    """Create and assign several work tasks for one module of the plan."""

    _name = "ribs.hd.plan.tasks"
    _description = "Plan Work Tasks"

    plan_line_id = fields.Many2one("ribs.hd.plan.line", required=True)
    module_id = fields.Many2one(related="plan_line_id.module_id")
    planned_start = fields.Date(related="plan_line_id.planned_start")
    planned_end = fields.Date(related="plan_line_id.planned_end")
    line_ids = fields.One2many("ribs.hd.plan.tasks.line", "wizard_id", "Tasks")

    def action_create(self):
        self.ensure_one()
        if not (self.env.su or self.env.user.has_group(G_TL)):
            raise AccessError(self.env._("Only a Team Leader can plan tasks."))
        if not self.line_ids:
            raise UserError(self.env._("Add at least one task."))
        plan = self.plan_line_id
        plan._check_approved()
        if not plan.ticket_id:
            plan.action_create_ticket()
        ticket = plan.ticket_id
        Task = self.env["project.task"].with_context(clean_context(self.env.context))
        created = Task.browse()
        for line in self.line_ids:
            if line.estimate_hours <= 0:
                raise UserError(self.env._("Estimate must be greater than zero (%s).", line.name))
            task = Task.create({
                "name": line.name,
                "parent_id": ticket.id,
                "project_id": ticket.project_id.id,
                "partner_id": ticket.partner_id.id,
                "description": line.remarks,
                "hd_is_work_task": True,
                "hd_state": "created",
                "hd_request_stage_id": plan.request_type_id.stage_id.id,
                "hd_request_type_id": plan.request_type_id.id,
                "hd_module_id": plan.module_id.id,
                "user_ids": [fields.Command.clear()],
            })
            # same assignment logic as the Assign button (due date on the developer's calendar, notification)
            self.env["ribs.hd.assign"].create({
                "task_id": task.id, "mode": "assign", "developer_id": line.developer_id.id,
                "estimate_hours": line.estimate_hours, "expected_start": line.expected_start,
            }).action_confirm()
            created |= task
        action = self.env["ir.actions.act_window"]._for_xml_id("ribs_helpdesk_flow.action_hd_work_tasks")
        action["domain"] = [("id", "in", created.ids)]
        action["context"] = {}
        return action


class HdPlanTasksLine(models.TransientModel):
    _name = "ribs.hd.plan.tasks.line"
    _description = "Plan Work Tasks Line"

    wizard_id = fields.Many2one("ribs.hd.plan.tasks", required=True, ondelete="cascade")
    name = fields.Char("Task", required=True)
    remarks = fields.Text()
    developer_id = fields.Many2one("res.users", "Developer", required=True,
                                   domain=lambda self: [("all_group_ids", "in", self.env.ref(G_DEV).ids), ("share", "=", False)])
    expected_start = fields.Datetime(required=True, default=fields.Datetime.now)
    estimate_hours = fields.Float("Estimate (h)", required=True)
    due_date = fields.Datetime(compute="_compute_due_date")

    @api.depends("developer_id", "expected_start", "estimate_hours")
    def _compute_due_date(self):
        Task = self.env["project.task"]
        for line in self:
            line.due_date = Task._hd_compute_due(line.developer_id, line.expected_start, line.estimate_hours) \
                if line.developer_id else False
