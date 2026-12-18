"""Shared selections and helpers."""
from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

from odoo.tools import format_datetime

TICKET_CATEGORIES = [
    ("meeting", "Meeting"),
    ("development", "Development"),
    ("support", "Support"),
    ("bug", "Bug"),
    ("new_requirement", "New Requirement"),
    ("change_request", "Change Request"),
]
TICKET_PRIORITIES = [
    ("low", "Low"),
    ("medium", "Medium"),
    ("high", "High"),
    ("urgent", "Urgent"),
]
SLA_STATUS = [
    ("on_track", "On Track"),
    ("at_risk", "At Risk"),
    ("breached", "SLA Breached"),
    ("met", "SLA Met"),
    ("paused", "Waiting for Customer"),
]
DONE_STATES = ("1_done", "1_canceled")

LOCK_MESSAGE = (
    "Timesheet Locked: Missing entries for %(days)s consecutive working days. "
    "Request Team Lead/Manager approval to unlock "
    "(Tickets & SLA > Timesheet Compliance > Request Unlock)."
)


def to_aware_utc(dt):
    """Naive datetime stored by Odoo (UTC) -> aware UTC datetime."""
    return dt.replace(tzinfo=UTC) if dt and dt.tzinfo is None else dt


def to_naive_utc(dt):
    """Aware datetime -> naive UTC datetime for storing in Odoo."""
    return dt.astimezone(UTC).replace(tzinfo=None) if dt and dt.tzinfo else dt


def day_bounds_utc(day, tz_name):
    """(start, end) of a local calendar day as naive UTC datetimes."""
    tz = ZoneInfo(tz_name or "UTC")
    start = datetime.combine(day, time.min, tzinfo=tz)
    end = datetime.combine(day, time(23, 59, 59), tzinfo=tz)
    return to_naive_utc(start), to_naive_utc(end)


def today_in_tz(tz_name):
    return datetime.now(ZoneInfo(tz_name or "UTC")).date()


def fmt_dt(env, value, partner=None):
    if not value:
        return "—"
    tz = (partner and partner.tz) or env.user.tz or "UTC"
    return format_datetime(env, value, tz=tz, dt_format="medium")
