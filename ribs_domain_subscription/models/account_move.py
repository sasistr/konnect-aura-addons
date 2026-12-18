from odoo import models


class AccountMove(models.Model):
    _inherit = "account.move"

    def unlink(self):
        """Deleting a draft renewal invoice also rolls the linked domains back:
        the subscription's next date is restored by ea_subscription_management,
        here the domains that were moved forward with it follow."""
        restore = []
        for move in self:
            sub = move.subscription_id
            if move.state == "draft" and move.invoice_date and sub and sub.recurring_next_date:
                moved = sub.domain_ids.filtered(
                    lambda d: d.record_status == "active"
                    and d.next_renewal_date == sub.recurring_next_date
                    and move.invoice_date < d.next_renewal_date
                )
                if moved:
                    restore.append((moved, move.invoice_date))
        res = super().unlink()
        for domains, period_date in restore:
            domains = domains.exists()
            vals = {"next_renewal_date": period_date}
            # the draft was what set "Awaiting Payment"; go back to "Not Recorded"
            awaiting = domains.filtered(lambda d: d.payment_status == "awaiting")
            (domains - awaiting).write(vals)
            awaiting.write(dict(vals, payment_status="not_recorded"))
        return res
