# -*- coding: utf-8 -*-
from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def session_info(self):
        info = super(IrHttp, self).session_info()
        info['hue_animated_home'] = self.env['ir.config_parameter'].sudo().get_param(
            'hue_backend_theme.animated_home', '1') != '0'
        return info
