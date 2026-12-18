from odoo import fields, models


class Product(models.Model):
    _inherit = "product.template"

    subscribable = fields.Boolean(string="Subscribable product")
    subscription_template_id = fields.Many2one(
        comodel_name="sale.subscription.template", string="Subscription template"
    )
