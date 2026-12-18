{
    "name": "Tickets, SLA & Timesheet Compliance",
    "version": "20.0.1.3.0",
    "category": "Services/Project",
    "summary": "Outlook email triage to tickets, working-calendar SLA tracker, estimate-breach "
    "alerts, holiday timesheets and the 3-day timesheet lock with manager unlock.",
    "description": """
Tickets, SLA & Timesheet Compliance
===================================
* Email intake: incoming mails (e.g. an Outlook mailbox via an Incoming Mail Server)
  land in a triage queue; coordinators ignore them or convert them to tickets.
* Tickets (project tasks in ticket projects): category, priority, mandatory estimated
  hours (coordinators only), assignment alerts, reassignment history.
* SLA tracker following the company working calendar (pauses outside working hours,
  on Sundays, the 1st Saturday of the month and public holidays): On Track /
  At Risk / Breached / Met, with escalation alerts.
* Estimate breach: logged hours vs estimated hours, overrun hours, alerts.
* Calendar rules: 1st Saturday of every month off, configurable 1st-of-month off,
  public holidays reflected in timesheets.
* 3-day timesheet lock (daily 10:00) with unlock requests approved by the team lead
  / manager (24h window).
* Reporting: SLA compliance, estimate breaches, lock incidents.
""",
    "author": "RIBS Technologies",
    "license": "LGPL-3",
    "depends": ["project", "hr_timesheet", "hr_holidays", "project_timesheet_holidays", "mail"],
    "data": [
        "security/ribs_ticket_sla_groups.xml",
        "security/ir.access.csv",
        "data/ir_sequence_data.xml",
        "data/sla_policy_data.xml",
        "data/ir_cron_data.xml",
        "data/ir_cron_phase3.xml",
        "views/ticket_intake_views.xml",
        "views/sla_policy_views.xml",
        "views/project_task_views.xml",
        "views/project_project_views.xml",
        "views/timesheet_unlock_views.xml",
        "views/hr_employee_views.xml",
        "views/report_views.xml",
        "wizard/ticket_convert_views.xml",
        "wizard/ticket_reassign_views.xml",
        "wizard/ticket_config_views.xml",
        "views/timesheet_compliance_views.xml",
        "views/menus.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": False,
}
