"""What the owner edits is what the diner sees (prices, availability, new items)."""

from __future__ import annotations

import pytest

from db.supabase_dal import _build_menu_payload
from tests.conftest import OWNER_A, auth
from tests.fakes import FakeSupabase


def diner_view(db: FakeSupabase, slug: str = "alpha"):
    """Assemble the nested restaurant graph PostgREST would return, then build the diner payload."""
    rest = dict(next(r for r in db.tables["restaurants"] if r["slug"] == slug))
    menu = dict(next(m for m in db.tables["menus"] if m["restaurant_id"] == rest["id"]))
    cats = []
    for c in db.tables["categories"]:
        if c["menu_id"] != menu["id"]:
            continue
        items = []
        for i in db.tables["menu_items"]:
            if i["category_id"] == c["id"]:
                items.append(
                    {**i, "item_variants": [v for v in db.tables.get("item_variants", []) if v["menu_item_id"] == i["id"]]}
                )
        cats.append({**c, "menu_items": items})
    menu["categories"] = cats
    return _build_menu_payload(rest, menu)


def diner_item(db: FakeSupabase, item_id: str):
    for c in diner_view(db).menu.categories:
        for i in c.items:
            if i.id == item_id:
                return i
    raise AssertionError(f"{item_id} not visible to diner")


def diner_unit_price(item) -> float:
    """Price the diner UI charges: variants[0].price if any, else base_price (see ItemBottomSheet.tsx)."""
    return item.variants[0].price if item.variants else item.base_price


def test_owner_price_edit_reaches_diner(client, fake_db) -> None:
    r = client.patch("/api/owner/alpha/items/item-A1", json={"base_price": 42.5}, headers=auth(OWNER_A))
    assert r.status_code == 200
    assert r.json()["item"]["base_price"] == 42.5
    assert diner_unit_price(diner_item(fake_db, "item-A1")) == 42.5


def test_owner_availability_edit_reaches_diner(client, fake_db) -> None:
    client.patch("/api/owner/alpha/items/item-A1", json={"is_available": False}, headers=auth(OWNER_A))
    assert diner_item(fake_db, "item-A1").is_available is False


def test_zero_price_is_kept_not_treated_as_missing(client, fake_db) -> None:
    client.patch("/api/owner/alpha/items/item-A1", json={"base_price": 0}, headers=auth(OWNER_A))
    assert diner_unit_price(diner_item(fake_db, "item-A1")) == 0


def test_new_item_appears_for_diner_with_its_price(client, fake_db) -> None:
    r = client.post(
        "/api/owner/alpha/categories/cat-A/items",
        json={"name": "  Falafel ", "base_price": 18},
        headers=auth(OWNER_A),
    )
    assert r.status_code == 200, r.text
    new_id = next(i["id"] for i in fake_db.tables["menu_items"] if i["name"] == "Falafel")
    item = diner_item(fake_db, new_id)
    assert (item.name, diner_unit_price(item)) == ("Falafel", 18)


def test_create_rejects_negative_price(client) -> None:
    r = client.post(
        "/api/owner/alpha/categories/cat-A/items",
        json={"name": "x", "base_price": -1},
        headers=auth(OWNER_A),
    )
    assert r.status_code == 422


def test_edit_does_not_leak_price_between_items(client, fake_db) -> None:
    client.patch("/api/owner/alpha/items/item-A1", json={"base_price": 99}, headers=auth(OWNER_A))
    assert diner_unit_price(diner_item(fake_db, "item-A2")) == 20.0


@pytest.mark.xfail(
    strict=True,
    reason="BUG: owner edits base_price only, but the diner UI charges variants[0].price when a variant exists",
)
def test_price_edit_reaches_diner_when_item_has_a_variant(client, fake_db) -> None:
    fake_db.add("item_variants", id="var-1", menu_item_id="item-A1", name="Regular", price=10.0)
    client.patch("/api/owner/alpha/items/item-A1", json={"base_price": 42.5}, headers=auth(OWNER_A))
    assert diner_unit_price(diner_item(fake_db, "item-A1")) == 42.5


@pytest.mark.xfail(
    strict=True,
    reason="BUG: PATCH item accepts a negative base_price although create rejects it",
)
def test_patch_rejects_negative_price(client) -> None:
    r = client.patch("/api/owner/alpha/items/item-A1", json={"base_price": -5}, headers=auth(OWNER_A))
    assert r.status_code == 422
