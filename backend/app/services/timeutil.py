from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def tz(name: str):
    try:
        return ZoneInfo(name or "America/New_York")
    except (ZoneInfoNotFoundError, ValueError):
        return timezone.utc


def local_str(dt_utc_naive: datetime, tzname: str) -> str:
    return dt_utc_naive.replace(tzinfo=timezone.utc).astimezone(tz(tzname)).strftime("%b %d, %I:%M:%S %p %Z")


def period_starts(tzname: str, now_utc: datetime | None = None) -> dict:
    """Start of today / this week (Monday) / this month in your timezone, as naive UTC."""
    z = tz(tzname)
    now = (now_utc or datetime.now(timezone.utc).replace(tzinfo=None)).replace(tzinfo=timezone.utc).astimezone(z)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week = day - timedelta(days=day.weekday())
    month = day.replace(day=1)
    to_utc = lambda d: d.astimezone(timezone.utc).replace(tzinfo=None)  # noqa: E731
    return {"daily": to_utc(day), "weekly": to_utc(week), "monthly": to_utc(month)}
