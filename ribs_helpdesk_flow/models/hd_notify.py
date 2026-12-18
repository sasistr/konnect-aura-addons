"""Work task notifications: customer stage mails, delay alerts, live follow-up, pending digests."""
import logging
from collections import defaultdict
from datetime import timedelta
from zoneinfo import ZoneInfo

from markupsafe import Markup, escape

from odoo import SUPERUSER_ID, api, fields, models

from odoo.addons.ribs_ticket_sla.models.common import fmt_dt, to_aware_utc, to_naive_utc

_logger = logging.getLogger(__name__)
CUSTOMER_STATES_N = ("test_server", "cus_production")

CUSTOMER_TEMPLATES = {
    "assigned": "ribs_helpdesk_flow.mail_tmpl_customer_assigned",
    "test_server": "ribs_helpdesk_flow.mail_tmpl_customer_test_server",
    "live": "ribs_helpdesk_flow.mail_tmpl_customer_live",
    "reminder": "ribs_helpdesk_flow.mail_tmpl_customer_reminder",
    "auto_closed": "ribs_helpdesk_flow.mail_tmpl_customer_auto_closed",
    "closed": "ribs_helpdesk_flow.mail_tmpl_customer_closed",
    "ticket_closed": "ribs_helpdesk_flow.mail_tmpl_customer_ticket_closed",
}


