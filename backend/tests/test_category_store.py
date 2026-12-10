"""CategoryStore rules against the in-memory fake client: tenancy, ordering, cascade delete."""

from __future__ import annotations

import asyncio
from typing import Any

from db.stores.categories import CategoryStore

from tests.fakes import FakeSupabase


def _store() -> tuple[CategoryStore, FakeSupabase]:
    db = FakeSupabase()
    db.add("restaurants", id="rest-A", settings={"default_locale": "he"})
    db.add("restaurants", id="rest-B", settings={})
    db.add("menus", id="menu-A", restaurant_id="rest-A", name="Menu", is_active=True)
    db.add("menus", id="menu-B", restaurant_id="rest-B", name="Menu", is_active=True)
    db.add("categories", id="c1", menu_id="menu-A", name="Mains", sort_order=0, translations={})
    db.add("categories", id="c2", menu_id="menu-A", name="Drinks", sort_order=1, translations={})
    db.add("categories", id="cb", menu_id="menu-B", name="Other", sort_order=0, translations={})
    return CategoryStore(db), db  # type: ignore[arg-type]


def run(coro: Any) -> Any:
    return asyncio.run(coro)


def _cat(db: FakeSupabase, cid: str) -> dict[str, Any]:
    return next(c for c in db.tables["categories"] if c["id"] == cid)


def test_create_appends_after_last_category_and_normalizes_color() -> None:
    store, db = _store()
    created = run(store.create("rest-A", {"name": "Desserts", "locale": "en", "header_color": "#ABCDEF"}))
    assert created is not None
    row = _cat(db, created["id"])
    assert row["menu_id"] == "menu-A" and row["sort_order"] == 2
    assert str(row["header_color"]).lower() == "#abcdef"


def test_create_rejects_blank_name_and_restaurant_without_active_menu() -> None:
    store, db = _store()
    assert run(store.create("rest-A", {"name": "   "})) is None
    db.add("restaurants", id="rest-C", settings={})
    assert run(store.create("rest-C", {"name": "X"})) is None


def test_rename_writes_default_locale_column_only_for_default_locale() -> None:
    store, db = _store()
    assert run(store.update("c1", "rest-A", locale="en", name="  Main dishes ")) is not None
    row = _cat(db, "c1")
    assert row["translations"]["en"]["name"] == "Main dishes"
    assert row["name"] == "Mains"  # en is not the restaurant's default locale (he)
    assert run(store.update("c1", "rest-A", locale="he", name="עיקריות")) is not None
    assert _cat(db, "c1")["name"] == "עיקריות"


def test_other_restaurant_cannot_rename_recolor_or_delete() -> None:
    store, db = _store()
    assert run(store.update("c1", "rest-B", locale="en", name="Hacked")) is None
    assert run(store.update("c1", "rest-B", header_color="#000000", update_header_color=True)) is None
    assert run(store.delete("c1", "rest-B")) is False
    assert _cat(db, "c1")["name"] == "Mains"


def test_delete_cascades_to_items_variants_and_upsells() -> None:
    store, db = _store()
    db.add("menu_items", id="i1", restaurant_id="rest-A", menu_id="menu-A", category_id="c1", name="x", base_price=1)
    db.add("menu_items", id="i2", restaurant_id="rest-A", menu_id="menu-A", category_id="c2", name="y", base_price=1)
    db.add("item_variants", id="v1", menu_item_id="i1", name="Regular", price=1)
    db.add("upsell_rules", id="u1", restaurant_id="rest-A", trigger_item_id="i1", offer_item_id="i2")
    db.add("upsell_rules", id="u2", restaurant_id="rest-A", trigger_item_id="i2", offer_item_id="i1")
    assert run(store.delete("c1", "rest-A")) is True
    assert [i["id"] for i in db.tables["menu_items"]] == ["i2"]
    assert db.tables["item_variants"] == []
    assert db.tables["upsell_rules"] == []  # rules pointing at the removed item go too
    assert [c["id"] for c in db.tables["categories"]] == ["c2", "cb"]


def test_reorder_sets_positions_for_the_active_menu() -> None:
    store, db = _store()
    assert run(store.reorder("rest-A", ["c2", "c1"])) is True
    assert (_cat(db, "c2")["sort_order"], _cat(db, "c1")["sort_order"]) == (0, 1)


def test_reorder_rejects_foreign_unknown_duplicate_and_blank_ids() -> None:
    store, db = _store()
    assert run(store.reorder("rest-A", ["c1", "cb"])) is False  # other restaurant's category
    assert run(store.reorder("rest-A", ["c1", "nope"])) is False
    assert run(store.reorder("rest-A", ["c1", "c1"])) is False
    assert run(store.reorder("rest-A", ["c1", " "])) is False
    assert _cat(db, "c1")["sort_order"] == 0  # nothing was written
    assert run(store.reorder("rest-A", [])) is True
