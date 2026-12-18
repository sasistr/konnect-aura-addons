from odoo import models, api, fields


class AccountMove(models.Model):
    _inherit = 'account.move'

    cut_signature = fields.Selection([
        ('praveen', 'Praveen'),
        ('nithish', 'Nithish'),
    ], string='Signature', store=True, default="praveen")

    def action_post(self):
        for move in self:
            if move.move_type == 'out_invoice':
                if move.name == '/' or not move.name:
                    company_id = move.company_id.id or self.env.company.id

                    if company_id == 1:
                        move.name = self.env['ir.sequence'].next_by_code('account.move.sh') or '/'

                    elif company_id == 2:
                        move.name = self.env['ir.sequence'].next_by_code('account.move.ch') or '/'

        return super().action_post()