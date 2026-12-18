from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.misc import clean_context

from ..models.project_task import G_DEV, G_TL


class HdCreateTask(models.TransientModel):
    _name = "ribs.hd.create.task"
    _description = "Create Work Task from Ticket"

    ticket_id = fields.Many2one("project.task", required=True)
    project_id = fields.Many2one(related="ticket_id.project_id")
    request_stage_id = fields.Many2one("ribs.hd.request.stage", "Present Stage", required=True)
    request_type_id = fields.Many2one("ribs.hd.request.type", "Request Type", required=True,
                                      domain="[('stage_id', '=', request_stage_id)]")
    module_id = fields.Many2one("ribs.hd.module", "Module",
                                domain="['|', ('project_id', '=', False), ('project_id', '=', project_id)]")
    name = fields.Char("Task Title", required=True)
    remarks = fields.Html("Remarks")
    priority = fields.Selection([("0", "Normal"), ("1", "Important")], default="0")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ticket = self.env["project.task"].browse(res.get("ticket_id") or self.env.context.get("default_ticket_id"))
        if ticket:
            stage = ticket.hd_request_stage_id or ticket.project_id.hd_request_stage_id
            res.setdefault("request_stage_id", stage.id)
            rtype = ticket.hd_request_type_id or stage.request_type_ids.filtered("is_default")[:1]
            res.setdefault("request_type_id", rtype.id)
            res.setdefault("module_id", ticket.hd_module_id.id)
            res.setdefault("name", ticket.name)
            res.setdefault("remarks", ticket.description)
        return res

    @api.onchange("request_stage_id")
    def _onchange_stage(self):
        if self.request_type_id.stage_id != self.request_stage_id:
            self.request_type_id = self.request_stage_id.request_type_ids.filtered("is_default")[:1]

    def action_create(self):
        self.ensure_one()
        if not (self.env.user.has_group("ribs_helpdesk_flow.group_hd_senior")
                or self.env.user.has_group("ribs_ticket_sla.group_ticket_coordinator")):
            raise AccessError(self.env._("Only a Senior Developer, Team Leader or Coordinator can create work tasks."))
        ticket = self.ticket_id
        if ticket.state in ("1_done", "1_canceled"):
            raise UserError(self.env._("Ticket %s is closed: reopen it before adding work tasks.",
                                       ticket.ticket_ref or ticket.name))
        # the ticket screen's default_* context (e.g. default_is_ticket) must not leak into the task
        task = self.env["project.task"].with_context(clean_context(self.env.context)).create({
            "name": self.name,
            "parent_id": ticket.id,
            "project_id": ticket.project_id.id,
            "partner_id": ticket.partner_id.id,
            "description": self.remarks,
            "priority": self.priority,
            "hd_is_work_task": True,
            "hd_state": "created",
            "hd_request_stage_id": self.request_stage_id.id,
            "hd_request_type_id": self.request_type_id.id,
            "hd_module_id": self.module_id.id,
            "user_ids": [fields.Command.clear()],
        })
        ticket.sudo().message_post(body=Markup("<p>%s %s</p>") % (self.env._("Work task created:"), task._get_html_link()),
                            subtype_xmlid="mail.mt_note")
        return {"type": "ir.actions.act_window", "res_model": "project.task", "res_id": task.id,
                "view_mode": "form", "target": "current"}


