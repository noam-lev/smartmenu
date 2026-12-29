"""A restaurant's working day: it turns over at night, not at midnight."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Final
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from core.menu_schedule import DEFAULT_TIMEZONE

DAY_TURNS_AT: Final[int] = 4  # local hour; late enough for bars


def day_start(settings: object, now: datetime | None = None) -> datetime:
    """When the current working day began (UTC), in the restaurant's timezone."""
    name = settings.get("timezone") if isinstance(settings, dict) else None
    try:
        zone = ZoneInfo(name or DEFAULT_TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError, TypeError, OSError):
        zone = ZoneInfo(DEFAULT_TIMEZONE)
    local = (now or datetime.now(timezone.utc)).astimezone(zone)
    start = local.replace(hour=DAY_TURNS_AT, minute=0, second=0, microsecond=0)
    if local < start:
        start -= timedelta(days=1)
    return start.astimezone(timezone.utc)
