"""Tenant isolation: owners must not write into another restaurant's category."""

from __future__ import annotations

import asyncio
from typing import Any

from db.supabase_dal import SupabaseDAL


def _make_dal(category_owner: str | None) -> tuple[SupabaseDAL, list[dict[str, Any]]]:
    dal = SupabaseDAL.__new__(SupabaseDAL)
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
    result = asyncio.run(dal.create_menu_item("cat-1", dict(FIELDS), "restaurant-A"))
    assert result is None
    assert inserted == []


def test_create_item_allows_own_category() -> None:
    dal, inserted = _make_dal(category_owner="restaurant-A")
    result = asyncio.run(dal.create_menu_item("cat-1", dict(FIELDS), "restaurant-A"))
    assert result == {"id": "item-1"}
    assert inserted[0]["restaurant_id"] == "restaurant-A"


def test_create_item_missing_category() -> None:
    dal, inserted = _make_dal(category_owner=None)
    assert asyncio.run(dal.create_menu_item("nope", dict(FIELDS), "restaurant-A")) is None
    assert inserted == []
