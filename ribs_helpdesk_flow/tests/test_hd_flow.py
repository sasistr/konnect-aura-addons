"""End-to-end tests of the software helpdesk flow.

Run:  .\\run_demo.ps1 -d <scratch db> -i ribs_helpdesk_flow --test-enable
      --test-tags /ribs_helpdesk_flow --stop-after-init
"""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged("post_install", "-at_install", "ribs_helpdesk")
class TestHdFlow(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True, mail_notrack=True))
        # ensure SLA calendar & company timezone like production
        cls.company = cls.env.company
        cls.company.tz = "Asia/Dubai"
        cls.company.ribs_lock_enabled = False

        def user(login, groups):
            u = new_test_user(cls.env, login=login, groups=groups, name=login.title(), tz="Asia/Dubai",
                              email=f"{login}@example.com")
            cls.env["hr.employee"].create({"name": u.name, "user_id": u.id, "company_id": cls.company.id})
            return u

        cls.tl = user("hd_tl", "base.group_user,ribs_helpdesk_flow.group_hd_team_lead")
        cls.dev = user("hd_dev", "base.group_user,ribs_helpdesk_flow.group_hd_developer")
        cls.dev2 = user("hd_dev2", "base.group_user,ribs_helpdesk_flow.group_hd_developer")
        cls.senior = user("hd_senior", "base.group_user,ribs_helpdesk_flow.group_hd_senior")
        cls.func = user("hd_func", "base.group_user,ribs_helpdesk_flow.group_hd_functional")

        # same policy as the production database: users only see tasks assigned to / created by them
        cls.env["ir.access"].create({
            "name": "Test: Task assigned use only",
            "model_id": cls.env["ir.model"]._get_id("project.task"),
            "operation": "crud",
            "domain": "['|', '|', ('user_ids', 'in', user.id), ('create_uid', '=', user.id), "
                      "('id', '!=', 0) if user.has_group('base.group_system') else ('id', '=', -1)]",
        })

        cls.customer = cls.env["res.partner"].create({"name": "Acme Customer", "email": "it@acme.example"})
        cls.project = cls.env["project.project"].create({
            "name": "HD Test Tickets", "is_ticket_project": True, "allow_timesheets": True,
            "ticket_team_lead_id": cls.tl.id,
            "type_ids": [fields.Command.create({"name": n, "sequence": i, "fold": n == "Cancelled"})
                         for i, n in enumerate(("New", "In Progress", "Done", "Cancelled"))],
        })
        cls.admin = user("hd_admin", "base.group_user,ribs_helpdesk_flow.group_hd_admin")
        cls.rtype_full = cls.env.ref("ribs_helpdesk_flow.rtype_new_dev")    # testing + test + live
        cls.rtype_fix = cls.env.ref("ribs_helpdesk_flow.rtype_bug")         # testing + live
        cls.rtype_simple = cls.env.ref("ribs_helpdesk_flow.rtype_data")     # nothing

    # ------------------------------------------------------------------ helpers
    def _ticket(self, name="Ticket"):
        # created like from the Tickets menu (its action carries default_is_ticket)
        return self.env["project.task"].with_user(self.tl).with_context(default_is_ticket=True).create({
            "name": name, "project_id": self.project.id, "partner_id": self.customer.id,
            "ticket_category": "bug", "ticket_priority": "medium",
        })

    def _work_task(self, ticket, rtype, name="Work"):
        ctx = {"default_ticket_id": ticket.id, "default_is_ticket": True}  # ticket form context
        wiz = self.env["ribs.hd.create.task"].with_user(self.tl).with_context(ctx).create({
            "ticket_id": ticket.id, "name": name,
            "request_stage_id": rtype.stage_id.id, "request_type_id": rtype.id,
        })
        res = wiz.action_create()
        return self.env["project.task"].browse(res["res_id"])

    def _assign(self, task, dev, hours=4.0, mode="assign", reason=False):
        self.env["ribs.hd.assign"].with_user(self.tl).create({
            "task_id": task.id, "mode": mode, "developer_id": dev.id, "estimate_hours": hours,
            "expected_start": fields.Datetime.now(), "reason": reason,
        }).action_confirm()

    def _backdate_segment(self, task, hours):
        task.sudo().hd_segment_start = fields.Datetime.now() - timedelta(hours=hours)

    def _complete_dev(self, task, unit=None, func=None):
        res = task.with_user(task.hd_developer_id).action_hd_complete()
        if isinstance(res, dict) and res.get("res_model") == "ribs.hd.testers":
            self.env["ribs.hd.testers"].with_user(task.hd_developer_id).create({
                "task_id": task.id, "unit_tester_id": (unit or self.dev2).id,
                "functional_tester_id": (func or self.func).id,
                "test_url": "https://test.example", "test_db": "test", "test_login": "admin",
                "test_password": "secret",
            }).action_confirm()

    def _pass_unit_test(self, task):
        tester = task.hd_unit_tester_id
        task.with_user(tester).hd_unit_estimate_hours = 1.0
        task.with_user(tester).action_hd_unit_start()
        if task.hd_test_case_ids:
            task.with_user(tester).action_hd_mark_remaining_pass()
        else:
            task.with_user(tester).hd_unit_test_ok = True
        task.with_user(tester).action_hd_unit_complete()

    # ------------------------------------------------------------------ tests
    def test_01_work_task_is_not_a_ticket(self):
        ticket = self._ticket()
        self.assertTrue(ticket.is_ticket)
        self.assertTrue(ticket.ticket_ref)
        self.assertTrue(ticket.sla_deadline, "SLA deadline computed on the working calendar")
        task = self._work_task(ticket, self.rtype_full)
        self.assertTrue(task.hd_is_work_task)
        self.assertTrue(task.hd_ref.startswith("TS/"))
        self.assertFalse(task.is_ticket, "a work task must not become a ticket (default_is_ticket leak)")
        self.assertFalse(task.ticket_ref)
        self.assertEqual(task.parent_id, ticket)
        self.assertEqual(ticket.hd_work_task_count, 1)
        self.assertTrue(task.display_in_project, "work tasks are visible in the project's task views")
        menu = self.env.ref("ribs_ticket_sla.menu_ribs_ticket_root")
        self.assertEqual(menu.parent_id, self.env.ref("project.menu_main_pm"), "tickets live in the Project app")

    def test_02_full_flow_with_rework(self):
        ticket = self._ticket("Full flow")
        task = self._work_task(ticket, self.rtype_full)
        self.assertEqual(task.hd_state, "created")

        # only a team leader assigns
        with self.assertRaises(AccessError):
            task.with_user(self.dev).action_hd_assign()
        self._assign(task, self.dev, hours=4.0)
        self.assertEqual(task.hd_state, "assigned")
        self.assertEqual(task.user_ids, self.dev)
        self.assertTrue(task.hd_due_date and task.hd_due_date > task.hd_expected_start)
        self.assertEqual(len(task.hd_cycle_ids), 1)

        # only the developer starts
        with self.assertRaises(AccessError):
            task.with_user(self.dev2).action_hd_start()
        task.with_user(self.dev).action_hd_start()
        self.assertEqual(task.hd_state, "in_dev")

        # pause logs a development timesheet
        self._backdate_segment(task, 1.5)
        task.with_user(self.dev).action_hd_pause()
        self.assertTrue(task.hd_is_paused)
        self.assertAlmostEqual(task.hd_dev_hours, 1.5, places=1)
        self.assertEqual(set(task.timesheet_ids.mapped("hd_work_phase")), {"development"})
        task.with_user(self.dev).action_hd_resume()

        # developer cannot be his own unit tester
        with self.assertRaises(UserError):
            self._complete_dev(task, unit=self.dev)
        self._complete_dev(task)
        self.assertEqual(task.hd_state, "testing")
        self.assertIn(self.dev2, task.user_ids)
        self.assertTrue(task.hd_test_case_ids, "default checklist loaded")

        # unit test gate: checklist must pass
        task.with_user(self.dev2).hd_unit_estimate_hours = 1.0
        task.with_user(self.dev2).action_hd_unit_start()
        with self.assertRaises(UserError):
            task.with_user(self.dev2).action_hd_unit_complete()
        task.with_user(self.dev2).action_hd_mark_remaining_pass()
        task.with_user(self.dev2).action_hd_unit_complete()
        self.assertEqual(task.hd_state, "functional")

        # functional reject -> rework
        task.with_user(self.func).action_hd_func_reject()
        self.env["ribs.hd.rework"].with_user(self.func).with_context(default_task_id=task.id).create(
            {"task_id": task.id, "reason": "Totals are wrong"}).action_confirm()
        self.assertEqual(task.hd_state, "assigned")
        self.assertTrue(task.hd_is_rework)
        self.assertEqual(task.hd_rework_count, 1)
        self.assertEqual(task.hd_dev_hours, 0.0, "previous cycle hours archived")
        self.assertTrue(all(task.timesheet_ids.mapped("hd_past_cycle")))

        # rework start asks for a new estimate
        res = task.with_user(self.dev).action_hd_start()
        self.assertEqual(res["res_model"], "ribs.hd.assign")
        self.env["ribs.hd.assign"].with_user(self.dev).create({
            "task_id": task.id, "mode": "rework_start", "estimate_hours": 2.0,
            "expected_start": fields.Datetime.now()}).action_confirm()
        self.assertEqual(task.hd_state, "in_dev")
        self._backdate_segment(task, 0.5)
        self._complete_dev(task)
        self.assertEqual(task.hd_state, "testing")
        self.assertTrue(all(c.status == "pending" for c in task.hd_test_case_ids), "retest from scratch")
        self.assertEqual(task.timesheet_ids.filtered(lambda l: not l.hd_past_cycle).hd_work_phase, "rework")
        self._pass_unit_test(task)
        task.with_user(self.func).action_hd_func_approve()
        self.assertEqual(task.hd_state, "tested")

        # the test server step cannot be skipped
        with self.assertRaises(UserError):
            task.with_user(self.dev).action_hd_production()
        task.with_user(self.dev).action_hd_test_server()
        self.assertEqual(task.hd_state, "test_server")
        task.with_user(self.senior).action_hd_customer_accept()
        self.assertEqual(task.hd_state, "cus_accepted")
        # production is still pending: closing is refused
        with self.assertRaises(UserError):
            task.with_user(self.dev).action_hd_close()
        task.with_user(self.dev).action_hd_production()
        self.assertEqual(task.hd_state, "cus_production")
        self.assertTrue(task.hd_live_date)
        task.with_user(self.senior).action_hd_customer_accept()
        self.assertEqual(task.hd_state, "final")
        self.assertEqual(task.state, "1_done", "native task state follows the work status")

        # last work task closed -> ticket closed (done by a developer-level action)
        self.assertEqual(ticket.state, "1_done")
        self.assertIn(ticket.sla_status, ("met", "breached"))

        # customer got stage emails on the work task
        bodies = task.message_ids.filtered(lambda m: self.customer in m.partner_ids).mapped("subject")
        self.assertTrue(any("assigned" in (s or "") for s in bodies))
        self.assertTrue(any("test environment" in (s or "") for s in bodies))
        self.assertTrue(any("live" in (s or "") for s in bodies))

    def test_03_simple_activity(self):
        ticket = self._ticket("Simple")
        task = self._work_task(ticket, self.rtype_simple)
        self._assign(task, self.dev, hours=1.0)
        task.with_user(self.dev).action_hd_start()
        task.with_user(self.dev).action_hd_complete()
        self.assertEqual(task.hd_state, "deployed")
        with self.assertRaises(UserError):
            task.with_user(self.dev).action_hd_test_server()
        task.with_user(self.dev).action_hd_close()
        self.assertEqual(task.hd_state, "final")
        self.assertEqual(ticket.state, "1_done")

    def test_04_fix_activity_live_only(self):
        ticket = self._ticket("Fix")
        task = self._work_task(ticket, self.rtype_fix)
        self._assign(task, self.dev)
        task.with_user(self.dev).action_hd_start()
        self._complete_dev(task)
        self._pass_unit_test(task)
        task.with_user(self.func).action_hd_func_approve()
        with self.assertRaises(UserError):
            task.with_user(self.dev).action_hd_close()  # live update first
        task.with_user(self.dev).action_hd_production()
        # customer rejects on live -> rework
        task.with_user(self.senior).action_hd_customer_reject()
        self.env["ribs.hd.rework"].with_user(self.senior).create(
            {"task_id": task.id, "reason": "Still wrong on live"}).action_confirm()
        self.assertEqual(task.hd_state, "assigned")
        self.assertTrue(task.hd_is_rework)

    def test_05_reassign(self):
        ticket = self._ticket("Reassign")
        task = self._work_task(ticket, self.rtype_full)
        self._assign(task, self.dev)
        task.with_user(self.dev).action_hd_start()
        with self.assertRaises(UserError):
            task.with_user(self.tl).action_hd_reassign()  # timer still running
        self._backdate_segment(task, 1.0)
        task.with_user(self.dev).action_hd_pause()
        with self.assertRaises(UserError):
            self._assign(task, self.dev2, mode="reassign")  # reason required
        self._assign(task, self.dev2, mode="reassign", reason="Dev on leave")
        self.assertEqual(task.hd_developer_id, self.dev2)
        self.assertEqual(task.user_ids, self.dev2)
        self.assertEqual(task.hd_state, "assigned")
        self.assertEqual(task.hd_dev_hours, 0.0)
        self.assertEqual(task.hd_cycle_ids.mapped("kind"), ["development", "reassign"])
        self.assertAlmostEqual(task.hd_cycle_ids[0].dev_hours, 1.0, places=1)

    def test_06_one_running_timer_per_user(self):
        ticket = self._ticket("Timers")
        t1 = self._work_task(ticket, self.rtype_simple, "One")
        t2 = self._work_task(ticket, self.rtype_simple, "Two")
        self._assign(t1, self.dev)
        self._assign(t2, self.dev)
        t1.with_user(self.dev).action_hd_start()
        with self.assertRaises(UserError):
            t2.with_user(self.dev).action_hd_start()
        t1.with_user(self.dev).action_hd_pause()
        t2.with_user(self.dev).action_hd_start()
        with self.assertRaises(UserError):
            t1.with_user(self.dev).action_hd_resume()

    def test_07_long_running_timer_is_logged(self):
        """A timer forgotten for longer than 'days back allowed' still logs on pause."""
        self.company.ribs_ts_past_days = 2
        ticket = self._ticket("Old timer")
        task = self._work_task(ticket, self.rtype_simple)
        self._assign(task, self.dev)
        task.with_user(self.dev).action_hd_start()
        self._backdate_segment(task, 24 * 4)
        task.with_user(self.dev).action_hd_pause()
        self.assertTrue(task.hd_is_paused)
        self.assertAlmostEqual(task.hd_dev_hours, 96.0, places=0)

    def test_08_cancel_all_cancels_ticket(self):
        ticket = self._ticket("Cancel")
        task = self._work_task(ticket, self.rtype_simple)
        task.with_user(self.tl).action_hd_cancel()
        self.assertEqual(task.hd_state, "cancel")
        self.assertEqual(task.state, "1_canceled")
        self.assertEqual(ticket.state, "1_canceled")

    def test_09_closed_ticket_rejects_new_work(self):
        ticket = self._ticket("Closed")
        ticket.with_user(self.tl).action_hd_close_ticket()
        self.assertEqual(ticket.state, "1_done")
        with self.assertRaises(UserError):
            self._work_task(ticket, self.rtype_simple)
        with self.assertRaises(AccessError):
            self._ticket("Other").with_user(self.dev).action_hd_close_ticket()

    def test_10_crons(self):
        ticket = self._ticket("Crons")
        # delay alert
        late = self._work_task(ticket, self.rtype_simple, "Late")
        self._assign(late, self.dev, hours=1.0)
        late.with_user(self.dev).action_hd_start()
        late.sudo().hd_due_date = fields.Datetime.now() - timedelta(hours=5)
        # live follow-up auto close
        live = self._work_task(ticket, self.rtype_fix, "Live")
        self._assign(live, self.dev2)
        live.with_user(self.dev2).action_hd_start()
        self._complete_dev(live, unit=self.senior)  # hd_dev's timer still runs on "late"
        self._pass_unit_test(live)
        live.with_user(self.func).action_hd_func_approve()
        live.with_user(self.dev2).action_hd_production()
        live.sudo().hd_live_date = fields.Datetime.now() - timedelta(days=30)

        Task = self.env["project.task"]
        Task._cron_hd_delay_alerts()
        self.assertTrue(late.hd_delay_alert_sent)
        Task._cron_hd_customer_followup()
        self.assertEqual(live.hd_state, "final")
        Task._cron_hd_pending_digest()
        Task._cron_ribs_sla_monitor()

    def test_11_plan_tasks(self):
        dev_project = self.env["ribs.hd.dev.project"].with_user(self.tl).create({
            "name": "ERP Rollout", "project_id": self.project.id,
            "line_ids": [fields.Command.create({
                "module_id": self.env["ribs.hd.module"].create({"name": "Payroll"}).id,
                "planned_start": fields.Date.today(), "planned_end": fields.Date.today() + timedelta(days=10),
            })],
        })
        dev_project.action_approve()
        line = dev_project.line_ids
        wiz = self.env["ribs.hd.plan.tasks"].with_user(self.tl).create({
            "plan_line_id": line.id,
            "line_ids": [fields.Command.create({"name": "Salary rule", "developer_id": self.dev.id,
                                                "estimate_hours": 3.0, "expected_start": fields.Datetime.now()})],
        })
        wiz.action_create()
        self.assertTrue(line.ticket_id.is_ticket)
        self.assertFalse(line.ticket_id.hd_notify_customer)
        task = line.ticket_id.hd_work_task_ids
        self.assertEqual(task.hd_state, "assigned")
        self.assertEqual(line.status, "planned")
        self.assertEqual(dev_project.task_total, 1)

    def test_12_email_to_ticket(self):
        intake = self.env["ribs.ticket.intake"].create({
            "name": "Invoice print broken", "email_from": "it@acme.example", "body": "<p>Help</p>"})
        res = self.env["ribs.ticket.convert"].with_user(self.tl).create({
            "intake_id": intake.id, "project_id": self.project.id, "name": intake.name,
            "ticket_category": "bug", "ticket_priority": "high", "estimated_hours": 2.0,
        }).action_convert()
        ticket = self.env["project.task"].browse(res["res_id"])
        self.assertEqual(intake.state, "converted")
        self.assertTrue(ticket.is_ticket and ticket.ticket_ref)
        self.assertEqual(ticket.ticket_estimated_hours, 2.0)
        task = self._work_task(ticket, self.rtype_simple)
        self.assertEqual(task.partner_id, ticket.partner_id)

    # ------------------------------------------------------------------ enhancements
    def _stage(self, name):
        return self.project.type_ids.filtered(lambda s: s.name == name)

    def test_13_stage_and_allocated_time_follow_work(self):
        ticket = self._ticket("Stage")
        task = self._work_task(ticket, self.rtype_full)
        self.assertEqual(task.stage_id, self._stage("New"))
        self._assign(task, self.dev, hours=4.0)
        self.assertEqual(task.stage_id, self._stage("New"))
        self.assertEqual(task.allocated_hours, 4.0)
        task.with_user(self.dev).action_hd_start()
        self.assertEqual(task.stage_id, self._stage("In Progress"))
        self._complete_dev(task)
        task.with_user(self.dev2).hd_unit_estimate_hours = 1.0
        self.assertEqual(task.allocated_hours, 5.0, "development + unit test estimate")
        task.with_user(self.dev2).action_hd_unit_start()
        self.env["ribs.hd.rework"].with_user(self.dev2).create(
            {"task_id": task.id, "reason": "Fails"}).action_confirm()
        self.assertEqual(task.stage_id, self._stage("New"), "back to the developer's queue")
        self.env["ribs.hd.assign"].with_user(self.dev).create({
            "task_id": task.id, "mode": "rework_start", "estimate_hours": 2.0,
            "expected_start": fields.Datetime.now()}).action_confirm()
        self.assertEqual(task.allocated_hours, 6.0, "first estimate + rework estimate")
        self.assertEqual(task.stage_id, self._stage("In Progress"))
        other = self._work_task(ticket, self.rtype_simple)
        other.with_user(self.tl).action_hd_cancel()
        self.assertEqual(other.stage_id, self._stage("Cancelled"))
        self.assertEqual(other.state, "1_canceled", "stage change does not reopen")
        done = self._work_task(ticket, self.rtype_simple)
        self._assign(done, self.dev2, 1.0)
        done.with_user(self.dev2).action_hd_start()
        done.with_user(self.dev2).action_hd_complete()
        done.with_user(self.dev2).action_hd_close()
        self.assertEqual(done.stage_id, self._stage("Done"))
        self.assertEqual(done.state, "1_done")

    def test_14_admin_acts_on_behalf(self):
        ticket = self._ticket("Admin")
        task = self._work_task(ticket, self.rtype_full)
        self._assign(task, self.dev)
        task.with_user(self.admin).action_hd_start()
        self._backdate_segment(task, 1.0)
        task.with_user(self.admin).action_hd_pause()
        line = task.timesheet_ids
        self.assertEqual(line.user_id, self.dev, "time belongs to the developer, not the admin")
        self.assertEqual(line.employee_id.user_id, self.dev)
        self.assertTrue(any("on behalf of" in (m.body or "") for m in task.message_ids))
        with self.assertRaises(AccessError):
            task.with_user(self.dev2).action_hd_resume()  # other developers still blocked

    def test_15_timer_lines_are_locked(self):
        ticket = self._ticket("Locked")
        task = self._work_task(ticket, self.rtype_simple)
        self._assign(task, self.dev)
        task.with_user(self.dev).action_hd_start()
        self._backdate_segment(task, 1.0)
        task.with_user(self.dev).action_hd_pause()
        line = task.timesheet_ids
        self.assertTrue(line.hd_is_timer_line)
        with self.assertRaises(AccessError):
            line.with_user(self.dev).unit_amount = 5.0
        with self.assertRaises(AccessError):
            line.with_user(self.dev).unlink()
        line.with_user(self.dev).name = "Better description"  # description stays editable
        approver = new_test_user(self.env, login="hd_approver", name="Approver",
                                 groups="base.group_user,ribs_helpdesk_flow.group_hd_team_lead,"
                                        "hr_timesheet.group_hr_timesheet_approver")
        line.with_user(approver).unit_amount = 0.75            # team leader / approver corrects
        self.assertEqual(task.hd_dev_hours, 0.75)

    def test_16_manual_time_follows_status(self):
        ticket = self._ticket("Manual")
        task = self._work_task(ticket, self.rtype_full)
        employee = lambda u: self.env["hr.employee"].search([("user_id", "=", u.id)], limit=1)

        def log(user, hours=0.5):
            return self.env["account.analytic.line"].with_user(user).create({
                "name": "manual", "task_id": task.id, "project_id": self.project.id,
                "employee_id": employee(user).id, "unit_amount": hours})
        with self.assertRaises(UserError):
            log(self.dev)  # not assigned yet
        self._assign(task, self.dev)
        self.assertEqual(log(self.dev).hd_work_phase, "development")
        task.with_user(self.dev).action_hd_start()
        self._complete_dev(task)
        self.assertEqual(log(self.dev2).hd_work_phase, "unit_test")
        self._pass_unit_test(task)
        self.assertEqual(log(self.func).hd_work_phase, "functional_test")
        task.with_user(self.tl).action_hd_cancel()
        with self.assertRaises(UserError):
            log(self.dev)  # closed

    def test_17_forgotten_timer_paused_at_day_end(self):
        ticket = self._ticket("Overnight")
        task = self._work_task(ticket, self.rtype_simple)
        self._assign(task, self.dev)
        task.with_user(self.dev).action_hd_start()
        employee = self.env["hr.employee"].search([("user_id", "=", self.dev.id)], limit=1)
        tz = ZoneInfo(employee._ribs_tz())
        day = datetime.now(tz).date() - timedelta(days=1)
        while day.weekday() >= 5:
            day -= timedelta(days=1)
        start = datetime.combine(day, time(10, 0), tzinfo=tz)
        task.sudo().hd_segment_start = start.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        day_end = task._hd_day_end(employee, task.hd_segment_start)
        self.env["project.task"]._cron_hd_auto_pause()
        self.assertTrue(task.hd_is_paused)
        self.assertFalse(task.hd_segment_start)
        line = task.timesheet_ids
        self.assertEqual(line.hd_segment_end, day_end, "hours stop at the end of the working day")
        self.assertLess(line.unit_amount, 10.0)
        self.assertGreater(line.unit_amount, 0.0)
        # a timer started today within working hours is left alone
        task.with_user(self.dev).action_hd_resume()
        self.env["project.task"]._cron_hd_auto_pause()
        self.assertFalse(task.hd_is_paused)

    def test_18_customer_step_people_can_open_task(self):
        ticket = self._ticket("Acceptance")
        ticket.ticket_coordinator_id = self.senior
        task = self._work_task(ticket, self.rtype_full)
        self._assign(task, self.dev)
        task.with_user(self.dev).action_hd_start()
        self._complete_dev(task)
        self._pass_unit_test(task)
        task.with_user(self.func).action_hd_func_approve()
        task.with_user(self.dev).action_hd_test_server()
        self.assertIn(self.tl, task.user_ids, "ticket team lead / assigner")
        self.assertIn(self.senior, task.user_ids, "ticket coordinator")
        # the senior can now open the task under the "assigned only" rule and record the answer
        task.with_user(self.senior).read(["name", "hd_state"])
        task.with_user(self.senior).action_hd_customer_accept()
        self.assertEqual(task.hd_state, "cus_accepted")

    def test_19_one_customer_email_per_ticket(self):
        ticket = self._ticket("Mails")
        t1 = self._work_task(ticket, self.rtype_simple, "One")
        t2 = self._work_task(ticket, self.rtype_simple, "Two")

        def customer_mails(records, word):
            return records.message_ids.filtered(
                lambda m: self.customer in m.partner_ids and word in (m.subject or ""))
        self._assign(t1, self.dev)
        self._assign(t2, self.dev2)
        self.assertEqual(len(customer_mails(t1 | t2, "assigned")), 1, "one 'assigned' email per ticket")
        self.assertTrue(ticket.hd_customer_assigned_sent)
        for task, dev in ((t1, self.dev), (t2, self.dev2)):
            task.with_user(dev).action_hd_start()
            task.with_user(dev).action_hd_complete()
            task.with_user(dev).action_hd_close()
        self.assertEqual(ticket.state, "1_done")
        self.assertEqual(len(customer_mails(ticket, "closed")), 1, "one closing email for the ticket")
        self.assertFalse(customer_mails(t1 | t2, "closed"))
