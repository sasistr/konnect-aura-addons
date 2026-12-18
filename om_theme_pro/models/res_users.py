import json

from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    # Odoo 15 has no Json field: the list of pinned apps is kept as JSON text.
    om_pro_pinned_apps = fields.Char(
        string='Pinned apps',
        help="Apps pinned at the top of the sidebar, by the xmlid of their menu (JSON list).",
    )

    def _om_pro_pinned_list(self):
        self.ensure_one()
        try:
            value = json.loads(self.om_pro_pinned_apps or '[]')
        except (TypeError, ValueError):
            return []
        return [str(v) for v in value] if isinstance(value, list) else []

    # The user's own choice, set from the sidebar without access rights on res.users
    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + ['om_pro_pinned_apps']

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + ['om_pro_pinned_apps']
