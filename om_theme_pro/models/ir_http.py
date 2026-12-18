from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def session_info(self):
        """ Tell the browser which apps the user pinned at the top of the sidebar. """
        info = super().session_info()
        user = self.env.user
        if user and not user._is_public():
            info['om_pro_pinned_apps'] = user._om_pro_pinned_list()
        return info
