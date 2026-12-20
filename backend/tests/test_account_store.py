"""AccountStore lookups against the in-memory fake client."""

from __future__ import annotations

import asyncio

from db.stores.accounts import AccountStore
from tests.fakes import FakeSupabase


def _store() -> tuple[AccountStore, FakeSupabase]:
    db = FakeSupabase()
    return AccountStore(db), db  # type: ignore[arg-type]


def test_slug_lookup_is_case_insensitive_and_missing_is_none() -> None:
    store, db = _store()
    db.add("restaurants", id="r1", slug="alpha")
    assert asyncio.run(store.restaurant_id_by_slug("ALPHA")) == "r1"
    assert asyncio.run(store.restaurant_id_by_slug("nope")) is None


def test_profile_role_normalized_and_empty_without_profile() -> None:
    store, db = _store()
    db.add("profiles", id="u1", role=" SuperAdmin ")
    assert asyncio.run(store.profile_role("u1")) == "superadmin"
    assert asyncio.run(store.profile_role("ghost")) == ""


def test_membership_is_scoped_to_restaurant_and_user() -> None:
    store, db = _store()
    db.add("restaurant_members", id="m1", restaurant_id="r1", user_id="u1", role="owner")
    assert asyncio.run(store.membership("r1", "u1"))["role"] == "owner"  # type: ignore[index]
    assert asyncio.run(store.membership("r2", "u1")) is None
    assert asyncio.run(store.membership("r1", "u2")) is None


def test_active_subscription_ignores_inactive_rows() -> None:
    store, db = _store()
    db.add("subscriptions", restaurant_id="r1", plan_tier="pro", status="cancelled")
    assert asyncio.run(store.active_subscription("r1")) is None
    db.add("subscriptions", restaurant_id="r1", plan_tier="starter", status="active")
    assert asyncio.run(store.active_subscription("r1"))["plan_tier"] == "starter"  # type: ignore[index]


def test_active_subscription_counts_trialing_and_prefers_newest() -> None:
    store, db = _store()
    db.add("subscriptions", restaurant_id="r1", plan_tier="pro", status="trialing", created_at="2026-02-01")
    assert asyncio.run(store.active_subscription("r1"))["plan_tier"] == "pro"  # type: ignore[index]
    db.add("subscriptions", restaurant_id="r1", plan_tier="enterprise", status="active", created_at="2026-03-01")
    assert asyncio.run(store.active_subscription("r1"))["plan_tier"] == "enterprise"  # type: ignore[index]


def test_default_locale_falls_back_to_en() -> None:
    store, db = _store()
    db.add("restaurants", id="r1", slug="a", settings={"default_locale": " HE "})
    db.add("restaurants", id="r2", slug="b", settings={})
    assert asyncio.run(store.default_locale("r1")) == "he"
    assert asyncio.run(store.default_locale("r2")) == "en"
    assert asyncio.run(store.default_locale("ghost")) == "en"
