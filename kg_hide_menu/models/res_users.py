# -*- coding: utf-8 -*-

# Klystron Global LLC
# Copyright (C) Klystron Global LLC
# All Rights Reserved
# https://www.klystronglobal.com/


from odoo import fields, models, api


class ResUsers(models.Model):
    _inherit = 'res.users'

    hide_menu_access_ids = fields.Many2many('ir.ui.menu', 'ir_ui_hide_menu_rel', 'uid', 'menu_id',
                                            string='Hide Access Menu')

    def write(self, vals):
        res = super(ResUsers, self).write(vals)
        if 'hide_menu_access_ids' in vals:
            # Odoo 20: ormcache invalidation lives on the transaction;
            # older builds expose registry.clear_cache() instead.
            transaction = getattr(self.env, 'transaction', None)
            if transaction is not None and hasattr(transaction, 'invalidate_ormcache'):
                transaction.invalidate_ormcache()
            else:
                self.env.registry.clear_cache()
        return res
