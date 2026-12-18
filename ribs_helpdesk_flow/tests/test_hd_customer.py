"""Customer-facing features: SLA pause, reopen, email response links, contracts, dashboard,
workload check and rating."""
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged

from .test_hd_flow import TestHdFlow


@tagged("post_install", "-at_install", "ribs_helpdesk")
class TestHdCustomer(TestHdFlow):
    """Reuses the users / project / helpers of the flow tests (their tests run there)."""

    # the flow tests are inherited: skip re-running them here
    def __getattribute__(self, name):
        if name.startswith("test_") and name[5:7].isdigit() and int(name[5:7]) < 20:
            return lambda: None
        return super().__getattribute__(name)

    def _to_customer_step(self, ticket, rtype=None, name="Customer"):
        task = self._work_task(ticket, rtype or self.rtype_full, name)
        self._assign(task, self.dev)
        task.with_user(self.dev).action_hd_start()
        self._complete_dev(task)
        self._pass_unit_test(task)
        task.with_user(self.func).action_hd_func_approve()
        if task.hd_is_test_server:
            task.with_user(self.dev).action_hd_test_server()
        else:
            task.with_user(self.dev).action_hd_production()
        return task

    def test_20_sla_paused_while_waiting_for_customer(self):
        ticket = self._ticket("SLA pause")
        deadline = ticket.sla_deadline
        task = self._to_customer_step(ticket)
        self.assertEqual(task.hd_state, "test_server")
        self.assertTrue(ticket.sla_paused_since)
        self.assertEqual(ticket.sla_status, "paused")
        # the deadline passes while paused: no breach, no escalation
        ticket.sudo().sla_start_dt = fields.Datetime.now() - timedelta(days=30)
        self.env["project.task"]._cron_ribs_sla_monitor()
        self.assertEqual(ticket.sla_status, "paused")
        self.assertFalse(ticket.sla_breach_sent)
        ticket.sudo().write({"sla_start_dt": fields.Datetime.now(), "sla_breach_sent": False})
        # customer accepts on test: back to the team -> clock runs again, waiting time added
        task.with_user(self.senior).action_hd_customer_accept()
        self.assertFalse(ticket.sla_paused_since)
        self.assertNotEqual(ticket.sla_status, "paused")
        self.assertGreaterEqual(ticket.sla_deadline, deadline)

    def test_21_reopen_ticket(self):
        ticket = self._ticket("Reopen")
        ticket.with_user(self.tl).action_hd_close_ticket()
        with self.assertRaises(AccessError):
            ticket.with_user(self.dev).action_hd_reopen_ticket()
        res = self.env["ribs.hd.reopen"].with_user(self.tl).create({
            "ticket_id": ticket.id, "reason": "Customer reports it again", "create_task": True}).action_confirm()
        self.assertEqual(ticket.state, "01_in_progress")
        self.assertFalse(ticket.sla_done_dt)
        self.assertEqual(res["res_model"], "ribs.hd.create.task", "goes on to the follow-up task")
        self._work_task(ticket, self.rtype_simple, "Follow-up")  # allowed again
        self.assertTrue(any("reopened" in (m.body or "") for m in ticket.message_ids))

    def test_22_test_password_cleared_when_closed(self):
        ticket = self._ticket("Password")
        task = self._to_customer_step(ticket, self.rtype_fix)
        self.assertEqual(task.sudo().hd_test_password, "secret")
        task.with_user(self.senior).action_hd_customer_accept()
        self.assertEqual(task.hd_state, "final")
        self.assertFalse(task.sudo().hd_test_password)

    def test_23_customer_answers_through_email_link(self):
        ticket = self._ticket("Link")
        task = self._to_customer_step(ticket, name="Accept me")
        mail = task.message_ids.filtered(lambda m: self.customer in m.partner_ids and "test environment" in (m.subject or ""))
        self.assertIn("/helpdesk/response/%s?token=" % task.id, mail.body)
        task._hd_record_customer_response(True)
        self.assertEqual(task.hd_state, "cus_accepted")
        self.assertTrue(task.message_ids.filtered(lambda m: m.author_id == self.customer))
        other = self._to_customer_step(ticket, name="Reject me")
        other._hd_record_customer_response(False, "Totals wrong")
        self.assertEqual(other.hd_state, "assigned")
        self.assertTrue(other.hd_is_rework)
        self.assertIn("Totals wrong", other.hd_rework_reason)
        self.assertFalse(task._hd_record_customer_response(True), "answer only once per step")

    def test_24_customer_reply_becomes_todo(self):
        ticket = self._ticket("Reply")
        task = self._to_customer_step(ticket)
        task.message_post(body="Looks good", author_id=self.customer.id, message_type="email",
                          subtype_xmlid="mail.mt_comment")
        acts = task.activity_ids.filtered(lambda a: "Customer replied" in (a.summary or ""))
        self.assertTrue(acts)
        self.assertIn(acts.user_id, self.tl)

    def test_24b_reply_on_closed_ticket_without_team_lead(self):
        ticket = self._ticket("Closed reply")
        ticket.sudo().write({"ticket_team_lead_id": False, "ticket_coordinator_id": False,
                             "user_ids": [(6, 0, self.dev2.ids)]})
        ticket.sudo().action_hd_close_ticket()
        ticket.message_post(body="One more thing", author_id=self.customer.id, message_type="email",
                            subtype_xmlid="mail.mt_comment")
        acts = ticket.activity_ids.filtered(lambda a: "closed ticket" in (a.summary or ""))
        self.assertEqual(acts.user_id, self.dev2, "falls back to the ticket assignee")

    def test_29_timer_lines_show_start_end_time(self):
        Line = self.env["account.analytic.line"]
        if "date_start" not in Line._fields:
            self.skipTest("project_task_timer not installed")
        ticket = self._ticket("Start end")
        task = self._work_task(ticket, self.rtype_simple)
        self._assign(task, self.dev)
        task.with_user(self.dev).action_hd_start()
        self._backdate_segment(task, 1.5)
        task.with_user(self.dev).action_hd_pause()
        line = task.sudo().timesheet_ids
        self.assertEqual(len(line), 1)
        self.assertEqual(line.date_start, line.hd_segment_start)
        self.assertEqual(line.date_end, line.hd_segment_end)
        self.assertAlmostEqual(line.unit_amount, 1.5, places=2)
        with self.assertRaises(AccessError):
            line.with_user(self.dev).write({"date_end": line.date_end + timedelta(hours=3)})
        # older lines without Start / End are filled by the upgrade step
        self.env.cr.execute("UPDATE account_analytic_line SET date_start = NULL, date_end = NULL WHERE id = %s", [line.id])
        line.invalidate_recordset()
        Line._hd_backfill_timer_times()
        self.assertEqual(line.date_start, line.hd_segment_start)

    def test_25_support_contract_hours(self):
        contract = self.env["ribs.hd.support.contract"].with_user(self.tl).create({
            "name": "AMC 2026", "partner_id": self.customer.id, "hours_purchased": 10.0,
            "date_start": fields.Date.today() - timedelta(days=30), "alert_pct": 10.0})
        ticket = self._ticket("Contract")
        self.assertEqual(ticket.hd_contract_id, contract)
        task = self._work_task(ticket, self.rtype_simple)
        self._assign(task, self.dev)
        task.with_user(self.dev).action_hd_start()
        self._backdate_segment(task, 2.0)
        task.with_user(self.dev).action_hd_pause()
        contract.invalidate_recordset()
        self.assertAlmostEqual(contract.hours_used, 2.0, places=1)
        self.assertAlmostEqual(contract.hours_remaining, 8.0, places=1)
        self.assertEqual(contract.status, "low")
        self.env["ribs.hd.support.contract"]._cron_hd_contract_alerts()
        self.assertTrue(contract.alert_sent)

    def test_26_team_dashboard(self):
        ticket = self._ticket("Dashboard")
        t1 = self._work_task(ticket, self.rtype_simple, "One")
        t2 = self._work_task(ticket, self.rtype_simple, "Two")
        self._assign(t1, self.dev)
        self._assign(t2, self.dev)
        t2.sudo().hd_due_date = fields.Datetime.now() - timedelta(days=1)
        self.env.flush_all()
        row = self.env["ribs.hd.dev.stats"].with_user(self.tl).search([("developer_id", "=", self.dev.id)])
        self.assertEqual(row.open_count, 2)
        self.assertEqual(row.assigned_count, 2)
        self.assertEqual(row.overdue_count, 1)
        self.assertIn(t2, self.env["project.task"].search(row.action_overdue_tasks()["domain"]))

    def test_27_workload_warning_when_assigning(self):
        ticket = self._ticket("Load")
        t1 = self._work_task(ticket, self.rtype_simple, "Busy")
        self._assign(t1, self.dev, hours=8.0)
        t2 = self._work_task(ticket, self.rtype_simple, "New")
        wiz = self.env["ribs.hd.assign"].with_user(self.tl).create({
            "task_id": t2.id, "mode": "assign", "developer_id": self.dev.id, "estimate_hours": 4.0,
            "expected_start": fields.Datetime.now()})
        self.assertIn("1 open task", wiz.load_info)
        self.assertTrue(wiz.load_warning, "overlapping due dates")
        wiz.developer_id = self.dev2
        self.assertFalse(wiz.load_warning)

    def test_28_rating_link_in_closing_email(self):
        ticket = self._ticket("Rating")
        task = self._work_task(ticket, self.rtype_simple)
        self._assign(task, self.dev)
        task.with_user(self.dev).action_hd_start()
        task.with_user(self.dev).action_hd_complete()
        task.with_user(self.dev).action_hd_close()
        mail = ticket.message_ids.filtered(lambda m: self.customer in m.partner_ids and "closed" in (m.subject or ""))
        self.assertIn("/rate/", mail.body)
        self.assertTrue(ticket.sudo().rating_ids, "rating request prepared for the customer")


@tagged("post_install", "-at_install", "ribs_helpdesk")
class TestHdResponsePage(HttpCase):

    def test_response_page(self):
        project = self.env["project.project"].create({"name": "Resp", "is_ticket_project": True})
        ticket = self.env["project.task"].create({"name": "T", "project_id": project.id, "ticket_category": "bug"})
        task = self.env["project.task"].create({
            "name": "W", "project_id": project.id, "parent_id": ticket.id, "hd_is_work_task": True})
        task.sudo().write({"hd_state": "test_server"})
        token = task._portal_ensure_token()
        self.authenticate(None, None)  # anonymous session bound to this database (several DBs match dbfilter)
        res = self.url_open(f"/helpdesk/response/{task.id}?token={token}&answer=reject")
        self.assertEqual(res.status_code, 200)
        self.assertIn("What should be changed", res.text)
        res = self.url_open(f"/helpdesk/response/{task.id}?token=wrong")
        self.assertEqual(res.status_code, 404)
        # the customer submits the change request
        res = self.url_open(f"/helpdesk/response/{task.id}", data={
            "token": token, "answer": "reject", "reason": "Wrong totals",
            "csrf_token": self.csrf_token()})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(task.hd_is_rework)
        self.assertEqual(task.hd_state, "assigned")
