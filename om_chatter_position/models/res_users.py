from odoo import fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    om_chatter_position = fields.Selection(
        [('auto', 'Automatic'), ('bottom', 'Below the form'), ('side', 'Beside the form')],
        string='Chatter position',
        default='auto',
        required=True,
        help="Automatic keeps Odoo's own layout (below the form in Odoo 15 Community); Below the "
             "form always keeps it underneath; Beside the form puts it next to the form on every "
             "screen but a phone or a small tablet.",
    )

    # The choice is the user's own: they may read and set it from My Preferences without
    # access rights on res.users (Odoo 15 has no user_writeable field option).
    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + ['om_chatter_position']

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + ['om_chatter_position']
