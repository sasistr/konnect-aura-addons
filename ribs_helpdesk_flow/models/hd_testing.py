"""Phase 4 - unit test checklists per module (9 categories)."""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

TEST_PRIORITY = [("low", "Low"), ("medium", "Medium"), ("high", "High")]
TEST_TYPE = [("functional", "Functional"), ("negative", "Negative"), ("security", "Security"), ("performance", "Performance")]
TEST_STATUS = [("pending", "To Test"), ("pass", "Pass"), ("fail", "Fail"), ("na", "N/A")]


class HdTestCategory(models.Model):
    _name = "ribs.hd.test.category"
    _description = "Test Category"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)


class HdTestTemplate(models.Model):
    """Test checklist template of a module (or the default one when no module is set)."""

    _name = "ribs.hd.test.template"
    _description = "Unit Test Template"
    _order = "module_id, name"

    name = fields.Char(required=True)
    module_id = fields.Many2one("ribs.hd.module", "Module", help="Empty = default template for modules without their own.")
    active = fields.Boolean(default=True)
    line_ids = fields.One2many("ribs.hd.test.template.line", "template_id", "Test Cases", copy=True)
    line_count = fields.Integer(compute="_compute_line_count")

    def _compute_line_count(self):
        for rec in self:
            rec.line_count = len(rec.line_ids)

    @api.model
    def _for_module(self, module):
        """Template of the given module, else the default (no module) template."""
        tmpl = self.browse()
        if module:
            tmpl = self.search([("module_id", "=", module.id)], limit=1)
        return tmpl or self.search([("module_id", "=", False)], limit=1)


class _TestCaseFields(models.AbstractModel):
    _name = "ribs.hd.test.case.mixin"
    _description = "Test Case Fields"

    sequence = fields.Integer(default=10)
    category_id = fields.Many2one("ribs.hd.test.category", "Category", required=True, ondelete="restrict")
    code = fields.Char("Test ID")
    feature = fields.Char()
    scenario = fields.Text(required=True)
    precondition = fields.Text("Pre-condition")
    steps = fields.Text("Test Steps")
    test_data = fields.Text("Test Data")
    expected = fields.Text("Expected Result")
    priority = fields.Selection(TEST_PRIORITY, default="medium")
    test_type = fields.Selection(TEST_TYPE, "Type", default="functional")


class HdTestTemplateLine(models.Model):
    _name = "ribs.hd.test.template.line"
    _inherit = "ribs.hd.test.case.mixin"
    _description = "Unit Test Template Line"
    _order = "template_id, category_id, sequence, id"

    template_id = fields.Many2one("ribs.hd.test.template", required=True, ondelete="cascade", index=True)


class HdTestCase(models.Model):
    """One checklist line of a work task."""

    _name = "ribs.hd.test.case"
    _inherit = "ribs.hd.test.case.mixin"
    _description = "Unit Test Case"
    _order = "task_id, category_id, sequence, id"

    task_id = fields.Many2one("project.task", required=True, ondelete="cascade", index=True)
    is_applicable = fields.Boolean(compute="_compute_is_applicable", store=True)
    actual = fields.Text("Actual Result")
    status = fields.Selection(TEST_STATUS, default="pending", required=True)
    tester_id = fields.Many2one("res.users", "Tested By", readonly=True)
    tested_on = fields.Datetime(readonly=True)

    @api.depends("category_id", "task_id.hd_test_category_ids")
    def _compute_is_applicable(self):
        for case in self:
            case.is_applicable = case.category_id in case.task_id.hd_test_category_ids

    def write(self, vals):
        if {"status", "actual"} & set(vals) and not self.env.su:
            user = self.env.user
            lead = user.has_group("ribs_helpdesk_flow.group_hd_team_lead")
            for case in self:
                if not lead and case.task_id.hd_unit_tester_id != user:
                    raise AccessError(self.env._("Only the unit tester of %s can record test results.", case.task_id.hd_ref))
                if case.task_id.hd_state != "testing" and not lead:
                    raise UserError(self.env._("Test results can only be recorded while the task is in Unit Testing."))
            if "status" in vals:
                vals = dict(vals, tester_id=user.id, tested_on=fields.Datetime.now())
        return super().write(vals)


