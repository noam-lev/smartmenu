"""Diner menu cache: served only while the DB version stamp is unchanged."""

from __future__ import annotations

import asyncio
from typing import Any

from db.menu_cache import MenuCache
from db.stores.menu_read import MenuReadStore, _Selection
from db.stores.modifiers import ModifierStore
from tests.fakes import FakeSupabase


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class _Payload:
    """Stand-in for MenuPayload: one item so the empty-menu fallback stays out of the way."""

    def __init__(self, n: int) -> None:
        self.n = n
        self.menu = type("M", (), {"categories": [type("C", (), {"items": [1]})()]})()

    def model_copy(self, update: dict[str, Any]) -> "_Payload":
        copy = _Payload(self.n)
        copy.__dict__.update(update)
        return copy


def _store(triggers: bool, cache: MenuCache) -> tuple[MenuReadStore, dict[str, Any]]:
    db = FakeSupabase()
    store = MenuReadStore(db, ModifierStore(db), cache=cache)  # type: ignore[arg-type]
    state: dict[str, Any] = {"version": ("r@1", "m@1"), "fetches": 0, "trigger_checks": 0}

    def selection(slug: str, diner: bool) -> _Selection:
        r_stamp, m_stamp = state["version"]
        row = {"id": "m1", "slug": "main-menu", "name": "Main", "kind": "rotation",
               "sort_order": 0, "is_default": True, "is_active": True, "updated_at": m_stamp}
        return _Selection(r_stamp, None, "free", (row,))

    def triggers_installed() -> bool:
        state["trigger_checks"] += 1
        return triggers

    async def fetch(slug: str, menu_id: str) -> Any:
        state["fetches"] += 1
        return _Payload(state["fetches"])

    store._triggers_installed_sync = triggers_installed  # type: ignore[method-assign]
    store._fetch_selection_sync = selection  # type: ignore[method-assign]
    store._fetch_fat_menu = fetch  # type: ignore[method-assign]
    return store, state


def test_cached_until_version_changes() -> None:
    store, state = _store(True, MenuCache())
    first = asyncio.run(store.get_fat_menu_by_slug("Alpha"))
    assert asyncio.run(store.get_fat_menu_by_slug("alpha")) is first
    assert state["fetches"] == 1

    state["version"] = ("r@1", "m@2")  # an owner edit moved menus.updated_at
    fresh = asyncio.run(store.get_fat_menu_by_slug("alpha"))
    assert fresh is not first and state["fetches"] == 2


def test_without_triggers_every_request_reads_db_and_recheck_is_throttled() -> None:
    clock = _Clock()
    store, state = _store(False, MenuCache(clock=clock))
    for _ in range(3):
        asyncio.run(store.get_fat_menu_by_slug("alpha"))
    assert state["fetches"] == 3
    assert state["trigger_checks"] == 1

    clock.now = 301.0
    asyncio.run(store.get_fat_menu_by_slug("alpha"))
    assert state["trigger_checks"] == 2


def test_fake_client_rpc_without_data_keeps_cache_off() -> None:
    db = FakeSupabase()
    store = MenuReadStore(db, ModifierStore(db), cache=MenuCache())  # type: ignore[arg-type]
    assert store._triggers_installed_sync() is False


def test_lru_evicts_oldest() -> None:
    cache = MenuCache(max_entries=2)
    cache.set_enabled(True)
    for slug in ("a", "b", "c"):
        cache.put(slug, ("v",), {"s": slug})  # type: ignore[arg-type]
    assert cache.get("a", ("v",)) is None
    assert cache.get("c", ("v",)) == {"s": "c"}
    assert len(cache) == 2
