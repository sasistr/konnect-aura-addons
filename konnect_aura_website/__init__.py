# -*- coding: utf-8 -*-

import base64

from odoo import api, SUPERUSER_ID
from odoo.tools import file_open

from . import controllers, models

MENUS = [('Services', '/services', 20), ('About Us', '/about-us', 30)]


def post_init_hook(cr, registry):
    """Make the Aura page the homepage of every website, add the Services and
    About Us menus, and use the KA symbol as favicon."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    home = env.ref('konnect_aura_website.page_home', raise_if_not_found=False)
    with file_open('konnect_aura_website/static/src/img/konnect-aura-icon.png', 'rb') as f:
        favicon = base64.b64encode(f.read())
    for website in env['website'].search([]):
        values = {'favicon': favicon}
        if home:
            values['homepage_id'] = home.id
        website.write(values)
        top_menu = website.menu_id
        if not top_menu:
            continue
        existing = set(env['website.menu'].search([('website_id', '=', website.id)]).mapped('url'))
        for name, url, sequence in MENUS:
            if url not in existing:
                env['website.menu'].create({
                    'name': name, 'url': url, 'parent_id': top_menu.id,
                    'website_id': website.id, 'sequence': sequence,
                })


def uninstall_hook(cr, registry):
    env = api.Environment(cr, SUPERUSER_ID, {})
    home = env.ref('konnect_aura_website.page_home', raise_if_not_found=False)
    if home:
        env['website'].search([('homepage_id', '=', home.id)]).write({'homepage_id': False})
    env['website.menu'].search([('url', 'in', [url for _name, url, _seq in MENUS])]).unlink()
