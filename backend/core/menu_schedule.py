"""Menu schedules and active-menu resolution (decision 16). Pure functions, no I/O.

Schedule format stored in ``menus.schedule``::

    {"version": 1, "windows": [{"days": [0..6], "start": "HH:MM", "end": "HH:MM"}]}

Days: 0 = Sunday ... 6 = Saturday. Times are the restaurant's local wall-clock time
(``restaurants.settings.timezone``). ``end <= start`` means the window runs past
midnight into the next day and belongs to the day it starts on; ``end == start`` is a
full 24 hours starting at ``start``.

Menu kinds: ``rotation`` menus take part in automatic switching (exactly one is active at
any moment); ``parallel`` menus never replace another, they are offered next to it.
``schedule is None`` on a rotation menu = never auto-selected; on a parallel menu = always shown.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Final
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from core import menu_policy

SCHEDULE_VERSION: Final[int] = 1
DEFAULT_TIMEZONE: Final[str] = "Asia/Jerusalem"
MAX_WINDOWS: Final[int] = 28  # 7 days x 4 windows; mirrors the DB check constraint
MENU_KINDS: Final[tuple[str, str]] = ("rotation", "parallel")

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_MINUTES_PER_DAY = 24 * 60


class ScheduleError(ValueError):
    """The schedule payload is malformed."""


@dataclass(frozen=True)
class Window:
    days: tuple[int, ...]
    start: int  # minute of day, 0..1439
    end: int  # minute of day, 0..1439

    @property
    def crosses_midnight(self) -> bool:
        return self.end <= self.start


@dataclass(frozen=True)
class MenuInfo:
    """The light columns of a menu that selection needs."""

    id: str
    slug: str
    kind: str
    sort_order: int
    is_default: bool
    is_active: bool
    schedule: dict[str, Any] | None = None


# ---------------------------------------------------------------- time helpers
def _parse_hhmm(value: Any) -> int:
    if not isinstance(value, str):
        raise ScheduleError("time must be a string HH:MM")
    m = _TIME_RE.match(value)
    if not m:
        raise ScheduleError(f"invalid time: {value!r}")
    return int(m.group(1)) * 60 + int(m.group(2))


def _format_hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def validate_timezone(name: Any) -> str:
    """Return the IANA timezone name if it is valid, else raise ScheduleError."""
    if not isinstance(name, str) or not name.strip():
        raise ScheduleError("timezone must be a non-empty string")
    try:
        ZoneInfo(name.strip())
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise ScheduleError(f"unknown timezone: {name!r}") from exc
    return name.strip()


def to_local(now_utc: datetime, tz_name: str | None) -> datetime:
    """Convert an instant to the restaurant's local time; bad/missing tz -> default tz."""
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    try:
        zone = ZoneInfo(tz_name or DEFAULT_TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        zone = ZoneInfo(DEFAULT_TIMEZONE)
    return now_utc.astimezone(zone)


def _sunday_based_weekday(local: datetime) -> int:
    return local.isoweekday() % 7  # Mon=1..Sat=6, Sun=7 -> 0


# ---------------------------------------------------------------- schedule parsing
def parse_schedule(raw: Any) -> tuple[Window, ...]:
    """Validate a stored/submitted schedule and return its windows. Raises ScheduleError."""
    if not isinstance(raw, dict):
        raise ScheduleError("schedule must be an object")
    if raw.get("version") != SCHEDULE_VERSION:
        raise ScheduleError("unsupported schedule version")
    windows_raw = raw.get("windows")
    if not isinstance(windows_raw, list):
        raise ScheduleError("windows must be a list")
    if len(windows_raw) > MAX_WINDOWS:
        raise ScheduleError("too many windows")
    out: list[Window] = []
    for w in windows_raw:
        if not isinstance(w, dict):
            raise ScheduleError("window must be an object")
        days_raw = w.get("days")
        if not isinstance(days_raw, list) or not days_raw:
            raise ScheduleError("window needs at least one day")
        days: set[int] = set()
        for d in days_raw:
            if isinstance(d, bool) or not isinstance(d, int) or not 0 <= d <= 6:
                raise ScheduleError(f"invalid day: {d!r}")
            days.add(d)
        out.append(Window(tuple(sorted(days)), _parse_hhmm(w.get("start")), _parse_hhmm(w.get("end"))))
    return tuple(out)


def normalize_schedule(raw: Any) -> dict[str, Any] | None:
    """Validated, canonical form of a schedule for storage (None stays None)."""
    if raw is None:
        return None
    windows = parse_schedule(raw)
    return {
        "version": SCHEDULE_VERSION,
        "windows": [
            {"days": list(w.days), "start": _format_hhmm(w.start), "end": _format_hhmm(w.end)}
            for w in windows
        ],
    }


# ---------------------------------------------------------------- matching
def _window_contains(window: Window, weekday: int, minute: int) -> bool:
    if not window.crosses_midnight:
        return weekday in window.days and window.start <= minute < window.end
    # Starts on one of its days and runs to midnight ...
    if weekday in window.days and minute >= window.start:
        return True
    # ... and continues into the next day until `end`.
    return (weekday - 1) % 7 in window.days and minute < window.end


def schedule_contains(schedule: dict[str, Any] | None, local: datetime) -> bool:
    """True if the (non-null) schedule has a window covering this local time."""
    if schedule is None:
        return False
    weekday = _sunday_based_weekday(local)
    minute = local.hour * 60 + local.minute
    return any(_window_contains(w, weekday, minute) for w in parse_schedule(schedule))


def _covered_minutes(windows: Iterable[Window]) -> set[int]:
    """Minutes of the week (0..10079, Sunday 00:00 = 0) covered by the windows."""
    week = 7 * _MINUTES_PER_DAY
    covered: set[int] = set()
    for w in windows:
        length = (w.end - w.start) % _MINUTES_PER_DAY or _MINUTES_PER_DAY
        for d in w.days:
            base = d * _MINUTES_PER_DAY + w.start
            covered.update((base + i) % week for i in range(length))
    return covered


def schedules_overlap(a: dict[str, Any] | None, b: dict[str, Any] | None) -> bool:
    """True if two schedules are ever active at the same time (for the editor warning)."""
    if a is None or b is None:
        return False
    return bool(_covered_minutes(parse_schedule(a)) & _covered_minutes(parse_schedule(b)))


# ---------------------------------------------------------------- resolution
def _is_visible(menu: MenuInfo) -> bool:
    return menu.is_active is True


def rotation_candidates(menus: Sequence[MenuInfo], local: datetime) -> list[MenuInfo]:
    """Visible rotation menus whose schedule window contains `local`."""
    return [
        m
        for m in menus
        if _is_visible(m)
        and m.kind == "rotation"
        and m.schedule is not None
        and schedule_contains(m.schedule, local)
    ]


def default_menu(menus: Sequence[MenuInfo]) -> MenuInfo | None:
    """The restaurant's default menu; if data is inconsistent, the first visible rotation menu."""
    for m in menus:
        if m.is_default:
            return m
    visible = sorted((m for m in menus if _is_visible(m) and m.kind == "rotation"),
                     key=lambda m: (m.sort_order, m.id))
    return visible[0] if visible else None


def resolve_active_menu(
    menus: Sequence[MenuInfo],
    now_utc: datetime,
    tz_name: str | None,
    *,
    has_items: frozenset[str] | set[str] | None = None,
) -> MenuInfo | None:
    """Which menu the QR code / `/menus` should show right now.

    `has_items` = ids of menus that have at least one visible item; when given, a chosen
    menu that is not in it falls back to the default menu (policy: empty menu).
    Returns None only when the restaurant has no usable menu at all.
    """
    local = to_local(now_utc, tz_name)
    default = default_menu(menus)
    candidates = rotation_candidates(menus, local)
    chosen = menu_policy.pick_among_overlapping(candidates) if candidates else menu_policy.pick_on_gap(default)
    if chosen is None:
        return None
    if has_items is not None and chosen.id not in has_items:
        return menu_policy.pick_when_empty(chosen, default)
    return chosen


def available_parallel_menus(
    menus: Sequence[MenuInfo],
    now_utc: datetime,
    tz_name: str | None,
) -> list[MenuInfo]:
    """Visible parallel menus that are shown right now, in sort order."""
    local = to_local(now_utc, tz_name)
    shown = [
        m
        for m in menus
        if _is_visible(m)
        and m.kind == "parallel"
        and (m.schedule is None or schedule_contains(m.schedule, local))
    ]
    return sorted(shown, key=lambda m: (m.sort_order, m.id))


def switchable_menus(
    menus: Sequence[MenuInfo],
    now_utc: datetime,
    tz_name: str | None,
) -> list[MenuInfo]:
    """Menus a diner can switch to right now (the diner chips): the parallel menus on offer plus
    any rotation menu whose hours also cover this moment. Without the second part, two
    overlapping "all day" rotation menus would leave the loser reachable only by direct link."""
    local = to_local(now_utc, tz_name)
    shown = {m.id: m for m in available_parallel_menus(menus, now_utc, tz_name)}
    for m in rotation_candidates(menus, local):
        shown.setdefault(m.id, m)
    return sorted(shown.values(), key=lambda m: (m.sort_order, m.id))


def is_served_now(
    menu: MenuInfo,
    menus: Sequence[MenuInfo],
    now_utc: datetime,
    tz_name: str | None,
) -> bool:
    """For the "not served right now" note on a direct menu URL.

    A rotation menu is served when it is the one the QR code would open; a parallel menu
    when it has no schedule or its window contains now.
    """
    if not _is_visible(menu):
        return False
    if menu.kind == "parallel":
        return menu.schedule is None or schedule_contains(menu.schedule, to_local(now_utc, tz_name))
    active = resolve_active_menu(menus, now_utc, tz_name)
    return active is not None and active.id == menu.id
