from odoo import fields, models


class SaleSubscription(models.Model):
    _inherit = "sale.subscription"

    domain_ids = fields.One2many(
        "subscription.domain", "subscription_id", string="Domains & Hosting"
    )
    domain_count = fields.Integer(compute="_compute_domain_count")

    def _compute_domain_count(self):
        data = dict(
            self.env["subscription.domain"]._read_group(
                [("subscription_id", "in", self.ids)], ["subscription_id"], ["__count"]
            )
        )
        for sub in self:
            sub.domain_count = data.get(sub, 0)

    def action_view_domains(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "ribs_domain_subscription.subscription_domain_action"
        )
        action["domain"] = [("subscription_id", "=", self.id)]
        action["context"] = {
            "default_subscription_id": self.id,
            "default_partner_id": self.partner_id.id,
        }
        return action

    def _advance_recurring_next_date(self):
        """When a renewal period is invoiced, roll the linked domains' next
        renewal date forward with the subscription."""
        old_dates = {sub.id: sub.recurring_next_date for sub in self}
        res = super()._advance_recurring_next_date()
        for sub in self:
            old = old_dates[sub.id]
            domains = sub.domain_ids.filtered(
                lambda d: d.record_status == "active"
                and (not d.next_renewal_date or not old or d.next_renewal_date <= old)
            )
            if domains:
                domains.write(
                    {
                        "next_renewal_date": sub.recurring_next_date,
                        "payment_status": "awaiting",
                    }
                )
        return res

    def _sync_stage_from_domain(self, domain):
        """Put the subscription in the stage matching the domain's record
        status: active -> In progress, otherwise Closed."""
        self.ensure_one()
        Stage = self.env["sale.subscription.stage"]
        if domain.record_status == "active":
            if self.stage_id.type != "in_progress":
                stage = Stage.search([("type", "=", "in_progress")], limit=1)
                # pass the date explicitly so it is kept as imported
                self.write(
                    {"stage_id": stage.id, "recurring_next_date": domain.next_renewal_date}
                )
        elif self.stage_id.type != "post":
            reason = self.env.ref(
                "ea_subscription_management.close_reason_other", raise_if_not_found=False
            )
            self.close_subscription(reason.id if reason else False)