class HdAssign(models.TransientModel):
    _name = "ribs.hd.assign"
    _description = "Assign Work Task"

    task_id = fields.Many2one("project.task", required=True)
    mode = fields.Selection([("assign", "Assign"), ("reassign", "Assign Another Employee"),
                             ("rework_start", "Start Rework")], default="assign", required=True)
    developer_id = fields.Many2one("res.users", "Developer",
                                   domain=lambda self: [("all_group_ids", "in", self.env.ref(G_DEV).ids), ("share", "=", False)])
    current_developer_id = fields.Many2one(related="task_id.hd_developer_id", string="Current Developer")
    estimate_hours = fields.Float("Estimated Hours", required=True)
    expected_start = fields.Datetime("Expected Start", required=True, default=fields.Datetime.now)
    due_date = fields.Datetime("Due Date", compute="_compute_due_date")
    reason = fields.Text("Reason")
    rework_reason = fields.Text(related="task_id.hd_rework_reason")
    load_info = fields.Html("Developer Workload", compute="_compute_load", sanitize=False)
    load_warning = fields.Boolean(compute="_compute_load")

    @api.depends("developer_id", "expected_start", "due_date", "task_id")
    def _compute_load(self):
        """What the developer already has on their plate in this period (warning only)."""
        Task = self.env["project.task"].sudo()
        for wiz in self:
            wiz.load_info, wiz.load_warning = False, False
            dev = wiz.developer_id if wiz.mode != "rework_start" else wiz.task_id.hd_developer_id
            if not dev:
                continue
            start = wiz.expected_start or fields.Datetime.now()
            end = wiz.due_date or start
            open_tasks = Task.search([("hd_is_work_task", "=", True), ("hd_developer_id", "=", dev.id),
                                      ("hd_state", "in", ("assigned", "in_dev")), ("id", "!=", wiz.task_id.id)])
            remaining = sum(max(t.hd_estimate_hours - t.hd_dev_hours, 0.0) for t in open_tasks)
            overlap = open_tasks.filtered(lambda t: t.hd_expected_start and t.hd_due_date
                                          and t.hd_expected_start <= end and t.hd_due_date >= start)
            employee = dev.employee_ids[:1].sudo()
            leaves = self.env["hr.leave"].sudo().search([
                ("employee_id", "=", employee.id), ("state", "=", "validate"),
                ("date_from", "<=", end), ("date_to", ">=", start)]) if employee else self.env["hr.leave"]
            rows = [self.env._("%(n)s open task(s), %(h).1f h of estimate remaining.", n=len(open_tasks), h=remaining)]
            if overlap:
                rows.append(self.env._("Overlapping due dates: %s", ", ".join(
                    f"{t.hd_ref} ({fields.Datetime.to_string(t.hd_due_date)[:16]})" for t in overlap[:5])))
            for leave in leaves[:3]:
                rows.append(self.env._("On leave %(f)s to %(t)s.", f=leave.request_date_from, t=leave.request_date_to))
            wiz.load_warning = bool(overlap or leaves or remaining > 16.0)
            wiz.load_info = Markup("<br/>").join(Markup("%s") % r for r in rows)

    @api.depends("developer_id", "estimate_hours", "expected_start", "mode", "task_id")
    def _compute_due_date(self):
        for wiz in self:
            dev = wiz.developer_id or wiz.task_id.hd_developer_id
            start = fields.Datetime.now() if wiz.mode == "rework_start" else wiz.expected_start
            wiz.due_date = wiz.task_id._hd_compute_due(dev, start, wiz.estimate_hours) if wiz.task_id else False

    def action_confirm(self):
        self.ensure_one()
        task = self.task_id
        now = fields.Datetime.now()
        if self.estimate_hours <= 0:
            raise UserError(self.env._("Estimated Hours must be greater than zero."))
        if self.mode == "rework_start":
            task._hd_require(("assigned",), who="dev")
            task._hd_check_no_other_timer()
            task._hd_set({
                "hd_estimate_hours": self.estimate_hours, "hd_expected_start": now,
                "hd_due_date": task._hd_compute_due(task.hd_developer_id, now, self.estimate_hours),
                "hd_state": "in_dev", "hd_dev_start": now, "hd_dev_end": False,
                "hd_segment_start": now, "hd_is_paused": False,
            })
            cycle = task._hd_current_cycle()
            cycle.sudo().write({"estimate_hours": self.estimate_hours, "expected_start": now, "due_date": task.hd_due_date})
            task._hd_sync_allocated()
            task._hd_note(self.env._("Rework started (estimate %.2f h).", self.estimate_hours))
            return {"type": "ir.actions.act_window_close"}

        if not self.developer_id:
            raise UserError(self.env._("Choose a developer."))
        if self.expected_start < now - timedelta(minutes=10):
            raise UserError(self.env._("Expected Start cannot be in the past."))
        if self.mode == "assign":
            task._hd_require(("created",), group=G_TL)
        else:
            task._hd_require(("assigned", "in_dev"), group=G_TL)
            if not self.reason:
                raise UserError(self.env._("Give the reason for assigning another employee."))
            if self.developer_id == task.hd_developer_id:
                raise UserError(self.env._("Choose a different developer."))
            task._hd_close_cycle()
            task._hd_archive_cycle_hours()
        vals = {
            "hd_developer_id": self.developer_id.id,
            "hd_assigned_by_id": self.env.uid,
            "hd_estimate_hours": self.estimate_hours,
            "hd_expected_start": self.expected_start,
            "hd_due_date": self.due_date,
            "hd_state": "assigned",
            "hd_dev_start": False, "hd_dev_end": False, "hd_segment_start": False, "hd_is_paused": False,
            "user_ids": [fields.Command.set(self.developer_id.ids)],
        }
        if self.mode == "reassign":
            vals.update(hd_rework_reason=self.reason, hd_is_rework=False, hd_unit_start=False,
                        hd_unit_test_ok=False, hd_unit_estimate_hours=0.0)
        task.with_context(hd_no_assign_mail=self.mode == "reassign")._hd_set(vals)
        task.sudo().message_subscribe(partner_ids=self.developer_id.partner_id.ids)
        task._hd_open_cycle("reassign" if self.mode == "reassign" else "development", self.reason)
        task._hd_notify(self.developer_id, self.env._("New task assigned: %s", task.hd_ref),
                        self.env._("You have been assigned this task. Estimate: %(e).2f h, due: %(d)s.",
                                   e=self.estimate_hours, d=fields.Datetime.to_string(self.due_date) if self.due_date else "-"))
        return {"type": "ir.actions.act_window_close"}