class ProjectTask(models.Model):
    _inherit = "project.task"

    hd_notify_customer = fields.Boolean(
        "Email Customer at Each Stage", default=True,
        help="Untick for internal tickets: no stage emails to the customer.")
    hd_delay_alert_sent = fields.Boolean(copy=False)
    hd_unit_alert_sent = fields.Boolean(copy=False)
    hd_func_alert_sent = fields.Boolean(copy=False)
    hd_func_requested = fields.Datetime("Functional Approval Requested", copy=False, readonly=True)
    hd_live_reminder_sent = fields.Boolean(copy=False)
    hd_customer_assigned_sent = fields.Boolean(
        "Customer Told Work Started", copy=False,
        help="Ticket: the customer received the 'assigned to a developer' email (sent once per ticket).")

    # ------------------------------------------------------------------ write hooks
    def write(self, vals):
        if "hd_due_date" in vals:
            vals = dict(vals, hd_delay_alert_sent=False)
        if vals.get("hd_state") == "testing":
            vals = dict(vals, hd_unit_alert_sent=False)
        if vals.get("hd_state") == "functional":
            vals = dict(vals, hd_func_alert_sent=False, hd_func_requested=fields.Datetime.now())
        if vals.get("hd_state") == "cus_production":
            vals = dict(vals, hd_live_reminder_sent=False)
        old = {t.id: t.hd_state for t in self} if "hd_state" in vals else {}
        res = super().write(vals)
        if old:
            for task in self.filtered("hd_is_work_task"):
                before, after = old.get(task.id), task.hd_state
                if before == after:
                    continue
                if after == "test_server":
                    task._hd_customer_mail("test_server")
                elif after == "cus_production":
                    task._hd_customer_mail("live")
        if "hd_developer_id" in vals and vals.get("hd_state") == "assigned" and not self.env.context.get("hd_no_assign_mail"):
            for task in self.filtered(lambda t: t.hd_is_work_task and t.hd_developer_id and not t.hd_is_rework):
                # one "work has started" email per ticket, not one per work task
                ticket = task.parent_id.sudo()
                if ticket and ticket.hd_customer_assigned_sent:
                    continue
                if task._hd_customer_mail("assigned") and ticket:
                    ticket.hd_customer_assigned_sent = True
        return res

    def _hd_check_close_ticket(self):
        """When the ticket closes (all work done), the customer gets one closing email for
        the whole ticket instead of one per work task (not after an automatic close,
        which already sent its own email)."""
        before = {t.id: t.state for t in self}
        res = super()._hd_check_close_ticket()
        if not self.env.context.get("hd_auto_closed"):
            for ticket in self:
                if before.get(ticket.id) != "1_done" and ticket.state == "1_done":
                    ticket._hd_customer_mail("ticket_closed")
        return res

    # ------------------------------------------------------------------ mail helpers
    def _hd_customer(self):
        self.ensure_one()
        return self.partner_id or self.parent_id.partner_id

    def _hd_customer_mail(self, kind):
        """Render the stage template and post it to the customer (+ staff copy)."""
        self.ensure_one()
        company = self.company_id or self.env.company
        ticket = self.parent_id or self
        customer = self._hd_customer()
        if not (company.hd_customer_mail_enabled and ticket.hd_notify_customer and customer and customer.email):
            return False
        template = self.env.ref(CUSTOMER_TEMPLATES[kind], raise_if_not_found=False)
        if not template:
            return False
        template = template.sudo()
        subject = template._render_field("subject", self.ids)[self.id]
        body = template._render_field("body_html", self.ids, engine="qweb")[self.id]
        if kind in ("test_server", "live", "reminder"):
            body = Markup(body) + self.sudo()._hd_response_buttons()
        elif kind == "ticket_closed":
            body = Markup(body) + self.sudo()._hd_rating_links(customer)
        partners = customer | company.hd_staff_copy_user_ids.partner_id
        self.sudo().message_post(body=body, subject=subject, partner_ids=partners.ids,
                                 subtype_xmlid="mail.mt_comment", message_type="comment")
        return True

    # ------------------------------------------------------------------ customer response / rating
    def _hd_response_url(self):
        self.ensure_one()
        return f"{self.get_base_url()}/helpdesk/response/{self.id}?token={self._portal_ensure_token()}"

    def _hd_response_buttons(self):
        """Accept / Request changes buttons for the customer (signed link, no login)."""
        self.ensure_one()
        url = self._hd_response_url()
        btn = ("display:inline-block;padding:8px 16px;margin:4px 8px 4px 0;border-radius:4px;"
               "color:#fff;text-decoration:none;font-weight:bold;background:%s")
        return Markup(
            "<p style='margin-top:16px'>%s</p><p>"
            "<a href='%s&amp;answer=accept' style='%s'>%s</a>"
            "<a href='%s&amp;answer=reject' style='%s'>%s</a></p>") % (
            self.env._("Please let us know:"),
            url, btn % "#16a34a", self.env._("Accept the change"),
            url, btn % "#dc2626", self.env._("Request changes"))

    def _hd_rating_links(self, partner):
        """How satisfied are you? links (Odoo rating) in the ticket closing email."""
        self.ensure_one()
        token = self._rating_get_access_token(partner)
        base = self.get_base_url()
        cells = "".join(
            f"<a href='{base}/rate/{token}/{value}' style='display:inline-block;margin-right:12px;"
            f"padding:6px 12px;border:1px solid #d1d5db;border-radius:4px;text-decoration:none;color:#111'>"
            f"{escape(label)}</a>"
            for value, label in ((5, self.env._("Satisfied")), (3, self.env._("Okay")), (1, self.env._("Dissatisfied"))))
        return Markup("<p style='margin-top:16px'>%s</p><p>%s</p>") % (
            self.env._("How satisfied are you with our support on this ticket?"), Markup(cells))

    def _hd_record_customer_response(self, accept, reason=None):
        """Customer answered through the email link: same effect as the Senior's buttons,
        recorded by OdooBot and signed by the customer in the chatter."""
        self.ensure_one()
        bot = self.with_user(SUPERUSER_ID).sudo().with_context(hd_customer_response=True)
        customer = self._hd_customer()
        if self.hd_state not in CUSTOMER_STATES_N:
            return False
        text = (self.env._("Customer accepted the change (email link).") if accept
                else self.env._("Customer requested changes (email link): %s", reason or "-"))
        bot.message_post(body=Markup("<p>%s</p>") % text, author_id=customer.id or False,
                         subtype_xmlid="mail.mt_note")
        if accept:
            bot.action_hd_customer_accept()
        else:
            self.env["ribs.hd.rework"].with_user(SUPERUSER_ID).sudo().create(
                {"task_id": self.id, "reason": reason or self.env._("Changes requested by the customer")}).action_confirm()
        return True

    def _message_post_after_hook(self, message):
        """A customer email on a work task waiting for their answer, or on a closed ticket,
        becomes a to-do for the people who handle it."""
        res = super()._message_post_after_hook(message)
        if self.env.context.get("hd_customer_response") or message.message_type != "email":
            return res
        for task in self:
            customer = task._hd_customer()
            if not customer or message.author_id.commercial_partner_id != customer.commercial_partner_id:
                continue
            if task.hd_is_work_task and task.hd_state in CUSTOMER_STATES_N:
                ticket = task.parent_id
                candidates = [task.hd_assigned_by_id | ticket.ticket_team_lead_id, ticket.ticket_coordinator_id,
                              ticket.user_ids, ticket.create_uid]
                summary = self.env._("Customer replied: record acceptance / rejection")
            elif task.is_ticket and task.state in ("1_done", "1_canceled"):
                candidates = [task.ticket_team_lead_id | task.ticket_coordinator_id, task.user_ids,
                              task.hd_work_task_ids.hd_assigned_by_id, task.create_uid]
                summary = self.env._("Customer wrote on a closed ticket: reopen?")
            else:
                continue
            # first who is filled in: team lead / coordinator, else assignees, else the creator
            users = next((c for c in (c.filtered(lambda u: u.active and not u.share) for c in candidates) if c),
                         self.env["res.users"])
            for user in users[:2]:
                task.sudo().activity_schedule("mail.mail_activity_data_todo", user_id=user.id, summary=summary)
        return res

    @api.model
    def _hd_mail_users(self, users, subject, html):
        partners = users.filtered(lambda u: u.active).partner_id.filtered("email")
        if partners:
            self.env["mail.mail"].sudo().create({
                "subject": subject, "body_html": html, "auto_delete": True,
                "email_to": ",".join(partners.mapped("email_formatted")),
            })

    def _hd_alert_users(self):
        self.ensure_one()
        company = self.company_id or self.env.company
        ticket = self.parent_id
        return (company.hd_alert_user_ids or (ticket.ticket_team_lead_id | ticket.ticket_coordinator_id)
                or self.project_id.user_id)

    def _hd_alert(self, subject, text):
        self.ensure_one()
        self.sudo().message_post(body=Markup("<p><b>%s</b> %s</p>") % (subject, text), subtype_xmlid="mail.mt_note")
        self._hd_notify(self._hd_alert_users(), subject, text)

    # ------------------------------------------------------------------ crons
    @api.model
    def _cron_hd_delay_alerts(self):
        """Every 30 min, once per task and cycle:
        - development running past due date + grace,
        - unit test running past its estimate + grace,
        - functional approval waiting longer than its grace."""
        now = fields.Datetime.now()
        tasks = self.sudo().search([("hd_is_work_task", "=", True), ("hd_state", "in", ("in_dev", "testing", "functional"))])
        for task in tasks:
            company = task.company_id or self.env.company
            try:
                with self.env.cr.savepoint():
                    if (task.hd_state == "in_dev" and not task.hd_is_paused and not task.hd_delay_alert_sent
                            and task.hd_due_date and now > task.hd_due_date + timedelta(hours=company.hd_delay_grace_hours)):
                        task._hd_alert(self.env._("Task delay: %s", task.hd_ref), self.env._(
                            "%(dev)s is still developing; due date %(due)s has passed (estimate %(e).2f h, logged %(l).2f h).",
                            dev=task.hd_developer_id.name, due=fmt_dt(self.env, task.hd_due_date), e=task.hd_estimate_hours, l=task.hd_dev_hours))
                        task.hd_delay_alert_sent = True
                    elif (task.hd_state == "testing" and task.hd_unit_start and not task.hd_unit_alert_sent
                          and task.hd_unit_estimate_hours
                          and task.hd_unit_test_hours + (((now - task.hd_segment_start).total_seconds() / 3600) if task.hd_segment_start else 0)
                          > task.hd_unit_estimate_hours + company.hd_delay_grace_hours):
                        task._hd_alert(self.env._("Unit test delay: %s", task.hd_ref), self.env._(
                            "%(t)s is unit testing longer than the estimate of %(e).2f h.",
                            t=task.hd_unit_tester_id.name, e=task.hd_unit_estimate_hours))
                        task.hd_unit_alert_sent = True
                    elif (task.hd_state == "functional" and not task.hd_func_alert_sent and task.hd_func_requested
                          and now > task.hd_func_requested + timedelta(hours=company.hd_func_grace_hours)):
                        task._hd_alert(self.env._("Functional approval pending: %s", task.hd_ref), self.env._(
                            "Waiting for %(t)s to approve the functional test since %(d)s.",
                            t=task.hd_functional_tester_id.name, d=fmt_dt(self.env, task.hd_func_requested)))
                        task.hd_func_alert_sent = True
            except Exception:
                _logger.exception("Delay alert failed for task %s", task.id)

    def _hd_day_end(self, employee, start):
        """End of the employee's working day that contains `start` (naive UTC). Work started
        after hours or on a day off runs until local midnight."""
        self.ensure_one()
        tz = ZoneInfo(employee._ribs_tz())
        local = to_aware_utc(start).astimezone(tz)
        day_start = local.replace(hour=0, minute=0, second=0, microsecond=0)
        midnight = day_start + timedelta(days=1)
        calendar = employee.resource_calendar_id or (self.company_id or self.env.company).resource_calendar_id
        last_end = None
        if calendar and employee.resource_id:
            resource = employee.resource_id
            intervals = calendar.with_company(employee.company_id)._work_intervals_batch(
                day_start, midnight, resources_per_tz=resource._get_resources_per_tz())[resource.id]
            ends = [e for _s, e, _m in intervals]
            last_end = max(ends) if ends else None
        cap = last_end if last_end and last_end > local else midnight
        return to_naive_utc(cap)

    @api.model
    def _cron_hd_auto_pause(self):
        """Every 30 min: a timer still running after the end of the person's working day
        (+ grace) is paused automatically; the hours stop at the end of the working day."""
        now = fields.Datetime.now()
        tasks = self.sudo().search([("hd_is_work_task", "=", True), ("hd_segment_start", "!=", False),
                                    ("hd_state", "in", ("in_dev", "testing"))])
        for task in tasks:
            company = task.company_id or self.env.company
            if not company.hd_auto_pause_enabled:
                continue
            try:
                with self.env.cr.savepoint():
                    user = task._hd_timer_user()
                    employee = task._hd_employee(user)
                    cap = max(task._hd_day_end(employee, task.hd_segment_start), task.hd_segment_start)
                    if now < cap + timedelta(hours=company.hd_auto_pause_grace_hours or 0.0):
                        continue
                    lines = task._hd_stop_timer(end=cap)
                    task.write({"hd_is_paused": True, "hd_segment_start": False})
                    hours = sum(lines.mapped("unit_amount"))
                    text = self.env._("Timer paused automatically at the end of the working day "
                                      "(%(h).2f h logged up to %(end)s). Press Resume when you continue.",
                                      h=hours, end=fmt_dt(self.env, cap, user.partner_id))
                    task._hd_note(text)
                    task._hd_notify(user, self.env._("Timer paused: %s", task.hd_ref), text)
            except Exception:
                _logger.exception("Auto-pause failed for task %s", task.id)

    @api.model
    def _cron_hd_customer_followup(self):
        """Daily: after the production update, remind the customer after N days and
        close automatically after M days without an answer (counted from the live date)."""
        now = fields.Datetime.now()
        for task in self.sudo().search([("hd_is_work_task", "=", True), ("hd_state", "=", "cus_production"),
                                        ("hd_live_date", "!=", False)]):
            company = task.company_id or self.env.company
            try:
                with self.env.cr.savepoint():
                    age = now - task.hd_live_date
                    if company.hd_live_close_days and age >= timedelta(days=company.hd_live_close_days):
                        task._hd_customer_mail("auto_closed")
                        task.with_context(hd_auto_closed=True).write({"hd_state": "final"})
                        task._hd_note(self.env._("Closed automatically: no customer answer %s days after the live update.",
                                                 company.hd_live_close_days))
                    elif (company.hd_live_reminder_days and not task.hd_live_reminder_sent
                          and age >= timedelta(days=company.hd_live_reminder_days)):
                        if task._hd_customer_mail("reminder"):
                            task.hd_live_reminder_sent = True
            except Exception:
                _logger.exception("Customer follow-up failed for task %s", task.id)

    @api.model
    def _cron_hd_pending_digest(self):
        """Daily: overdue work per developer, unit tester and functional tester,
        plus an overview to the configured users."""
        now = fields.Datetime.now()
        for company in self.env["res.company"].search([]):
            limit = now - timedelta(days=company.hd_pending_days or 0)
            base = [("hd_is_work_task", "=", True), ("company_id", "=", company.id)]
            dev_tasks = self.sudo().search(base + [("hd_state", "in", ("assigned", "in_dev")), ("hd_due_date", "!=", False),
                                                   ("hd_due_date", "<=", limit)])
            unit_tasks = self.sudo().search(base + [("hd_state", "=", "testing")])
            func_tasks = self.sudo().search(base + [("hd_state", "=", "functional")])
            per_user = defaultdict(lambda: self.browse())
            for t in dev_tasks:
                per_user[t.hd_developer_id] |= t
            for t in unit_tasks:
                per_user[t.hd_unit_tester_id] |= t
            for t in func_tasks:
                per_user[t.hd_functional_tester_id] |= t
            for user, tasks in per_user.items():
                if user:
                    self._hd_mail_users(user, self.env._("Your pending tasks: %s", len(tasks)), self._hd_task_table(tasks, now))
            everything = dev_tasks | unit_tasks | func_tasks
            if everything and company.hd_pending_report_user_ids:
                self._hd_mail_users(company.hd_pending_report_user_ids,
                                    self.env._("Pending work tasks report - %(n)s task(s) - %(c)s", n=len(everything), c=company.name),
                                    self._hd_task_table(everything, now, with_people=True))

    @api.model
    def _hd_task_table(self, tasks, now, with_people=False):
        state_label = dict(self._fields["hd_state"]._description_selection(self.env))
        rows = []
        for t in tasks.sorted(lambda r: (r.hd_due_date or now)):
            delay = (now - t.hd_due_date).days if t.hd_due_date and t.hd_due_date < now else 0
            people = f"<td style='padding:4px 8px'>{escape(t.hd_developer_id.name or '')}</td>" if with_people else ""
            rows.append(
                f"<tr><td style='padding:4px 8px'>{escape(t.hd_ref or '')}</td><td style='padding:4px 8px'>{escape(t.name)}</td>"
                f"<td style='padding:4px 8px'>{escape(t.project_id.name or '')}</td>{people}"
                f"<td style='padding:4px 8px'>{escape(fmt_dt(self.env, t.hd_due_date))}</td>"
                f"<td style='padding:4px 8px;text-align:right'>{delay}</td>"
                f"<td style='padding:4px 8px'>{escape(state_label.get(t.hd_state, ''))}</td></tr>")
        head = "<th style='padding:4px 8px'>Developer</th>" if with_people else ""
        return Markup("<table border='1' style='border-collapse:collapse'><tr style='background:#f3f4f6'>"
                      "<th style='padding:4px 8px'>Task</th><th style='padding:4px 8px'>Title</th><th style='padding:4px 8px'>Project</th>"
                      + head + "<th style='padding:4px 8px'>Due</th><th style='padding:4px 8px'>Days late</th>"
                      "<th style='padding:4px 8px'>Status</th></tr>" + "".join(rows) + "</table>")
