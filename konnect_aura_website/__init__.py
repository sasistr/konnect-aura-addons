# -*- coding: utf-8 -*-

from . import controllers, models

from odoo.tools import BinaryBytes, file_open

HOME_URL = '/home'
MENUS = [('Services', '/services', 20), ('About Us', '/about-us', 30)]


def post_init_hook(env):
    """Make the Aura page the homepage of every website, add the Services and
    About Us menus, and use the KA symbol as favicon."""
    with file_open('konnect_aura_website/static/src/img/ka_symbol.png', 'rb') as f:
        favicon = BinaryBytes(f.read())
    for website in env['website'].search([]):
        website.write({'homepage_url': HOME_URL, 'favicon': favicon})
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


def uninstall_hook(env):
    websites = env['website'].search([('homepage_url', '=', HOME_URL)])
    websites.write({'homepage_url': False})
    env['website.menu'].search([('url', 'in', [url for _name, url, _seq in MENUS])]).unlink()
