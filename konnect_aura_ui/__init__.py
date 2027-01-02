# -*- coding: utf-8 -*-
"""Konnect Aura UI.

The database manager (/web/database/manager and /web/database/selector) is a stand-alone
page that Odoo renders from a file, outside the asset bundles. To give it the Konnect Aura
look we wrap Database._render_template and add our stylesheet and header to its HTML.

This happens when the module is loaded. The database manager also works when no database
is open, so for it to be styled there too, add the module to the server-wide modules:
    server_wide_modules = base,web,konnect_aura_ui
(odoo.conf), or start Odoo with --load=base,web,konnect_aura_ui.
"""
import logging
import re

_logger = logging.getLogger(__name__)

_HEAD = (
    '<meta name="viewport" content="width=device-width, initial-scale=1"/>'
    '<link rel="stylesheet" href="/konnect_aura_ui/static/src/css/database.css"/>'
)
_DECOR = (
    '<div class="ka-db-bg" aria-hidden="true">'
    '<span class="ka-db-sphere ka-db-sphere-a"></span>'
    '<span class="ka-db-sphere ka-db-sphere-b"></span>'
    '<span class="ka-db-sphere ka-db-sphere-c"></span>'
    '</div>'
)
_LOGO = re.compile(r'<img[^>]*logo2\.png[^>]*>')


def _ka_header(manage):
    title = 'Databases' if manage else 'Choose a database'
    sub = ('Open, back up, duplicate or create a database.' if manage
           else 'Select the database you want to sign in to.')
    return (
        '<div class="ka-db-head">'
        '<div class="ka-db-brand"><img class="ka-db-brand-mark" src="/konnect_aura_ui/static/src/img/konnect-aura-symbol-color.svg" alt=""/>Konnect Aura</div>'
        f'<h1>{title}</h1><p>{sub}</p>'
        '</div>'
    )


def _dress(html, manage):
    if not isinstance(html, str) or 'ka-db-head' in html:
        return html
    html = html.replace('</head>', _HEAD + '</head>', 1)
    html = re.sub(r'<body([^>]*)>', r'<body\1 class="ka-db">' + _DECOR, html, count=1)
    html = _LOGO.sub(_ka_header(manage), html, count=1)
    # Konnect Aura name and icon in the browser tab
    html = html.replace('<title>Odoo</title>', '<title>Konnect Aura</title>', 1)
    html = html.replace('href="/web/static/img/favicon.ico" type="image/x-icon"',
                        'href="/konnect_aura_ui/static/description/icon.png" type="image/png"', 1)
    html = html.replace('your Odoo database manager is not protected', 'your database manager is not protected', 1)
    return html


def _patch_database_manager():
    try:
        from odoo.addons.web.controllers.main import Database
    except ImportError:  # pragma: no cover - other Odoo versions
        _logger.warning("konnect_aura_ui: database manager not found, page left unstyled")
        return
    if getattr(Database, '_ka_aura_patched', False):
        return
    original = Database._render_template

    def _render_template(self, **d):
        result = original(self, **d)
        try:
            return _dress(str(result), d.get('manage', True))
        except Exception:  # never break the database manager because of styling
            _logger.exception("konnect_aura_ui: could not style the database manager")
            return result

    Database._render_template = _render_template
    Database._ka_aura_patched = True


def post_load():
    """Called by Odoo for server-wide modules (see the module docstring)."""
    _patch_database_manager()


_patch_database_manager()
