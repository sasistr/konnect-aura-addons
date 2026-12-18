from odoo import fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    subscription_id = fields.Many2one(
        comodel_name="sale.subscription", string="Subscription"
    )

    def action_open_subscription(self):
        self.ensure_one()
        return self.subscription_id.get_record_default_action()

    def unlink(self):
        # Deleting a draft subscription invoice puts its period back as the
        # next invoice date, so the period is not silently skipped.
        rollback = {}
        for move in self:
            sub = move.subscription_id
            if (
                sub
                and move.state == "draft"
                and move.invoice_date
                and sub.in_progress
                and sub.recurring_next_date
                and move.invoice_date < sub.recurring_next_date
            ):
                current = rollback.get(sub)
                rollback[sub] = min(current, move.invoice_date) if current else move.invoice_date
        res = super().unlink()
        for sub, period_date in rollback.items():
            if sub.exists():
                sub.recurring_next_date = period_date
        return res
