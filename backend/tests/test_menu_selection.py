"""Which menu the diner and the owner editor get (selection, fallbacks, plan limits)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from db.menu_cache import MenuCache
from db.stores.menu_read import MenuReadStore, _Selection
from db.stores.modifiers import ModifierStore
from models.schemas import CategoryResponse, MenuItemResponse, MenuPayload, MenuResponse, RestaurantResponse
from tests.fakes import FakeSupabase

ALL_DAYS = [0, 1, 2, 3, 4, 5, 6]
BREAKFAST = {"version": 1, "windows": [{"days": ALL_DAYS, "start": "07:00", "end": "12:00"}]}
# Monday 2026-12-14 08:30 in Jerusalem (UTC+2) / 10:30 -> 12:30 local
MORNING = datetime(2026, 12, 14, 6, 30, tzinfo=timezone.utc)
AFTERNOON = datetime(2026, 12, 14, 13, 30, tzinfo=timezone.utc)  # 15:30 local


def menu_row(id_: str, **kw: Any) -> dict[str, Any]:
    base = {"id": id_, "slug": id_, "name": id_.title(), "kind": "rotation", "sort_order": 0,
            "is_default": False, "is_active": True, "schedule": None, "updated_at": "t1",
            "translations": {}}
    return {**base, **kw}


def _payload(menu_id: str, items: int = 1) -> MenuPayload:
    item = MenuItemResponse(id="i", name="x", description="", base_price=1.0, is_available=True) if items else None
    return MenuPayload(
        restaurant=RestaurantResponse(name="R", slug="r", theme_color="#000", currency="ILS"),
        menu=MenuResponse(
            id=menu_id, name=menu_id, last_updated="t",
            categories=[CategoryResponse(id="c", name="c", sort_order=0, items=[item] if item else [])],
        ),
    )


def make_store(menus: list[dict[str, Any]], plan: str = "enterprise", empty: set[str] | None = None,
               settings_tz: str | None = None) -> tuple[MenuReadStore, list[str]]:
    db = FakeSupabase()
    store = MenuReadStore(db, ModifierStore(db), cache=MenuCache())  # type: ignore[arg-type]
    fetched: list[str] = []
    store._triggers_installed_sync = lambda: False  # type: ignore[method-assign]
    store._fetch_selection_sync = lambda slug, diner: _Selection(  # type: ignore[method-assign]
        "r1", settings_tz, plan,
        tuple(m for m in menus if m["is_active"] or not diner),
    )

    async def fetch(slug: str, menu_id: str) -> MenuPayload:
        fetched.append(menu_id)
        return _payload(menu_id, 0 if menu_id in (empty or set()) else 1)

    store._fetch_fat_menu = fetch  # type: ignore[method-assign]
    return store, fetched


def get(store: MenuReadStore, menu_slug: str | None = None, *, scheduled: bool = True,
        now: datetime = MORNING) -> MenuPayload | None:
    return asyncio.run(store.get_fat_menu_by_slug("r", menu_slug, scheduled=scheduled, now=now))


MENUS = [
    menu_row("main", is_default=True),
    menu_row("breakfast", sort_order=1, schedule=BREAKFAST),
    menu_row("drinks", kind="parallel", sort_order=2),
    menu_row("hidden", sort_order=3, is_active=False),
]


def test_diner_gets_scheduled_menu_and_parallel_chips() -> None:
    store, _ = make_store(MENUS)
    morning = get(store)
    assert morning.menu.id == "breakfast" and morning.scheduled_menu_slug == "breakfast"
    assert [m.slug for m in morning.parallel_menus] == ["drinks"] and morning.served_now
    afternoon = get(store, now=AFTERNOON)
    assert afternoon.menu.id == "main" and afternoon.scheduled_menu_slug == "main"


def test_direct_link_to_menu_outside_its_hours_is_served_with_note() -> None:
    store, _ = make_store(MENUS)
    p = get(store, "breakfast", now=AFTERNOON)
    assert p.menu.id == "breakfast" and p.scheduled_menu_slug == "main" and not p.served_now


def test_unknown_or_hidden_menu_slug_shows_the_scheduled_menu() -> None:
    store, _ = make_store(MENUS)
    assert get(store, "no-such-menu").menu.id == "breakfast"
    assert get(store, "hidden").menu.id == "breakfast"


def test_parallel_menu_direct_link_hides_itself_from_chips() -> None:
    store, _ = make_store(MENUS)
    p = get(store, "drinks")
    assert p.menu.id == "drinks" and p.parallel_menus == []


def test_empty_scheduled_menu_falls_back_to_default() -> None:
    store, fetched = make_store(MENUS, empty={"breakfast"})
    p = get(store)
    assert p.menu.id == "main" and p.scheduled_menu_slug == "breakfast"
    assert fetched == ["breakfast", "main"]
    # An explicitly opened empty menu is shown as asked.
    assert get(store, "breakfast").menu.id == "breakfast"


def test_downgraded_plan_serves_only_the_default_menu() -> None:
    store, _ = make_store(MENUS, plan="starter")
    p = get(store)
    assert p.menu.id == "main" and p.parallel_menus == []
    assert get(store, "breakfast").menu.id == "main"


def test_restaurant_timezone_decides_the_hour() -> None:
    store, _ = make_store(MENUS, settings_tz="UTC")  # 06:30 UTC is before breakfast starts
    assert get(store).menu.id == "main"


def test_owner_mode_ignores_schedule_and_sees_hidden_menus() -> None:
    store, _ = make_store(MENUS)
    assert get(store, scheduled=False).menu.id == "main"  # default, though breakfast is "now"
    assert get(store, "hidden", scheduled=False).menu.id == "hidden"
    assert get(store, "nope", scheduled=False) is None
    assert get(store, scheduled=False).parallel_menus == []


def test_cache_is_per_menu() -> None:
    store, fetched = make_store(MENUS)
    store._cache.set_enabled(True)
    get(store)
    get(store)
    get(store, "drinks")
    assert fetched == ["breakfast", "drinks"]  # second breakfast read came from the cache


def test_scheduled_menu_summary_is_what_the_qr_opens() -> None:
    store, _ = make_store(MENUS)
    explicit = get(store, "drinks")
    assert explicit.scheduled_menu is not None
    assert explicit.scheduled_menu.slug == "breakfast" == explicit.scheduled_menu_slug
    plain = get(store, now=AFTERNOON)
    assert plain.scheduled_menu is not None and plain.scheduled_menu.id == plain.menu.id == "main"


def test_current_and_the_default_address_follow_the_schedule() -> None:
    store, _ = make_store(MENUS)
    # printed QR codes point at the default menu's address, or at "current"
    for wanted in ("current", "main"):
        p = get(store, wanted)
        assert p.menu.id == "breakfast" and p.served_now
    # an explicit link to another menu still wins
    assert get(store, "breakfast", now=AFTERNOON).menu.id == "breakfast"


def test_diner_payload_says_what_may_be_ordered() -> None:
    store, _ = make_store(MENUS, plan="pro")
    settings = {"ordering": {"channels": {"table": True, "named": True}, "waiter_call": True}}
    store._fetch_selection_sync = lambda slug, diner: _Selection(  # type: ignore[method-assign]
        "r1", None, "pro", tuple(MENUS), "active", settings
    )
    payload = get(store)
    assert payload is not None and payload.ordering is not None
    assert payload.ordering.channels == ["table", "named"] and payload.ordering.waiter_call


def test_starter_never_offers_ordering_and_owner_reads_omit_it() -> None:
    store, _ = make_store(MENUS, plan="starter")
    payload = get(store)
    assert payload is not None and payload.ordering is not None and payload.ordering.channels == []
    owner = get(store, "main", scheduled=False)
    assert owner is not None and owner.ordering is None
