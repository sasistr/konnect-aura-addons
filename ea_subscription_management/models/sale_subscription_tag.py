from odoo import fields, models


class SaleSubscriptionTag(models.Model):
    _name = "sale.subscription.tag"
    _description = "Tags for sale subscription"

    name = fields.Char("Tag name", required=True)
