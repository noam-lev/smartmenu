"""ModifierStore tenancy and lifecycle rules, against the in-memory fake client."""

from __future__ import annotations

import asyncio
from typing import Any

from db.stores.modifiers import ModifierStore

from tests.fakes import FakeSupabase


def _store() -> tuple[ModifierStore, FakeSupabase]:
    db = FakeSupabase()
    db.add("restaurants", id="rest-A", settings={})
    db.add("restaurants", id="rest-B", settings={})
    db.add("menu_items", id="a1", restaurant_id="rest-A", name="a1", base_price=1)
    db.add("menu_items", id="a2", restaurant_id="rest-A", name="a2", base_price=1)
    db.add("menu_items", id="b1", restaurant_id="rest-B", name="b1", base_price=1)
    db.add("modifier_groups", id="gA", restaurant_id="rest-A", name="Extras")
    db.add("modifier_groups", id="gB", restaurant_id="rest-B", name="Extras")
    return ModifierStore(db), db  # type: ignore[arg-type]


def run(coro: Any) -> Any:
    return asyncio.run(coro)


def _links(db: FakeSupabase) -> list[dict[str, Any]]:
    return db.tables.get("menu_item_modifier_groups", [])


def test_attach_appends_with_increasing_sort_order() -> None:
    store, db = _store()
    db.add("modifier_groups", id="gA2", restaurant_id="rest-A", name="Size")
    assert run(store.attach("a1", "gA", "rest-A")) is True
    assert run(store.attach("a1", "gA2", "rest-A")) is True
    assert [l["sort_order"] for l in _links(db)] == [0, 1]


def test_attach_rejects_duplicates_and_foreign_item_or_group() -> None:
    store, db = _store()
    assert run(store.attach("a1", "gA", "rest-A")) is True
    assert run(store.attach("a1", "gA", "rest-A")) is False  # already attached
    assert run(store.attach("b1", "gA", "rest-A")) is False  # item of another restaurant
    assert run(store.attach("a2", "gB", "rest-A")) is False  # group of another restaurant
    assert len(_links(db)) == 1


def test_detach_only_own_items() -> None:
    store, db = _store()
    run(store.attach("a1", "gA", "rest-A"))
    assert run(store.detach("a1", "gA", "rest-B")) is False
    assert len(_links(db)) == 1
    assert run(store.detach("a1", "gA", "rest-A")) is True
    assert _links(db) == []
    assert run(store.detach("a1", "gA", "rest-A")) is False  # nothing left to detach


def test_delete_group_reports_not_found_attached_and_success() -> None:
    store, db = _store()
    assert run(store.delete_group("gA", "rest-B")) == "not_found"  # another restaurant's group
    run(store.attach("a1", "gA", "rest-A"))
    assert run(store.delete_group("gA", "rest-A")) == "attached"  # still used by an item
    run(store.detach("a1", "gA", "rest-A"))
    assert run(store.delete_group("gA", "rest-A")) is None
    assert [g["id"] for g in db.tables["modifier_groups"]] == ["gB"]


def test_create_group_rejects_foreign_item_and_bad_input() -> None:
    store, _ = _store()
    good = {"name": "Extras", "options": [{"name": "Cheese", "price_delta": 1}]}
    assert run(store.create_group_atomic("rest-A", "b1", dict(good))) is None  # foreign item
    assert run(store.create_group_atomic("rest-A", "a1", {**good, "options": []})) is None
    assert run(store.create_group_atomic("rest-A", "a1", {**good, "name": "  "})) is None
    assert run(store.create_group_atomic("rest-A", "a1", {**good, "min_select": 3, "max_select": 1})) is None


def test_assignments_are_grouped_by_item_and_sorted() -> None:
    store, db = _store()
    for i, (item, group, order) in enumerate((("a1", "gA", 2), ("a1", "gA2", 1), ("a2", "gA", 0))):
        db.add("menu_item_modifier_groups", id=f"l{i}", menu_item_id=item, modifier_group_id=group, sort_order=order)
    by_item = store.fetch_assignments_by_item_ids(["a1", "a2"])
    assert [r["sort_order"] for r in by_item["a1"]] == [1, 2]
    assert len(by_item["a2"]) == 1
    assert store.fetch_assignments_by_item_ids([]) == {}
