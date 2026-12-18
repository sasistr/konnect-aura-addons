# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    # Konnect Aura: the chatter always sits below the form. web_responsive puts it beside the
    # form on wide screens by default ("Sided"); here every user gets "Normal".
    chatter_position = fields.Selection(default='normal')

    @api.model
    def _hue_chatter_below(self):
        """Called on install and upgrade of hue_backend_theme (data/chatter_position.xml)."""
        self.sudo().with_context(active_test=False).search(
            [('chatter_position', '!=', 'normal')]).write({'chatter_position': 'normal'})
