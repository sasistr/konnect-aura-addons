# -*- coding: utf-8 -*-
##############################################################################
#
#    ERP Artists
#    Copyright (C) 2025-TODAY ERP Artists (<https://www.erpartists.com>).
#    Author: ERP Artists (<https://www.erpartists.com>)
#
##############################################################################
{
    "name": "Subscription management",
    "version": "20.0.1.0.1",
    "category": "Subscription Management",
    "summary": "Manage customer subscriptions with recurring invoices, billing templates, automatic renewals, and subscription lifecycle management.",
"description": """
Subscription Management simplifies recurring billing and subscription lifecycle management in Odoo.

This module enables businesses to create subscription templates, manage customer subscriptions, automate recurring invoices or sales orders, and monitor subscription status from start to completion. It helps organizations streamline recurring revenue operations while reducing manual work through automated billing schedules.

Main Features:
- Create and manage subscription templates.
- Configure daily, weekly, monthly, or yearly billing cycles.
- Generate recurring invoices automatically.
- Link subscription templates with products.
- Manage subscription start and end dates.
- Support automatic subscription renewal and expiration.
- Track subscription stages and workflow.
- Organize subscriptions using tags.
- Create invoices manually whenever required.
- Automatic processing through scheduled (cron) actions.
- Customer-wise subscription history.
- Support configurable invoicing methods.
- Easy monitoring of active, pending, and closed subscriptions.

""",
    "author": "ERP Artists",
    "website": "https://www.erpartists.com",
    "license": "LGPL-3",
    "depends": ["sale_management", "account"],
    "data": [
        "views/product_template_views.xml",
        "views/account_move_views.xml",
        "views/sale_subscription_views.xml",
        "views/sale_subscription_stage_views.xml",
        "views/sale_subscription_tag_views.xml",
        "views/sale_subscription_template_views.xml",
        "views/sale_order_views.xml",
        "views/res_partner_views.xml",
        "data/ir_cron.xml",
        "data/sale_subscription_data.xml",
        "wizard/close_subscription_wizard.xml",
        "security/ir.access.csv",
    ],
    'images': [
        'static/description/banner.png',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
    'price': 0,
    'currency': 'USD',
}
