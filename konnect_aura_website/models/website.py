# -*- coding: utf-8 -*-
from odoo import models

# Icon names used by the templates (Material names, as in the Odoo 17+ icon font)
# mapped to their Font Awesome 4.7 equivalent, which is what Odoo 15 ships.
FA_ICONS = {'east': 'fa-long-arrow-right', 'south': 'fa-long-arrow-down', 'north': 'fa-long-arrow-up', 'north_east': 'fa-external-link', 'arrow_upward': 'fa-arrow-up', 'close': 'fa-times', 'phone': 'fa-phone', 'mail': 'fa-envelope-o', 'location_on': 'fa-map-marker', 'forum': 'fa-comments-o', 'check_circle': 'fa-check-circle', 'visibility': 'fa-eye', 'support': 'fa-life-ring', 'account_tree': 'fa-sitemap', 'badge': 'fa-id-badge', 'balance': 'fa-balance-scale', 'bar_chart': 'fa-bar-chart', 'build': 'fa-wrench', 'cached': 'fa-refresh', 'calculate': 'fa-calculator', 'code': 'fa-code', 'deployed_code': 'fa-cube', 'description': 'fa-file-text-o', 'desktop_windows': 'fa-desktop', 'diamond': 'fa-diamond', 'dns': 'fa-server', 'factory': 'fa-industry', 'flash_on': 'fa-bolt', 'group': 'fa-users', 'handshake': 'fa-handshake-o', 'lightbulb': 'fa-lightbulb-o', 'link': 'fa-link', 'lock': 'fa-lock', 'map': 'fa-map-o', 'my_location': 'fa-crosshairs', 'person': 'fa-user', 'security': 'fa-shield', 'settings': 'fa-cog', 'shopping_bag': 'fa-shopping-bag', 'shopping_cart': 'fa-shopping-cart', 'show_chart': 'fa-line-chart', 'smartphone': 'fa-mobile', 'storefront': 'fa-shopping-basket', 'verified': 'fa-check-circle', 'oi_linkedin': 'fa-linkedin', 'oi_instagram': 'fa-instagram', 'oi_facebook': 'fa-facebook', 'oi_x': 'fa-twitter', 'oi_youtube-play': 'fa-youtube-play', 'oi_github': 'fa-github'}


class Website(models.Model):
    _inherit = 'website'

    def ka_fa_icon(self, name):
        return FA_ICONS.get(name or '', 'fa-circle-o')
