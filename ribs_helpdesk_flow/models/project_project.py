from odoo import fields, models


class ProjectProject(models.Model):
    _inherit = "project.project"

    hd_customer_id = fields.Many2one("res.partner", "Customer (Helpdesk)")
    hd_customer_emails = fields.Text("Customer Email Addresses",
                                     help="Addresses / domain the customer writes from (one per line).")
    hd_request_stage_id = fields.Many2one("ribs.hd.request.stage", "Present Stage")
    hd_module_ids = fields.One2many("ribs.hd.module", "project_id", "Modules")
