{
    "name": "Software Helpdesk Flow",
    "version": "20.0.1.8.1",
    "category": "Services/Project",
    "summary": "Ticket -> work tasks with the software delivery flow: assign, development timer, "
    "unit testing, functional approval, rework, customer test server, production and acceptance.",
    "description": """
Software Helpdesk Flow
======================
Odoo 20 Community port of the custom_helpdesk_flow process, built on ribs_ticket_sla.

Flow
----
Email -> Ticket (TKT/YYYY/####, SLA) -> Work Tasks (TS/YYYY/#####), one per piece of work::

    Un Assigned -> Assigned -> In Development (start / pause / resume timer)
      -> Unit Testing (timer + checklist) -> Functional Test Approval -> Approved
      -> Customer Test Server -> Customer Accepted -> Production -> Closed
    Rework (unit tester, functional tester, customer) and Reassign go back to Assigned.

The Activity Type of the request decides which steps apply (testing, test server, production).
Every step is checked on the server (state + role), not only in the view. The ticket closes
itself when all of its work tasks are closed (cancelled when all are cancelled).

Structure
---------
* models/hd_config.py       stages, request / activity types, modules, development cycles
* models/project_task.py    work task states, guards, timers, timesheet logging
* models/hd_notify.py       customer stage mails, delay alerts, live follow-up, digests
* models/hd_testing.py      unit test checklists (templates per module, 9 categories)
* models/hd_planning.py     development projects / module plan / progress
* models/res_company.py     helpdesk settings per company
* models/ticket_intake.py   email inbox block list and digest
* wizard/                   create task, assign / reassign / rework start, testers, rework,
                            plan tasks, helpdesk settings
* tests/test_hd_flow.py     end-to-end flow tests

Timers & timesheets
-------------------
* Start / Pause / Complete log standard timesheet lines for the person in the role
  (also when an Administrator acts on their behalf); one running timer per person.
* Timer lines are locked (only a Team Leader / timesheet approver corrects them).
* Time typed by hand follows the task status (development, rework, unit / functional test).
* Timers still running after the working day are paused at the day's end (Settings).
* The Odoo stage and Allocated Time follow the work status and estimates.

Roles (checked on the server)
-----------------------------
Developer < Senior Developer < Team Leader < Functional Consultant < Administrator.
""",
    "author": "RIBS Technologies",
    "license": "LGPL-3",
    "depends": ["ribs_ticket_sla"],
    "data": [
        "security/hd_groups.xml",
        "security/ir.access.csv",
        "data/hd_sequence.xml",
        "data/hd_config_data.xml",
        "data/hd_mail_templates.xml",
        "data/hd_test_data.xml",
        "data/hd_cron.xml",
        "views/hd_config_views.xml",
        "views/project_task_views.xml",
        "wizard/hd_wizard_views.xml",
        "views/hd_menus.xml",
        "views/hd_timesheet_views.xml",
        "views/hd_notify_views.xml",
        "views/hd_testing_views.xml",
        "views/hd_planning_views.xml",
        "views/hd_support_views.xml",
        "views/hd_dashboard_views.xml",
        "views/hd_customer_response_templates.xml",
    ],
    "installable": True,
    "application": False,
}
