import logging
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from dateutil.relativedelta import relativedelta

from .models.common import to_naive_utc

_logger = logging.getLogger(__name__)


def _local_to_utc(tz_name, day, at):
    return to_naive_utc(datetime.combine(day, at, tzinfo=ZoneInfo(tz_name or "UTC")))


def post_init_hook(env):
    """Per company: ticket project, lock start date, 1st-Saturday holidays.
    Then align the cron jobs on local times (10:00, 01:00, 1st of month 00:05)."""
    today = datetime.now().date()
    for company in env["res.company"].search([]):
        vals = {}
        if not company.ribs_lock_start_date:
            vals["ribs_lock_start_date"] = today
        if not company.ribs_ticket_project_id:
            project = env["project.project"].search(
                [("company_id", "=", company.id), ("is_ticket_project", "=", True)], limit=1)
            if not project:
                project = env["project.project"].with_company(company).create({
                    "name": "Support Tickets",
                    "company_id": company.id,
                    "is_ticket_project": True,
                    "allow_timesheets": True,
                })
            vals["ribs_ticket_project_id"] = project.id
        if vals:
            company.write(vals)
        try:
            company._ribs_generate_first_saturdays()
        except Exception:
            _logger.exception("Could not generate 1st-Saturday holidays for %s", company.name)

    tz = env.ref("base.user_admin").tz or env.company.tz or "UTC"
    now_local = datetime.now(ZoneInfo(tz))
    plan = {
        "ribs_ticket_sla.ir_cron_timesheet_lock": time(10, 0),
        "ribs_ticket_sla.ir_cron_holiday_timesheet_sync": time(1, 0),
    }
    for xmlid, at in plan.items():
        day = now_local.date() if now_local.time() < at else now_local.date() + timedelta(days=1)
        env.ref(xmlid).sudo().nextcall = _local_to_utc(tz, day, at)
    first_next_month = (now_local.date().replace(day=1) + relativedelta(months=1))
    env.ref("ribs_ticket_sla.ir_cron_month_start").sudo().nextcall = _local_to_utc(tz, first_next_month, time(0, 5))
