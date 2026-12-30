"""Tenant isolation: owners must not write into another restaurant's category."""

from __future__ import annotations

import asyncio
from typing import Any

from db.stores.items import ItemStore


def _make_dal(category_owner: str | None) -> tuple[ItemStore, list[dict[str, Any]]]:
    dal = ItemStore.__new__(ItemStore)
    inserted: list[dict[str, Any]] = []
    resolved = None if category_owner is None else (category_owner, "menu-1")
    dal._resolve_category_restaurant_menu = lambda category_id: resolved  # type: ignore[method-assign]
    dal._next_sort_order_for_category = lambda category_id: 0  # type: ignore[method-assign]

    def insert(row: dict[str, Any]) -> dict[str, Any]:
        inserted.append(row)
        return {"id": "item-1"}

    dal._insert_menu_item_row = insert  # type: ignore[method-assign]
    dal._fetch_menu_item_owner_snapshot_full = lambda item_id: {"id": item_id}  # type: ignore[method-assign]
    return dal, inserted


FIELDS = {"name": "Pizza", "base_price": 10}


def test_create_item_rejects_category_of_other_restaurant() -> None:
    dal, inserted = _make_dal(category_owner="restaurant-B")
    result = asyncio.run(dal.create("cat-1", dict(FIELDS), "restaurant-A"))
    assert result is None
    assert inserted == []


def test_create_item_allows_own_category() -> None:
    dal, inserted = _make_dal(category_owner="restaurant-A")
    result = asyncio.run(dal.create("cat-1", dict(FIELDS), "restaurant-A"))
    assert result == {"id": "item-1"}
    assert inserted[0]["restaurant_id"] == "restaurant-A"


def test_create_item_missing_category() -> None:
    dal, inserted = _make_dal(category_owner=None)
    assert asyncio.run(dal.create("nope", dict(FIELDS), "restaurant-A")) is None
    assert inserted == []


# --- HTTP-level isolation: owner A (slug "alpha") using restaurant B's ids ----------
# Each case must be refused AND leave every row of restaurant B untouched.

import pytest  # noqa: E402

from tests.conftest import OWNER_A, auth  # noqa: E402

CROSS_TENANT_CASES = [
    ("PATCH", "/items/item-B1", {"name": "hacked", "base_price": 1}),
    ("DELETE", "/items/item-B1", None),
    ("POST", "/categories/cat-B/items", {"name": "x", "base_price": 1}),
    ("PATCH", "/categories/cat-B", {"locale": "en", "name": "hacked"}),
    ("DELETE", "/categories/cat-B", None),
    ("PUT", "/categories/reorder", {"category_ids": ["cat-B2", "cat-B"]}),
    ("PATCH", "/categories/cat-B/items/reorder", {"items": [{"item_id": "item-B1", "sort_order": 9}]}),
    ("PATCH", "/upsells/up-B", {"locale": "en", "message": "hacked"}),
    ("DELETE", "/upsells/up-B", None),
    ("POST", "/items/item-B1/upsells", {"offer_item_id": "item-A1", "discount_price": 1}),
    ("POST", "/items/item-A1/upsells", {"offer_item_id": "item-B1", "discount_price": 1}),
    ("PATCH", "/modifier-groups/grp-B", {"name": "hacked", "options": [{"name": "o"}]}),
    ("DELETE", "/modifier-groups/grp-B", None),
    ("POST", "/items/item-B1/modifier-groups/grp-A", None),
    ("POST", "/items/item-A1/modifier-groups/grp-B", None),
    ("DELETE", "/items/item-B1/modifier-groups/grp-B", None),
]


@pytest.mark.parametrize(
    ("method", "suffix", "body"),
    CROSS_TENANT_CASES,
    ids=[f"{m} {s}" for m, s, _ in CROSS_TENANT_CASES],
)
def test_owner_cannot_touch_other_restaurants_rows(client, fake_db, method, suffix, body) -> None:
    before_b = fake_db.snapshot("rest-B")
    r = client.request(method, f"/api/owner/alpha{suffix}", json=body, headers=auth(OWNER_A))
    assert r.status_code in (400, 404, 422), (r.status_code, r.text)
    assert fake_db.snapshot("rest-B") == before_b


def test_owner_can_edit_own_rows_through_same_routes(client, fake_db) -> None:
    """Guards against the isolation tests passing only because everything is refused."""
    r = client.patch("/api/owner/alpha/items/item-A1", json={"name": "ok"}, headers=auth(OWNER_A))
    assert r.status_code == 200
    r = client.delete("/api/owner/alpha/upsells/up-A", headers=auth(OWNER_A))
    assert r.status_code == 200


def test_owner_creating_category_lands_in_own_restaurant(client, fake_db) -> None:
    before_b = fake_db.snapshot("rest-B")
    r = client.post(
        "/api/owner/alpha/categories",
        json={"locale": "en", "name": "New"},
        headers=auth(OWNER_A),
    )
    assert r.status_code == 200, r.text
    assert fake_db.snapshot("rest-B") == before_b
    new = [c for c in fake_db.tables["categories"] if c["name"] != "Mains" and c["name"] != "Drinks"]
    assert new and all(c["menu_id"] == "menu-A" for c in new)


def test_delete_image_rejects_other_tenants_folder(client) -> None:
    url = "https://res.cloudinary.com/x/image/upload/v1/smartmenu/bravo/pic.jpg"
    r = client.post("/api/owner/alpha/delete-image", json={"file_url": url}, headers=auth(OWNER_A))
    assert r.status_code == 403
    sneaky = "https://res.cloudinary.com/x/image/upload/v1/xsmartmenu/alpha/pic.jpg"
    r = client.post("/api/owner/alpha/delete-image", json={"file_url": sneaky}, headers=auth(OWNER_A))
    assert r.status_code == 403


def test_delete_image_ignores_folder_names_outside_the_path(client, monkeypatch) -> None:
    deleted: list[str] = []
    monkeypatch.setattr("api.routes.owner.cloudinary_delete", lambda url: deleted.append(url) or True)
    url = "https://res.cloudinary.com/x/image/upload/v1/smartmenu/bravo/pic.jpg?x=/smartmenu/alpha/"
    r = client.post("/api/owner/alpha/delete-image", json={"file_url": url}, headers=auth(OWNER_A))
    assert r.status_code == 403
    assert deleted == []
