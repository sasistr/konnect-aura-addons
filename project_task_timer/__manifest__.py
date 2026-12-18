
{
    'name': 'Project Task Timer',
    'version': '20.0.1.0.0',
    'category': 'Project',
    'summary': 'Task Timer With Start & Stop',
    'description': 'Track timesheets in project tasks automatically with a timer.',
    'author': 'Custom',
    'license': 'AGPL-3',
    'depends': ['project','hr_timesheet','sale','crm'],
    'data': [
        'data/sequence_data.xml',
        'views/project_task_views.xml',
        'views/crm_lead_views.xml',
        'views/sale_order_views.xml',
        'views/report_invoice_pdf.xml',
        'views/account_move_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'project_task_timer/static/src/css/style.css',
            'project_task_timer/static/src/js/timer.js',
            'project_task_timer/static/src/xml/timer.xml',
        ],
    },
    'installable': True,
    'application': False
}
