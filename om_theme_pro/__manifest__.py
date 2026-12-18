{
    'name': 'Odoo Mates Theme Pro',
    'version': '15.0.1.0.0',
    'category': 'Themes/Backend',
    'summary': 'Backend theme for Odoo 15 Community: left sidebar with apps and menus, clean light design, '
               'home page with every app',
    'sequence': 10,
    'author': 'Odoo Mates',
    'maintainer': 'Odoo Mates',
    'support': 'odoomates@gmail.com',
    'license': 'LGPL-3',
    # both are backend themes: one at a time
    'excludes': ['om_theme_lite'],
    'depends': ['web', 'mail', 'om_chatter_position'],
    'data': [
        'data/ir_actions_client.xml',
    ],
    'assets': {
        # prepended: Odoo's variables are !default, and the colours derived from them are computed
        # further down the same bundle, so they must be set before Odoo's own values
        'web._assets_primary_variables': [
            ('prepend', 'om_theme_pro/static/src/scss/primary_variables.scss'),
        ],
        # Odoo 15: the sidebar and the home page are OWL components with their templates written
        # in the scripts, so the theme changes no Odoo template.
        'web.assets_backend': [
            'om_theme_pro/static/src/scss/tokens.scss',
            'om_theme_pro/static/src/scss/components.scss',
            'om_theme_pro/static/src/shell/shell.scss',
            'om_theme_pro/static/src/topbar/topbar.scss',
            'om_theme_pro/static/src/sidebar/sidebar.scss',
            'om_theme_pro/static/src/home/home.scss',
            'om_theme_pro/static/src/shell/app_icon.js',
            'om_theme_pro/static/src/sidebar/sidebar.js',
            'om_theme_pro/static/src/home/home.js',
            'om_theme_pro/static/src/shell/webclient_patch.js',
        ],
    },
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
}
