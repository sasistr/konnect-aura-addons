from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    domain_ids = fields.One2many(
        "subscription.domain", "partner_id", string="Domains & Hosting"
    )
    domain_count = fields.Integer(compute="_compute_domain_count")

    @api.depends("domain_ids")
    def _compute_domain_count(self):
        data = dict(
            self.env["subscription.domain"]._read_group(
                [("partner_id", "in", self.ids)], ["partner_id"], ["__count"]
            )
        )
        for partner in self:
            partner.domain_count = data.get(partner, 0)

    def action_view_domains(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "ribs_domain_subscription.subscription_domain_action"
        )
        action["domain"] = [("partner_id", "=", self.id)]
        action["context"] = {"default_partner_id": self.id}
        return action
