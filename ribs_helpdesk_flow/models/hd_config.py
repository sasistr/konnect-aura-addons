from odoo import fields, models


class HdActivityType(models.Model):
    """What kind of work a request is; its flags decide which workflow steps apply."""

    _name = "ribs.hd.activity.type"
    _description = "Helpdesk Activity Type"
    _order = "sequence, name"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    is_testing = fields.Boolean("Unit & Functional Testing", help="Work goes through unit testing and functional approval.")
    is_test_server = fields.Boolean("Customer Test Server", help="Show 'Update in Customer Test Server'.")
    is_production_server = fields.Boolean("Production Server", help="Show 'Updated in Production Server'.")


class HdRequestStage(models.Model):
    """Project stage, e.g. Support or Development, holding its request types."""

    _name = "ribs.hd.request.stage"
    _description = "Helpdesk Project Stage"
    _order = "sequence, name"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    request_type_ids = fields.One2many("ribs.hd.request.type", "stage_id", "Request Types")


class HdRequestType(models.Model):
    _name = "ribs.hd.request.type"
    _description = "Helpdesk Request Type"
    _order = "stage_id, sequence, name"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    stage_id = fields.Many2one("ribs.hd.request.stage", "Project Stage", required=True, ondelete="cascade")
    activity_type_id = fields.Many2one("ribs.hd.activity.type", "Activity Type", required=True)
    is_default = fields.Boolean("Default for Stage")
    is_testing = fields.Boolean(related="activity_type_id.is_testing")
    is_test_server = fields.Boolean(related="activity_type_id.is_test_server")
    is_production_server = fields.Boolean(related="activity_type_id.is_production_server")


class HdModule(models.Model):
    """Functional module of a customer project (e.g. Accounting, Payroll)."""

    _name = "ribs.hd.module"
    _description = "Project Module"
    _order = "project_id, name"

    name = fields.Char(required=True)
    project_id = fields.Many2one("project.project", "Project", index=True,
                                 help="Empty = available in every ticket project.")
    active = fields.Boolean(default=True)
    description = fields.Text()


class HdCycle(models.Model):
    """One development cycle of a work task (first development, rework, reassignment)."""

    _name = "ribs.hd.cycle"
    _description = "Work Task Development Cycle"
    _order = "task_id, sequence"

    task_id = fields.Many2one("project.task", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer("Cycle", default=1)
    kind = fields.Selection([("development", "Development"), ("rework", "Rework"), ("reassign", "Reassignment")],
                            default="development", required=True)
    reason = fields.Text()
    developer_id = fields.Many2one("res.users", "Developer")
    unit_tester_id = fields.Many2one("res.users", "Unit Tester")
    functional_tester_id = fields.Many2one("res.users", "Functional Tester")
    expected_start = fields.Datetime()
    due_date = fields.Datetime()
    estimate_hours = fields.Float("Estimate (h)")
    actual_start = fields.Datetime()
    actual_end = fields.Datetime()
    dev_hours = fields.Float("Development Hours")
    unit_test_hours = fields.Float("Unit Test Hours")


HD_PHASES = [("new", "New / To Do"), ("progress", "In Progress"), ("done", "Done"), ("cancel", "Cancelled")]
# keywords used when a stage has no explicit Helpdesk Phase
HD_PHASE_KEYWORDS = {
    "new": ("new", "to do", "todo", "backlog", "open"),
    "progress": ("progress", "doing", "development", "working"),
    "done": ("done", "closed", "complete", "finished"),
    "cancel": ("cancel",),
}


class ProjectTaskType(models.Model):
    _inherit = "project.task.type"

    hd_phase = fields.Selection(
        HD_PHASES, "Helpdesk Phase",
        help="Work tasks move to this stage automatically when their work status reaches the phase "
             "(New: un assigned / assigned, In Progress: development to production, Done: closed, "
             "Cancelled: cancelled). Empty = recognised from the stage name.")
