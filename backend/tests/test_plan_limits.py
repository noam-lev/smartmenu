"""Per-plan item/category limits: enforcement, superadmin overrides, wizard publish."""

from __future__ import annotations

import pytest

from core.features import PLAN_LIMITS, clean_limit_overrides, effective_limit
from db.stores.plan_limits import reset_cache
from tests.conftest import OWNER_A, SUPER, auth

H = auth(OWNER_A)


@pytest.fixture(autouse=True)
def _fresh_cache():
    reset_cache()
    yield
    reset_cache()


def _plan(fake_db, tier: str) -> None:
    fake_db.add("subscriptions", id="sub-A", restaurant_id="rest-A", plan_tier=tier, status="active",
                created_at="2026-01-01")


def _set(fake_db, overrides) -> None:
    fake_db.add("platform_settings", key="plan_limits", value=overrides)


def _new_item(client, name="X"):
    return client.post("/api/owner/alpha/categories/cat-A/items", json={"name": name, "base_price": 5}, headers=H)


def test_defaults_are_finite_for_every_tier():
    for tier, limits in PLAN_LIMITS.items():
        assert isinstance(limits["max_items"], int) and isinstance(limits["max_categories"], int), tier


def test_clean_overrides_drops_junk():
    raw = {"pro": {"max_items": 5, "parses_per_month": 9, "max_categories": 0}, "bogus": {"max_items": 3},
           "free": {"max_items": True}}
    assert clean_limit_overrides(raw) == {"pro": {"max_items": 5}}
    assert effective_limit("pro", "max_items", {"pro": {"max_items": 5}}) == 5
    assert effective_limit("weird", "max_items", {}) == PLAN_LIMITS["free"]["max_items"]


def test_item_limit_blocks_manual_add(client, fake_db):
    _plan(fake_db, "pro")
    _set(fake_db, {"pro": {"max_items": 3}})  # rest-A already has 2 items
    assert _new_item(client).status_code == 200
    r = _new_item(client)
    assert r.status_code == 403 and "limit" in r.json()["detail"].lower()


def test_category_limit_blocks_add(client, fake_db):
    _plan(fake_db, "pro")
    _set(fake_db, {"pro": {"max_categories": 2}})  # rest-A already has 2 categories
    r = client.post("/api/owner/alpha/categories", json={"name": "Dessert", "locale": "en"}, headers=H)
    assert r.status_code == 403


def test_superadmin_is_exempt(client, fake_db):
    _plan(fake_db, "free")
    _set(fake_db, {"free": {"max_items": 1}})
    r = client.post("/api/owner/alpha/categories/cat-A/items", json={"name": "X", "base_price": 5},
                    headers=auth(SUPER))
    assert r.status_code == 200


def test_missing_settings_table_falls_back_to_defaults(client, fake_db):
    _plan(fake_db, "pro")
    assert _new_item(client).status_code == 200


def test_superadmin_can_read_and_change(client, fake_db):
    assert client.get("/api/superadmin/plan-limits", headers=H).status_code == 403
    body = client.get("/api/superadmin/plan-limits", headers=auth(SUPER)).json()
    assert [t["tier"] for t in body["tiers"]] == ["free", "starter", "pro", "enterprise"]
    r = client.put("/api/superadmin/plan-limits", json={"pro": {"max_items": 1200}}, headers=auth(SUPER))
    assert r.status_code == 200
    pro = next(t for t in r.json()["tiers"] if t["tier"] == "pro")
    assert pro["values"]["max_items"] == 1200 and pro["defaults"]["max_items"] == 1000
    bad = client.put("/api/superadmin/plan-limits", json={"pro": {"max_items": 0}}, headers=auth(SUPER))
    assert bad.status_code == 400
    assert client.put("/api/superadmin/plan-limits", json={"nope": {"max_items": 5}},
                      headers=auth(SUPER)).status_code == 400
