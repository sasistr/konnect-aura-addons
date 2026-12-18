from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.common import TICKET_CATEGORIES, TICKET_PRIORITIES


class TicketConvert(models.TransientModel):
    _name = "ribs.ticket.convert"
    _description = "Convert Email to Ticket"

    intake_id = fields.Many2one("ribs.ticket.intake", required=True)
    project_id = fields.Many2one(
        "project.project", "Project", required=True, domain=[("is_ticket_project", "=", True)],
        default=lambda self: self.env.company.ribs_ticket_project_id)
    name = fields.Char("Ticket Title", required=True)
    partner_id = fields.Many2one("res.partner", "Customer")
    ticket_category = fields.Selection(TICKET_CATEGORIES, "Category", required=True)
    ticket_priority = fields.Selection(TICKET_PRIORITIES, "Priority", required=True, default="medium")
    estimated_hours = fields.Float("Estimated Hours", required=True)
    user_ids = fields.Many2many("res.users", string="Assign To", domain=[("share", "=", False)])
    team_lead_id = fields.Many2one("res.users", "Team Lead", domain=[("share", "=", False)])
    coordinator_id = fields.Many2one("res.users", "Coordinator", domain=[("share", "=", False)],
                                     default=lambda self: self.env.user)
    send_acknowledgement = fields.Boolean("Send acknowledgement to customer", default=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        intake = self.env["ribs.ticket.intake"].browse(res.get("intake_id") or self.env.context.get("default_intake_id"))
        if intake:
            res.setdefault("name", intake.name)
            res.setdefault("partner_id", intake.partner_id.id)
        return res

    @api.onchange("project_id")
    def _onchange_project_id(self):
        if self.project_id.ticket_team_lead_id:
            self.team_lead_id = self.project_id.ticket_team_lead_id
        if self.project_id.ticket_coordinator_id:
            self.coordinator_id = self.project_id.ticket_coordinator_id

    def action_convert(self):
        self.ensure_one()
        intake = self.intake_id
        if intake.state == "converted":
            raise UserError(self.env._("This email was already converted to ticket %s.", intake.task_id.display_name))
        if self.estimated_hours <= 0:
            raise UserError(self.env._("Estimated Hours must be greater than zero."))
        partner = self.partner_id
        if not partner and intake.email_from:
            partner = self.env["res.partner"].find_or_create(intake.email_from)
        task = self.env["project.task"].with_context(mail_create_nolog=True).create({
            "name": self.name,
            "project_id": self.project_id.id,
            "partner_id": partner.id if partner else False,
            "description": intake.body,
            "is_ticket": True,
            "ticket_category": self.ticket_category,
            "ticket_priority": self.ticket_priority,
            "ticket_estimated_hours": self.estimated_hours,
            "ticket_team_lead_id": self.team_lead_id.id,
            "ticket_coordinator_id": self.coordinator_id.id,
            "ticket_intake_id": intake.id,
            "user_ids": [fields.Command.set(self.user_ids.ids)],
            "company_id": self.project_id.company_id.id or intake.company_id.id,
        })
        attachments = self.env["ir.attachment"].search([("res_model", "=", intake._name), ("res_id", "=", intake.id)])
        copies = attachments.copy({"res_model": task._name, "res_id": task.id}) if attachments else attachments
        task.message_post(
            body=Markup("<p><b>%s</b> %s</p>") % (self.env._("Created from email"), intake.email_from or "")
            + Markup(intake.body or ""),
            attachment_ids=copies.ids, subtype_xmlid="mail.mt_note", message_type="comment")
        intake.write({"state": "converted", "task_id": task.id, "user_id": self.env.uid,
                      "partner_id": partner.id if partner else intake.partner_id.id})
        intake.message_post(body=Markup("<p>%s %s</p>") % (self.env._("Converted to ticket"), task._get_html_link()))
        if self.send_acknowledgement and partner and partner.email:
            task.message_post(
                body=Markup("<p>%s</p><p>%s <b>%s</b></p>") % (
                    self.env._("Dear %s,", partner.name),
                    self.env._("We have received your request and created ticket"),
                    f"{task.ticket_ref} - {task.name}"),
                subject=self.env._("[%(ref)s] Your request has been received", ref=task.ticket_ref),
                partner_ids=partner.ids, subtype_xmlid="mail.mt_comment", message_type="comment")
        return {
            "type": "ir.actions.act_window", "res_model": "project.task", "res_id": task.id,
            "view_mode": "form", "target": "current",
        }
