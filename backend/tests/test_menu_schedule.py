"""Schedule parsing, matching, overlap detection and active-menu resolution."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from core import menu_policy
from core.menu_schedule import (
    MenuInfo,
    ScheduleError,
    available_parallel_menus,
    switchable_menus,
    is_served_now,
    normalize_schedule,
    resolve_active_menu,
    schedule_contains,
    schedules_overlap,
    to_local,
    validate_timezone,
)

TZ = "Asia/Jerusalem"  # UTC+2 in winter, UTC+3 in summer


def sched(*windows: tuple[list[int], str, str]) -> dict:
    return {
        "version": 1,
        "windows": [{"days": d, "start": s, "end": e} for d, s, e in windows],
    }


def local(y: int, mo: int, d: int, h: int, mi: int = 0) -> datetime:
    """A local Jerusalem time as an aware datetime."""
    return datetime(y, mo, d, h, mi, tzinfo=to_local(datetime(y, mo, d, tzinfo=timezone.utc), TZ).tzinfo)


# 2026-12-13 is a Sunday (day 0); 2026-12-14 Monday (1).
def test_simple_window():
    s = sched(([0], "09:00", "12:00"))
    assert schedule_contains(s, local(2026, 12, 13, 9, 0))
    assert schedule_contains(s, local(2026, 12, 13, 11, 59))
    assert not schedule_contains(s, local(2026, 12, 13, 12, 0))  # end is exclusive
    assert not schedule_contains(s, local(2026, 12, 13, 8, 59))
    assert not schedule_contains(s, local(2026, 12, 14, 10, 0))  # Monday


def test_window_crossing_midnight_belongs_to_start_day():
    s = sched(([5], "22:00", "03:00"))  # Friday night
    assert schedule_contains(s, local(2026, 12, 18, 23, 0))  # Fri 23:00
    assert schedule_contains(s, local(2026, 12, 19, 2, 59))  # Sat 02:59
    assert not schedule_contains(s, local(2026, 12, 19, 3, 0))
    assert not schedule_contains(s, local(2026, 12, 18, 2, 0))  # Fri 02:00: Thursday's window, not set
    assert not schedule_contains(s, local(2026, 12, 19, 23, 0))  # Sat 23:00


def test_week_wraparound_saturday_into_sunday():
    s = sched(([6], "20:00", "02:00"))
    assert schedule_contains(s, local(2026, 12, 20, 1, 0))  # Sunday 01:00


def test_end_equals_start_is_24_hours():
    s = sched(([1], "08:00", "08:00"))
    assert schedule_contains(s, local(2026, 12, 14, 8, 0))
    assert schedule_contains(s, local(2026, 12, 14, 23, 59))
    assert schedule_contains(s, local(2026, 12, 15, 7, 59))
    assert not schedule_contains(s, local(2026, 12, 15, 8, 0))


def test_null_and_empty_schedules_never_match():
    assert not schedule_contains(None, local(2026, 12, 13, 10))
    assert not schedule_contains(sched(), local(2026, 12, 13, 10))


@pytest.mark.parametrize(
    "raw",
    [
        "x",
        {"version": 2, "windows": []},
        {"version": 1},
        {"version": 1, "windows": [{"days": [], "start": "09:00", "end": "10:00"}]},
        {"version": 1, "windows": [{"days": [7], "start": "09:00", "end": "10:00"}]},
        {"version": 1, "windows": [{"days": [True], "start": "09:00", "end": "10:00"}]},
        {"version": 1, "windows": [{"days": [1], "start": "9:00", "end": "10:00"}]},
        {"version": 1, "windows": [{"days": [1], "start": "09:00", "end": "24:00"}]},
        {"version": 1, "windows": [{"days": [1], "start": "09:00"}]},
        {"version": 1, "windows": [{"days": [1], "start": "09:00", "end": "10:00"}] * 29},
    ],
)
def test_invalid_schedules_rejected(raw):
    with pytest.raises(ScheduleError):
        normalize_schedule(raw)


def test_normalize_sorts_and_dedupes_days():
    out = normalize_schedule(sched(([3, 1, 3], "09:00", "10:00")))
    assert out == sched(([1, 3], "09:00", "10:00"))
    assert normalize_schedule(None) is None


def test_timezone_validation_and_conversion():
    assert validate_timezone(" Asia/Jerusalem ") == "Asia/Jerusalem"
    with pytest.raises(ScheduleError):
        validate_timezone("Mars/Base")
    with pytest.raises(ScheduleError):
        validate_timezone("")
    # 2026-12-13 20:00 UTC = 22:00 in Jerusalem (winter, UTC+2); summer is UTC+3.
    assert to_local(datetime(2026, 12, 13, 20, tzinfo=timezone.utc), TZ).hour == 22
    assert to_local(datetime(2026, 7, 13, 20, tzinfo=timezone.utc), TZ).hour == 23
    # Unknown or missing tz falls back to the default instead of crashing a diner request.
    assert to_local(datetime(2026, 12, 13, 20, tzinfo=timezone.utc), "nope").hour == 22
    assert to_local(datetime(2026, 12, 13, 20), None).hour == 22


def test_schedules_overlap():
    morning = sched(([1, 2], "08:00", "12:00"))
    lunch = sched(([1], "11:00", "15:00"))
    evening = sched(([1], "12:00", "20:00"))  # touches morning at 12:00 exactly: no overlap
    night = sched(([2], "22:00", "04:00"))
    wed_early = sched(([3], "01:00", "02:00"))
    assert schedules_overlap(morning, lunch)
    assert not schedules_overlap(morning, evening)
    assert schedules_overlap(night, wed_early)  # Tuesday night runs into Wednesday 01:00
    assert not schedules_overlap(night, morning)
    assert not schedules_overlap(None, morning)
    # The week wraps: Saturday night into Sunday morning.
    assert schedules_overlap(sched(([6], "23:00", "01:00")), sched(([0], "00:00", "02:00")))


# ------------------------------------------------------------------- resolution
def menu(id_, *, kind="rotation", order=0, default=False, active=True, schedule=None) -> MenuInfo:
    return MenuInfo(id=id_, slug=id_, kind=kind, sort_order=order, is_default=default,
                    is_active=active, schedule=schedule)


def at_local(h: int, d: int = 14, mi: int = 0) -> datetime:
    """UTC instant for Dec `d` 2026 (14 = Monday) at local Jerusalem h:mi (UTC+2)."""
    return datetime(2026, 12, d, h - 2, mi, tzinfo=timezone.utc)


BREAKFAST = sched(([0, 1, 2, 3, 4, 5, 6], "07:00", "12:00"))
DINNER = sched(([0, 1, 2, 3, 4, 5, 6], "18:00", "23:00"))


def test_resolution_picks_menu_by_time_and_default_on_gap():
    menus = [
        menu("main", default=True, order=0),
        menu("breakfast", order=1, schedule=BREAKFAST),
        menu("dinner", order=2, schedule=DINNER),
    ]
    assert resolve_active_menu(menus, at_local(8), TZ).id == "breakfast"
    assert resolve_active_menu(menus, at_local(19), TZ).id == "dinner"
    assert resolve_active_menu(menus, at_local(15), TZ).id == "main"  # gap -> default
    assert resolve_active_menu(menus, at_local(12), TZ).id == "main"  # end exclusive


def test_overlap_lowest_sort_order_wins():
    both = sched(([1], "08:00", "20:00"))
    menus = [
        menu("main", default=True),
        menu("b", order=5, schedule=both),
        menu("a", order=2, schedule=both),
    ]
    assert resolve_active_menu(menus, at_local(10), TZ).id == "a"


def test_hidden_parallel_and_unscheduled_rotation_are_not_selected():
    menus = [
        menu("main", default=True),
        menu("hidden", order=1, active=False, schedule=BREAKFAST),
        menu("par", kind="parallel", order=2, schedule=BREAKFAST),
        menu("never", order=3, schedule=None),
    ]
    assert resolve_active_menu(menus, at_local(8), TZ).id == "main"


def test_uses_restaurant_timezone_not_utc():
    menus = [menu("main", default=True), menu("breakfast", order=1, schedule=BREAKFAST)]
    now = datetime(2026, 12, 14, 6, 30, tzinfo=timezone.utc)  # 08:30 in Jerusalem
    assert resolve_active_menu(menus, now, TZ).id == "breakfast"
    assert resolve_active_menu(menus, now, "UTC").id == "main"  # 06:30 UTC is before 07:00


def test_empty_chosen_menu_falls_back_to_default():
    menus = [menu("main", default=True), menu("breakfast", order=1, schedule=BREAKFAST)]
    assert resolve_active_menu(menus, at_local(8), TZ, has_items={"main"}).id == "main"
    assert resolve_active_menu(menus, at_local(8), TZ, has_items={"main", "breakfast"}).id == "breakfast"
    # Default itself empty: nothing better to show, keep it.
    assert resolve_active_menu(menus, at_local(15), TZ, has_items=set()).id == "main"


def test_no_menus_and_inconsistent_default():
    assert resolve_active_menu([], at_local(8), TZ) is None
    # No is_default flag set (bad data): first visible rotation menu stands in.
    menus = [menu("b", order=2), menu("a", order=1), menu("hidden", order=0, active=False)]
    assert resolve_active_menu(menus, at_local(8), TZ).id == "a"


def test_parallel_menus_available_and_served_note():
    menus = [
        menu("main", default=True),
        menu("always", kind="parallel", order=2),
        menu("lunch", kind="parallel", order=1, schedule=sched(([1], "12:00", "15:00"))),
        menu("off", kind="parallel", order=3, active=False),
    ]
    assert [m.id for m in available_parallel_menus(menus, at_local(13), TZ)] == ["lunch", "always"]
    assert [m.id for m in available_parallel_menus(menus, at_local(16), TZ)] == ["always"]
    lunch = menus[2]
    assert is_served_now(lunch, menus, at_local(13), TZ)
    assert not is_served_now(lunch, menus, at_local(16), TZ)
    assert is_served_now(menus[0], menus, at_local(16), TZ)  # default serves in a gap
    assert not is_served_now(menus[3], menus, at_local(13), TZ)


def test_policy_functions():
    a, b = menu("a", order=2), menu("b", order=1)
    assert menu_policy.pick_among_overlapping([a, b]).id == "b"
    assert menu_policy.pick_among_overlapping([menu("y", order=1), menu("x", order=1)]).id == "x"
    assert menu_policy.pick_on_gap(None) is None
    assert menu_policy.pick_when_empty(a, None) is a
    assert menu_policy.pick_when_empty(a, b) is b


def test_overlapping_all_day_rotation_menus_are_both_chips():
    all_day = sched(([0, 1, 2, 3, 4, 5, 6], "00:00", "00:00"))
    menus = [
        menu("main", default=True, schedule=all_day, order=0),
        menu("second", schedule=all_day, order=1),
        menu("drinks", kind="parallel", order=2),
        menu("later", schedule=sched(([1], "20:00", "23:00")), order=3),
    ]
    assert resolve_active_menu(menus, at_local(13), TZ).id == "main"
    assert [m.id for m in switchable_menus(menus, at_local(13), TZ)] == ["main", "second", "drinks"]
