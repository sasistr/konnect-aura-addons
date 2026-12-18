from odoo import models, fields, api


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    created_date = fields.Datetime(
        string='Created Date',
        index=True,
        default=fields.Datetime.now,
    )