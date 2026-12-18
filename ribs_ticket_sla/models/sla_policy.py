from odoo import api, fields, models

from .common import TICKET_CATEGORIES, TICKET_PRIORITIES


class TicketSlaPolicy(models.Model):
    _name = "ribs.ticket.sla.policy"
    _description = "Ticket SLA Policy"
    _order = "sequence, ticket_category, ticket_priority"

    name = fields.Char(compute="_compute_name", store=True, readonly=False)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one("res.company", help="Empty = all companies.")
    ticket_category = fields.Selection(TICKET_CATEGORIES, "Category", required=True)
    ticket_priority = fields.Selection(TICKET_PRIORITIES, "Priority", help="Empty = any priority.")
    response_hours = fields.Float("Response Time (working hours)", default=4.0)
    resolution_hours = fields.Float("Resolution Time (working hours)", required=True, default=24.0)

    @api.depends("ticket_category", "ticket_priority")
    def _compute_name(self):
        cats, prios = dict(TICKET_CATEGORIES), dict(TICKET_PRIORITIES)
        for rec in self:
            rec.name = " - ".join(filter(None, [cats.get(rec.ticket_category), prios.get(rec.ticket_priority) or "Any priority"]))

    @api.model
    def _find(self, category, priority, company):
        if not category:
            return self.browse()
        base = [("ticket_category", "=", category), ("company_id", "in", [False, company.id])]
        for prio_domain in ([("ticket_priority", "=", priority)], [("ticket_priority", "=", False)]):
            policy = self.search(base + prio_domain, order="company_id desc, sequence", limit=1)
            if policy:
                return policy
        return self.browse()
