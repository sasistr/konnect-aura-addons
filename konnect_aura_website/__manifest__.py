# -*- coding: utf-8 -*-
{
    'name': "Konnect Aura Website",
    'summary': "3D website theme and pages (Home, Services, About) for Konnect Aura",
    'description': """
        Website theme with an animated 3D "aura" hero, the KA monogram logo and
        Home, Services and About Us pages. The company name shown everywhere
        comes from the website's company (res.company).
    """,
    'author': 'Konnect Aura',
    'category': 'Website/Theme',
    'version': '15.0.1.0.0',
    'license': 'LGPL-3',
    'depends': ['website'],
    'data': [
        'security/ir.model.access.csv',
        'data/ka_bot_data.xml',
        'views/ka_bot_views.xml',
        'views/brand_templates.xml',
        'views/sections_templates.xml',
        'views/pages.xml',
        'views/bot_templates.xml',
        'views/footer_templates.xml',
        'views/contact_templates.xml',
        'views/odoo_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'konnect_aura_website/static/src/scss/aura.scss',
            'konnect_aura_website/static/src/js/aura.js',
            'konnect_aura_website/static/src/scss/polish.scss',
            'konnect_aura_website/static/src/js/polish.js',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
}
