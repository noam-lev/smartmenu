"""AdminStore: superadmin member / subscription / settings behavior on the fake client."""

from __future__ import annotations

import asyncio

import pytest

from db.stores.admin import AdminStore, RestaurantNotFound, SlugTaken
from tests.fakes import FakeSupabase


def _store() -> tuple[AdminStore, FakeSupabase]:
    db = FakeSupabase()
    db.add("restaurants", id="r1", slug="alpha", name="Alpha", settings={})
    db.add("restaurants", id="r2", slug="bravo", name="Bravo", settings={})
    return AdminStore(db), db  # type: ignore[arg-type]


def test_resolve_restaurant_id_case_insensitive() -> None:
    store, _ = _store()
    assert asyncio.run(store.resolve_restaurant_id("ALPHA")) == "r1"
    assert asyncio.run(store.resolve_restaurant_id("zzz")) is None


def test_slug_available() -> None:
    store, _ = _store()
    assert asyncio.run(store.slug_available("alpha")) is False
    assert asyncio.run(store.slug_available("charlie")) is True


def test_add_member_rejects_duplicate_and_role_ops() -> None:
    store, db = _store()
    assert asyncio.run(store.add_member("r1", "u1", "owner")) is True
    assert asyncio.run(store.add_member("r1", "u1", "owner")) is False
    assert len(db.tables["restaurant_members"]) == 1

    assert asyncio.run(store.update_member_role("r1", "u1", "manager")) is True
    assert db.tables["restaurant_members"][0]["role"] == "manager"
    assert asyncio.run(store.update_member_role("r1", "ghost", "manager")) is False

    assert asyncio.run(store.remove_member("r2", "u1")) is False  # other restaurant
    assert asyncio.run(store.remove_member("r1", "u1")) is True
    assert db.tables["restaurant_members"] == []


def test_set_subscription_inserts_then_updates() -> None:
    store, db = _store()
    asyncio.run(store.set_subscription("r1", "starter", "active"))
    asyncio.run(store.set_subscription("r1", "pro", "inactive"))
    rows = db.tables["subscriptions"]
    assert len(rows) == 1
    assert (rows[0]["plan_tier"], rows[0]["status"]) == ("pro", "inactive")


def test_patch_restaurant_slug_conflict_and_not_found() -> None:
    store, db = _store()
    with pytest.raises(SlugTaken):
        asyncio.run(store.patch_restaurant("alpha", {"slug": "bravo"}))
    with pytest.raises(RestaurantNotFound):
        asyncio.run(store.patch_restaurant("nope", {"name": "X"}))
    assert db.tables["restaurants"][0]["slug"] == "alpha"


def test_patch_restaurant_updates_name_and_settings() -> None:
    store, db = _store()
    new_slug = asyncio.run(
        store.patch_restaurant("alpha", {"name": "Alpha 2", "currency": "USD", "slug": "alpha-2"})
    )
    row = db.tables["restaurants"][0]
    assert new_slug == "alpha-2"
    assert row["name"] == "Alpha 2"
    assert row["settings"]["currency"] == "USD"
    assert row["settings"]["translations"]["he"]["name"] == "Alpha 2"
