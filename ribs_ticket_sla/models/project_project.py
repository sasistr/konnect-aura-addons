from odoo import fields, models


class ProjectProject(models.Model):
    _inherit = "project.project"

    is_ticket_project = fields.Boolean(
        "Ticket Project", help="Tasks of this project are tickets (SLA, estimate and compliance rules).")
    ticket_team_lead_id = fields.Many2one("res.users", "Ticket Team Lead", domain=[("share", "=", False)])
    ticket_coordinator_id = fields.Many2one("res.users", "Ticket Coordinator", domain=[("share", "=", False)])