class ProjectTask(models.Model):
    _inherit = "project.task"

    hd_test_case_ids = fields.One2many("ribs.hd.test.case", "task_id", "Test Checklist")
    hd_test_category_ids = fields.Many2many("ribs.hd.test.category", string="Applicable Test Categories")
    hd_test_template_id = fields.Many2one("ribs.hd.test.template", "Checklist From", readonly=True, copy=False)
    hd_test_total = fields.Integer("Test Cases", compute="_compute_hd_test_stats")
    hd_test_passed = fields.Integer("Passed", compute="_compute_hd_test_stats")
    hd_test_failed = fields.Integer("Failed", compute="_compute_hd_test_stats")
    hd_test_pending = fields.Integer("To Test", compute="_compute_hd_test_stats")
    hd_checklist_ok = fields.Boolean("Checklist Passed", compute="_compute_hd_test_stats")

    @api.depends("hd_test_case_ids.status", "hd_test_case_ids.is_applicable")
    def _compute_hd_test_stats(self):
        for task in self:
            cases = task.hd_test_case_ids.filtered("is_applicable")
            task.hd_test_total = len(cases)
            task.hd_test_passed = len(cases.filtered(lambda c: c.status in ("pass", "na")))
            task.hd_test_failed = len(cases.filtered(lambda c: c.status == "fail"))
            task.hd_test_pending = len(cases.filtered(lambda c: c.status == "pending"))
            task.hd_checklist_ok = bool(cases) and task.hd_test_passed == len(cases)

    # ------------------------------------------------------------------ checklist
    def _hd_load_checklist(self, force=False):
        """Copy the module's template (or the default template) once."""
        for task in self:
            if task.hd_test_case_ids and not force:
                continue
            template = self.env["ribs.hd.test.template"].sudo()._for_module(task.hd_module_id)
            if not template:
                continue
            fields_to_copy = ("sequence", "category_id", "code", "feature", "scenario", "precondition",
                              "steps", "test_data", "expected", "priority", "test_type")
            cases = [fields.Command.create({f: (line[f].id if f == "category_id" else line[f]) for f in fields_to_copy})
                     for line in template.line_ids]
            task.sudo().write({
                "hd_test_case_ids": ([fields.Command.clear()] if force else []) + cases,
                "hd_test_template_id": template.id,
                "hd_test_category_ids": [fields.Command.set(template.line_ids.category_id.ids)],
            })

    def write(self, vals):
        res = super().write(vals)
        if vals.get("hd_state") == "testing":
            testing = self.filtered("hd_is_testing")
            # a new testing cycle (after rework) is retested from scratch
            testing.hd_test_case_ids.filtered(lambda c: c.status != "pending").sudo().write(
                {"status": "pending", "actual": False, "tester_id": False, "tested_on": False})
            testing._hd_load_checklist()
        return res

    def action_hd_load_checklist(self):
        self._hd_require(("testing",), who="unit", group="ribs_helpdesk_flow.group_hd_team_lead")
        if self.hd_test_case_ids.filtered(lambda c: c.status != "pending"):
            raise UserError(self.env._("Results are already recorded: the checklist cannot be reloaded."))
        self._hd_load_checklist(force=True)
        if not self.hd_test_case_ids:
            raise UserError(self.env._("No test template found for module '%s' and no default template.",
                                       self.hd_module_id.name or "-"))
        return True

    def action_hd_mark_remaining_pass(self):
        self._hd_require(("testing",), who="unit")
        self.hd_test_case_ids.filtered(lambda c: c.is_applicable and c.status == "pending").write({"status": "pass"})
        return True

    def action_hd_unit_complete(self):
        """Gate: with a checklist, every applicable case must be Pass / N/A."""
        for task in self:
            if task.hd_test_case_ids:
                if task.hd_test_failed or task.hd_test_pending or not task.hd_test_total:
                    raise UserError(self.env._(
                        "Unit test checklist not passed: %(f)s failed, %(p)s still to test. "
                        "Finish the checklist or send the task to rework.", f=task.hd_test_failed, p=task.hd_test_pending))
                task.sudo().hd_unit_test_ok = True
        return super().action_hd_unit_complete()

    def action_hd_open_checklist(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "name": self.env._("Test Checklist - %s", self.hd_ref),
            "res_model": "ribs.hd.test.case", "view_mode": "list,form",
            "domain": [("task_id", "=", self.id)], "context": {"default_task_id": self.id, "search_default_applicable": 1},
        }

