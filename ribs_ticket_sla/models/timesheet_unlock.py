from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError


class TimesheetUnlockRequest(models.Model):
    _name = "ribs.timesheet.unlock.request"
    _description = "Timesheet Unlock Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "request_date desc, id desc"

    name = fields.Char(compute="_compute_name", store=True)
    employee_id = fields.Many2one(
        "hr.employee", required=True, tracking=True, index=True,
        default=lambda self: self.env.user.employee_id)
    employee_user_id = fields.Many2one(related="employee_id.user_id", store=True, string="Employee User")
    company_id = fields.Many2one(related="employee_id.company_id", store=True)
    request_date = fields.Datetime(default=fields.Datetime.now, required=True, readonly=True)
    reason = fields.Text("Justification", required=True)
    approver_id = fields.Many2one(
        "res.users", "Approver", compute="_compute_approver", store=True, readonly=False, tracking=True,
        domain=[("share", "=", False)])
    state = fields.Selection([
        ("draft", "Draft"),
        ("pending", "Pending Approval"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ], default="draft", required=True, tracking=True, index=True)
    decided_by_id = fields.Many2one("res.users", "Decided By", readonly=True)
    decided_date = fields.Datetime(readonly=True)
    unlocked_until = fields.Datetime(readonly=True)
    missing_days = fields.Integer(compute="_compute_lock_info")
    is_locked = fields.Boolean("Currently Locked", compute="_compute_lock_info")
    can_decide = fields.Boolean(compute="_compute_can_decide")

    @api.depends("employee_id", "request_date")
    def _compute_name(self):
        for rec in self:
            rec.name = self.env._("Unlock request - %s", rec.employee_id.name or "")

    @api.depends("employee_id")
    def _compute_approver(self):
        for rec in self:
            if not rec.approver_id and rec.employee_id:
                rec.approver_id = rec.employee_id.sudo()._ribs_approver_users()[:1]

    @api.depends("employee_id")
    def _compute_lock_info(self):
        for rec in self:
            emp = rec.employee_id.sudo()
            rec.missing_days = emp.timesheet_missing_days
            rec.is_locked = emp.is_timesheet_locked

    @api.depends_context("uid")
    def _compute_can_decide(self):
        for rec in self:
            rec.can_decide = rec._ribs_user_can_decide()

    def _ribs_user_can_decide(self):
        self.ensure_one()
        user = self.env.user
        if self.env.su:
            return True
        if user == self.employee_id.user_id:
            return False  # nobody approves their own unlock, administrators included
        return (user == self.approver_id
                or user == self.employee_id.parent_id.user_id
                or user.has_group("ribs_ticket_sla.group_ticket_coordinator")
                or user.has_group("hr_timesheet.group_hr_timesheet_approver")
                or user.has_group("base.group_system"))

    def action_submit(self):
        for rec in self:
            if rec.state != "draft":
                continue
            if not rec.approver_id:
                raise UserError(self.env._("Please choose an approver (your Team Lead / Manager)."))
            rec.state = "pending"
            rec.activity_schedule(
                "mail.mail_activity_data_todo", user_id=rec.approver_id.id,
                summary=self.env._("Approve timesheet unlock"),
                note=self.env._("%(emp)s asks to unlock the timesheet: %(reason)s",
                                emp=rec.employee_id.name, reason=rec.reason))
            rec.message_post(body=Markup("<p>%s</p>") % self.env._("Unlock requested."),
                             partner_ids=rec.approver_id.partner_id.ids, subtype_xmlid="mail.mt_comment")

    def _check_decider(self):
        for rec in self:
            if not rec._ribs_user_can_decide():
                raise AccessError(self.env._("Only the approver, the employee's manager or a Team Lead can decide on this request."))

    def action_approve(self):
        self._check_decider()
        for rec in self.filtered(lambda r: r.state in ("draft", "pending")):
            rec.employee_id.sudo()._ribs_unlock(request=rec)
            rec.write({
                "state": "approved", "decided_by_id": self.env.uid, "decided_date": fields.Datetime.now(),
                "unlocked_until": rec.employee_id.sudo().unlock_grace_until,
            })
            rec.activity_feedback(["mail.mail_activity_data_todo"])
            if rec.employee_user_id:
                rec.message_post(
                    body=Markup("<p>%s</p>") % self.env._(
                        "Approved: your timesheet is unlocked for %(h)s hours. Please complete the missing entries.",
                        h=rec.employee_id.company_id.ribs_unlock_grace_hours or 24),
                    partner_ids=rec.employee_user_id.partner_id.ids, subtype_xmlid="mail.mt_comment")

    def action_reject(self):
        self._check_decider()
        for rec in self.filtered(lambda r: r.state in ("draft", "pending")):
            rec.write({"state": "rejected", "decided_by_id": self.env.uid, "decided_date": fields.Datetime.now()})
            rec.activity_unlink(["mail.mail_activity_data_todo"])
            if rec.employee_user_id:
                rec.message_post(body=Markup("<p>%s</p>") % self.env._("Your unlock request was rejected."),
                                 partner_ids=rec.employee_user_id.partner_id.ids, subtype_xmlid="mail.mt_comment")


class TimesheetLockLog(models.Model):
    _name = "ribs.timesheet.lock.log"
    _description = "Timesheet Lock Incident"
    _order = "lock_date desc, id desc"

    employee_id = fields.Many2one("hr.employee", required=True, index=True, ondelete="cascade")
    company_id = fields.Many2one("res.company")
    lock_date = fields.Datetime(default=fields.Datetime.now, required=True)
    last_timesheet_date = fields.Date()
    missing_days = fields.Integer()
    state = fields.Selection([("locked", "Locked"), ("unlocked", "Unlocked")], default="locked", required=True)
    unlock_date = fields.Datetime()
    request_id = fields.Many2one("ribs.timesheet.unlock.request", "Unlock Request")
    locked_hours = fields.Float("Hours Locked", compute="_compute_locked_hours", store=True)

    @api.depends("lock_date", "unlock_date")
    def _compute_locked_hours(self):
        for rec in self:
            end = rec.unlock_date
            rec.locked_hours = round((end - rec.lock_date).total_seconds() / 3600, 1) if end and rec.lock_date else 0.0
