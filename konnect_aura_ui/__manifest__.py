# -*- coding: utf-8 -*-
{
    'name': "Konnect Aura UI",
    'summary': "Konnect Aura theme for Odoo 15: backend, app launcher, login, sign-up and database pages",
    'description': """
        * Login, sign-up and reset-password pages redesigned: a curved blue panel with
          3D spheres beside the form, which sweeps across when switching between pages.
        * Sora font (the logo typeface) for the login pages and the whole backend.
        * Full backend theme: blue top bar, full-screen app launcher with app icons, rounded
          control panel, lists, kanban, forms, status bar, chatter, settings and dialogs.
        * Database manager and selector pages in the same design.
        * Konnect Aura name and icon in the browser tab instead of Odoo; Odoo's help links
          (Documentation, Support, Odoo.com account) are hidden from the user menu.
        The company name shown on the login page comes from the company (res.company).
    """,
    'author': 'Konnect Aura',
    'category': 'Themes/Backend',
    'version': '15.0.1.0.0',
    'license': 'LGPL-3',
    'depends': ['web', 'auth_signup'],
    'data': [
        'views/login_templates.xml',
        'views/branding_templates.xml',
    ],
    'assets': {
        # brand colours: loaded before Odoo's own (!default) variables so they win
        'web._assets_primary_variables': [
            ('prepend', 'konnect_aura_ui/static/src/scss/primary_variables.scss'),
        ],
        # backend font
        'web._assets_backend_helpers': [
            ('prepend', 'konnect_aura_ui/static/src/scss/backend_variables.scss'),
        ],
        'web.assets_backend': [
            'konnect_aura_ui/static/src/scss/fonts.scss',
            'konnect_aura_ui/static/src/scss/backend.scss',
            # app icons in the launcher and the tab title, added at run time (no template changes)
            'konnect_aura_ui/static/src/js/backend.js',
        ],
        'web.report_assets_common': [
            'konnect_aura_ui/static/src/scss/report.scss',
        ],
        'web.assets_frontend': [
            'konnect_aura_ui/static/src/scss/fonts.scss',
            'konnect_aura_ui/static/src/scss/login.scss',
            'konnect_aura_ui/static/src/js/login.js',
        ],
    },
    # styles the database manager even when no database is open (see __init__.py)
    'post_load': 'post_load',
    'installable': True,
}
