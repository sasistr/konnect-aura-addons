from markupsafe import Markup

from odoo import fields, models
from odoo.exceptions import AccessError, UserError


class TicketReassign(models.TransientModel):
    _name = "ribs.ticket.reassign"
    _description = "Reassign Ticket"

    task_id = fields.Many2one("project.task", required=True)
    current_user_ids = fields.Many2many(related="task_id.user_ids", string="Currently Assigned")
    logged_hours = fields.Float(related="task_id.effective_hours")
    estimated_hours = fields.Float(related="task_id.ticket_estimated_hours")
    is_estimate_breached = fields.Boolean(related="task_id.is_estimate_breached")
    new_user_ids = fields.Many2many("res.users", string="Reassign To", required=True, domain=[("share", "=", False)])
    reason = fields.Text()

    def action_reassign(self):
        self.ensure_one()
        if not (self.env.user.has_group("ribs_ticket_sla.group_ticket_coordinator") or self.env.su):
            raise AccessError(self.env._("Only a Ticket Coordinator / Team Lead can reassign tickets."))
        task = self.task_id
        if not self.new_user_ids:
            raise UserError(self.env._("Choose who takes over the ticket."))
        previous = task.user_ids
        hours_prev = sum(task.timesheet_ids.filtered(lambda l: l.user_id in previous).mapped("unit_amount"))
        self.env["ribs.ticket.reassign.log"].create({
            "task_id": task.id,
            "from_user_ids": [fields.Command.set(previous.ids)],
            "to_user_ids": [fields.Command.set(self.new_user_ids.ids)],
            "hours_by_previous": hours_prev,
            "estimated_hours": task.ticket_estimated_hours,
            "total_logged_hours": task.effective_hours,
            "was_estimate_breached": task.is_estimate_breached,
            "sla_status": task.sla_status,
            "reason": self.reason,
        })
        task.write({"user_ids": [fields.Command.set(self.new_user_ids.ids)]})
        task.message_post(
            body=Markup("<p><b>%s</b> %s → %s (%s)</p>") % (
                self.env._("Ticket reassigned"),
                ", ".join(previous.mapped("name")) or "-",
                ", ".join(self.new_user_ids.mapped("name")),
                self.reason or self.env._("no reason given")),
            subtype_xmlid="mail.mt_note")
        return {"type": "ir.actions.act_window_close"}
