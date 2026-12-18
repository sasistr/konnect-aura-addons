{
    "name": "Domain & Hosting Subscriptions",
    "version": "20.0.1.3.0",
    "category": "Subscription Management",
    "summary": "Domain, email and hosting register linked to customers and "
    "subscriptions, with renewal tracking, reminders and Excel import.",
    "description": """
Extends Subscription Management (ea_subscription_management) for domain,
email and website hosting services:

- Domain register: registrar, registration / next renewal dates, renewal
  status (Overdue / Due in 30 / Due in 90 / Active / No Date), annual price,
  payment status, email & website hosting provider and account, record status.
- Domains tab and smart button on the customer master and on subscriptions.
- Hosting-account dependency check: warns when a domain marked for removal
  still hosts active sites of other customers.
- Daily job: refreshes renewal status, flags subscriptions "To renew" and
  creates To-Do activities for renewals due within 30 days.
- Renewal invoices move the domain's next renewal date forward.
- Excel import (update existing / add new) of the Domain & Hosting Master
  Register.
""",
    "author": "RIBS Technologies",
    "license": "LGPL-3",
    "depends": ["ea_subscription_management", "mail", "web"],
    "external_dependencies": {"python": ["openpyxl"]},
    "data": [
        "security/ir.access.csv",
        "data/subscription_domain_data.xml",
        "data/ir_cron.xml",
        "views/subscription_domain_provider_views.xml",
        "views/subscription_domain_views.xml",
        "views/res_partner_views.xml",
        "views/sale_subscription_views.xml",
        "wizard/domain_import_wizard_views.xml",
        "views/menus.xml",
        "views/dashboard_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "ribs_domain_subscription/static/src/css/domain_dashboard.css",
            "ribs_domain_subscription/static/src/js/domain_dashboard.js",
            "ribs_domain_subscription/static/src/xml/domain_dashboard.xml",
        ],
    },
    "installable": True,
    "application": False,
}