class HdTesters(models.TransientModel):
    _name = "ribs.hd.testers"
    _description = "Complete Development: Testers & Test Server"

    task_id = fields.Many2one("project.task", required=True)
    mode = fields.Char()
    unit_tester_id = fields.Many2one(
        "res.users", "Unit Tester", required=True,
        domain=lambda self: [("all_group_ids", "in", self.env.ref(G_DEV).ids), ("share", "=", False)])
    functional_tester_id = fields.Many2one(
        "res.users", "Functional Tester", required=True,
        domain=lambda self: [("all_group_ids", "in", self.env.ref("ribs_helpdesk_flow.group_hd_functional").ids), ("share", "=", False)])
    test_url = fields.Char("Test Server URL", required=True)
    test_db = fields.Char("Database", required=True)
    test_login = fields.Char("Login", required=True)
    test_password = fields.Char("Password", required=True)
    code_document = fields.Binary("Code Document (PDF)")
    code_document_name = fields.Char()
    workflow_document = fields.Binary("Workflow Document (PDF)")
    workflow_document_name = fields.Char()

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        task = self.env["project.task"].browse(res.get("task_id") or self.env.context.get("default_task_id"))
        if task:
            res.update({k: v for k, v in {
                "unit_tester_id": task.hd_unit_tester_id.id, "functional_tester_id": task.hd_functional_tester_id.id,
                "test_url": task.hd_test_url, "test_db": task.hd_test_db, "test_login": task.hd_test_login,
            }.items() if v})
        return res

    def action_confirm(self):
        self.ensure_one()
        task = self.task_id
        task._hd_require(("in_dev",), who="dev")
        if self.unit_tester_id == task.hd_developer_id:
            raise UserError(self.env._("The unit tester cannot be the developer of the task."))
        task._hd_finish_development()
        task._hd_set({
            "hd_state": "testing",
            "hd_unit_tester_id": self.unit_tester_id.id,
            "hd_functional_tester_id": self.functional_tester_id.id,
            "hd_test_url": self.test_url, "hd_test_db": self.test_db, "hd_test_login": self.test_login,
            "hd_unit_start": False, "hd_unit_test_ok": False,
            "hd_code_document": self.code_document, "hd_code_document_name": self.code_document_name,
            "hd_workflow_document": self.workflow_document, "hd_workflow_document_name": self.workflow_document_name,
        })
        task.sudo().hd_test_password = self.test_password
        # testers become assignees: the database only lets users open tasks assigned to them
        task.sudo().write({"user_ids": [fields.Command.link(u.id) for u in (self.unit_tester_id | self.functional_tester_id)]})
        task.sudo().message_subscribe(partner_ids=(self.unit_tester_id | self.functional_tester_id).partner_id.ids)
        task._hd_notify(self.unit_tester_id, self.env._("Please perform unit test: %s", task.hd_ref),
                        self.env._("Development is complete. Test server: %(url)s (database %(db)s, login %(login)s). "
                                   "The password is on the task.", url=self.test_url, db=self.test_db, login=self.test_login))
        return {"type": "ir.actions.act_window_close"}


