"""ItemStore.reorder guards (pure input validation, no DB calls)."""

from __future__ import annotations

import asyncio

from db.stores.items import ItemStore


def _store(owner: str) -> ItemStore:
    store = ItemStore.__new__(ItemStore)
    store._category_restaurant_id = lambda category_id: owner  # type: ignore[method-assign]
    return store


def _reorder(store: ItemStore, updates: list[dict]) -> bool:
    return asyncio.run(store.reorder("cat-1", "r1", updates))


def test_reorder_rejects_foreign_category() -> None:
    assert _reorder(_store("r2"), [{"item_id": "a", "sort_order": 0}]) is False


def test_reorder_rejects_duplicate_item_ids() -> None:
    updates = [{"item_id": "a", "sort_order": 0}, {"item_id": "a", "sort_order": 1}]
    assert _reorder(_store("r1"), updates) is False


def test_reorder_rejects_missing_item_id() -> None:
    assert _reorder(_store("r1"), [{"sort_order": 0}]) is False
