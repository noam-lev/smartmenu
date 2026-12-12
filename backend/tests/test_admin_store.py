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


def test_reserved_route_slugs_are_never_available() -> None:
    store, _ = _store()
    for slug in ("restaurants", "login", "superadmin"):
        assert asyncio.run(store.slug_available(slug)) is False
    with pytest.raises(SlugTaken):
        asyncio.run(store.patch_restaurant("alpha", {"slug": "restaurants"}))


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


class _User:
    def __init__(self, uid: str, email: str) -> None:
        self.id, self.email = uid, email


class _AdminAPI:
    """list_users like supabase-auth 2.x: a plain list, paginated."""

    def __init__(self, users: list[_User]) -> None:
        self.users = users
        self.pages_requested: list[int] = []

    def list_users(self, page: int | None = None, per_page: int | None = None) -> list[_User]:
        self.pages_requested.append(page or 1)
        size = per_page or 50
        start = ((page or 1) - 1) * size
        return self.users[start : start + size]


def _store_with_users(users: list[_User]) -> tuple[AdminStore, _AdminAPI]:
    store, db = _store()
    api = _AdminAPI(users)
    db.auth.admin = api  # type: ignore[attr-defined]
    return store, api


def test_find_user_by_email_handles_list_response_and_case() -> None:
    store, _ = _store_with_users([_User("u1", "a@x.com"), _User("u2", "Shoham@Gmail.com")])
    assert asyncio.run(store.find_user_id_by_email("shoham@gmail.com")) == "u2"
    assert asyncio.run(store.find_user_id_by_email("nobody@x.com")) is None


def test_find_user_by_email_pages_past_first_page() -> None:
    users = [_User(f"u{i}", f"user{i}@x.com") for i in range(450)]
    store, api = _store_with_users(users)
    assert asyncio.run(store.find_user_id_by_email("user449@x.com")) == "u449"
    assert api.pages_requested == [1, 2, 3]