class HdRework(models.TransientModel):
    _name = "ribs.hd.rework"
    _description = "Send Work Task to Rework"

    task_id = fields.Many2one("project.task", required=True)
    mode = fields.Char()
    reason = fields.Text("Reason", required=True)

    @api.model
    def default_get(self, fields_list):
        """Pre-fill the reason with the failed checklist cases."""
        res = super().default_get(fields_list)
        task = self.env["project.task"].browse(res.get("task_id") or self.env.context.get("default_task_id"))
        failed = task.hd_test_case_ids.filtered(lambda c: c.is_applicable and c.status == "fail") if task else []
        if failed and not res.get("reason"):
            res["reason"] = chr(10).join(
                f"- [{c.category_id.name}] {(c.code + ' ') if c.code else ''}{c.scenario}: {c.actual or 'failed'}"
                for c in failed)
        return res

    def action_confirm(self):
        self.ensure_one()
        task = self.task_id
        user = self.env.user
        state = task.hd_state
        if state == "testing":
            task._hd_require(("testing",), who="unit")
            task._hd_stop_timer()
            label = self.env._("Unit Test Rework")
        elif state == "functional":
            task._hd_require(("functional",), who="func")
            label = self.env._("Functional Test Rework")
        elif state in ("test_server", "cus_production"):
            task._hd_require((state,), group="ribs_helpdesk_flow.group_hd_senior")
            label = self.env._("Customer Rejected")
        else:
            raise UserError(self.env._("Rework is not possible in this status."))
        task._hd_close_cycle()
        task._hd_archive_cycle_hours()
        task._hd_set({
            "hd_state": "assigned", "hd_is_rework": True,
            "hd_rework_reason": f"{label}: {self.reason}",
            "hd_estimate_hours": 0.0, "hd_expected_start": False, "hd_due_date": False,
            "hd_dev_start": False, "hd_dev_end": False, "hd_segment_start": False, "hd_is_paused": False,
            "hd_unit_start": False, "hd_unit_test_ok": False, "hd_unit_estimate_hours": 0.0,
        })
        task._hd_open_cycle("rework", f"{label}: {self.reason}")
        task._hd_notify(task.hd_developer_id, self.env._("%(ref)s - Rework required by %(who)s", ref=task.hd_ref, who=user.name),
                        f"{label}: {self.reason}")
        return {"type": "ir.actions.act_window_close"}


class HdReopen(models.TransientModel):
    _name = "ribs.hd.reopen"
    _description = "Reopen Ticket"

    ticket_id = fields.Many2one("project.task", required=True)
    reason = fields.Text("Reason", required=True, help="e.g. the customer reports the issue again after closing.")
    create_task = fields.Boolean("Create a Follow-up Work Task", default=True)

    def action_confirm(self):
        self.ensure_one()
        ticket = self.ticket_id
        ticket.action_hd_reopen_ticket()  # rights + state check
        # the SLA restarts from the reopening; the response is already given
        ticket.write({
            "state": "01_in_progress", "sla_start_dt": fields.Datetime.now(),
            "sla_warning_sent": False, "sla_breach_sent": False, "sla_paused_hours": 0.0,
        })
        ticket.message_post(body=Markup("<p><b>%s</b> %s</p>") % (self.env._("Ticket reopened:"), self.reason),
                            subtype_xmlid="mail.mt_note")
        if self.create_task:
            return ticket.action_hd_open_create_task()
        return {"type": "ir.actions.act_window_close"}
