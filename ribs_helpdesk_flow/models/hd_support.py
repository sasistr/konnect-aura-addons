"""Support contracts: prepaid support hours per customer, consumed by ticket timesheets."""
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HdSupportContract(models.Model):
    _name = "ribs.hd.support.contract"
    _description = "Support Contract (Prepaid Hours)"
    _inherit = ["mail.thread"]
    _order = "date_start desc, id desc"

    name = fields.Char(required=True, tracking=True, default=lambda self: self.env._("Support Contract"))
    partner_id = fields.Many2one("res.partner", "Customer", required=True, tracking=True, index=True,
                                 help="Hours logged on tickets of this customer (and its contacts) are consumed.")
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    active = fields.Boolean(default=True)
    date_start = fields.Date("Start", required=True, default=fields.Date.context_today, tracking=True)
    date_end = fields.Date("End", tracking=True, help="Empty = until the hours are used up.")
    hours_purchased = fields.Float("Hours Purchased", required=True, tracking=True)
    hours_used = fields.Float("Hours Used", compute="_compute_hours")
    hours_remaining = fields.Float("Hours Remaining", compute="_compute_hours")
    usage_pct = fields.Float("Used (%)", compute="_compute_hours")
    alert_pct = fields.Float("Alert At (%)", default=80.0,
                             help="Notify when this share of the hours is used.")
    alert_sent = fields.Boolean(copy=False)
    exhausted_sent = fields.Boolean(copy=False)
    status = fields.Selection([("running", "Running"), ("low", "Running Low"), ("exhausted", "Used Up"),
                               ("expired", "Expired")], compute="_compute_hours")
    notes = fields.Html()

    @api.constrains("date_start", "date_end", "hours_purchased")
    def _check_values(self):
        for rec in self:
            if rec.date_end and rec.date_end < rec.date_start:
                raise ValidationError(self.env._("The contract end cannot be before its start."))
            if rec.hours_purchased <= 0:
                raise ValidationError(self.env._("Hours Purchased must be greater than zero."))

    def _timesheet_domain(self):
        self.ensure_one()
        domain = [
            ("project_id.is_ticket_project", "=", True),
            ("task_id.partner_id", "child_of", self.partner_id.commercial_partner_id.id),
            ("date", ">=", self.date_start),
            ("company_id", "=", self.company_id.id),
        ]
        if self.date_end:
            domain.append(("date", "<=", self.date_end))
        return domain

    @api.depends("hours_purchased", "partner_id", "date_start", "date_end", "alert_pct")
    def _compute_hours(self):
        Line = self.env["account.analytic.line"].sudo()
        today = fields.Date.context_today(self)
        for rec in self:
            used = 0.0
            if rec.partner_id and rec.date_start:
                used = sum(Line.search(rec._timesheet_domain()).mapped("unit_amount"))
            rec.hours_used = used
            rec.hours_remaining = rec.hours_purchased - used
            rec.usage_pct = round(100.0 * used / rec.hours_purchased, 1) if rec.hours_purchased else 0.0
            if rec.date_end and rec.date_end < today:
                rec.status = "expired"
            elif rec.hours_remaining <= 0:
                rec.status = "exhausted"
            elif rec.usage_pct >= rec.alert_pct:
                rec.status = "low"
            else:
                rec.status = "running"

    @api.model
    def _for_partner(self, partner, day=None, company=None):
        """Running contract of a customer on a given day."""
        if not partner:
            return self.browse()
        day = day or fields.Date.context_today(self)
        domain = [("partner_id", "parent_of", partner.id), ("date_start", "<=", day),
                  "|", ("date_end", "=", False), ("date_end", ">=", day)]
        if company:
            domain.append(("company_id", "=", company.id))
        return self.search(domain, order="date_start desc", limit=1)

    def _alert_users(self):
        self.ensure_one()
        company = self.company_id
        projects = self.env["project.project"].sudo().search(
            [("is_ticket_project", "=", True), ("company_id", "in", (company.id, False))])
        users = (company.hd_alert_user_ids or projects.ticket_team_lead_id | projects.ticket_coordinator_id
                 ).filtered(lambda u: u.active and not u.share)
        return users or self.create_uid.filtered(lambda u: u.active and not u.share)

    @api.model
    def _cron_hd_contract_alerts(self):
        """Hourly: notify once when a contract runs low and once when it is used up."""
        for rec in self.sudo().search([]):
            if rec.status == "expired":
                continue
            kind = None
            if rec.hours_remaining <= 0 and not rec.exhausted_sent:
                kind, flags = "exhausted", {"exhausted_sent": True, "alert_sent": True}
            elif rec.usage_pct >= rec.alert_pct and not rec.alert_sent and rec.hours_remaining > 0:
                kind, flags = "low", {"alert_sent": True}
            if not kind:
                continue
            subject = (self.env._("Support hours used up: %s", rec.partner_id.display_name) if kind == "exhausted"
                       else self.env._("Support hours running low: %s", rec.partner_id.display_name))
            text = self.env._("%(used).2f of %(bought).2f h used (%(pct)s%%), %(left).2f h remaining.",
                              used=rec.hours_used, bought=rec.hours_purchased, pct=rec.usage_pct,
                              left=rec.hours_remaining)
            users = rec._alert_users()
            rec.message_post(body=Markup("<p><b>%s</b> %s</p>") % (subject, text),
                             partner_ids=users.partner_id.ids, subtype_xmlid="mail.mt_comment")
            rec.write(flags)

    def action_view_timesheets(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "name": self.env._("Hours of %s", self.name),
            "res_model": "account.analytic.line", "view_mode": "list,pivot,graph",
            "domain": self._timesheet_domain(), "context": {"create": False},
        }


class ProjectTask(models.Model):
    _inherit = "project.task"

    hd_contract_id = fields.Many2one("ribs.hd.support.contract", "Support Contract",
                                     compute="_compute_hd_contract")
    hd_contract_remaining = fields.Float("Contract Hours Left", compute="_compute_hd_contract")

    @api.depends("partner_id", "is_ticket")
    def _compute_hd_contract(self):
        Contract = self.env["ribs.hd.support.contract"].sudo()
        for task in self:
            contract = Contract._for_partner(task.partner_id, company=task.company_id) if task.is_ticket else Contract
            task.hd_contract_id = contract
            task.hd_contract_remaining = contract.hours_remaining if contract else 0.0
