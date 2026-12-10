"""UpsellStore tenancy and message rules, against the in-memory fake client."""

from __future__ import annotations

import asyncio
from typing import Any

from db.stores.upsells import UpsellStore

from tests.fakes import FakeSupabase


def _store() -> tuple[UpsellStore, FakeSupabase]:
    db = FakeSupabase()
    db.add("restaurants", id="rest-A", settings={"default_locale": "he"})
    db.add("restaurants", id="rest-B", settings={})
    for rid, items in (("rest-A", ("a1", "a2")), ("rest-B", ("b1",))):
        for iid in items:
            db.add("menu_items", id=iid, restaurant_id=rid, name=iid, base_price=1)
    return UpsellStore(db), db  # type: ignore[arg-type]


def run(coro: Any) -> Any:
    return asyncio.run(coro)


def test_create_links_two_items_of_the_same_restaurant() -> None:
    store, db = _store()
    rule_id = run(store.create("a1", "rest-A", {"offer_item_id": "a2", "discount_price": 5}))
    assert rule_id
    assert db.tables.get("upsell_rules", [])[0]["restaurant_id"] == "rest-A"


def test_create_rejects_trigger_or_offer_from_another_restaurant() -> None:
    store, db = _store()
    assert run(store.create("b1", "rest-A", {"offer_item_id": "a2", "discount_price": 5})) is None
    assert run(store.create("a1", "rest-A", {"offer_item_id": "b1", "discount_price": 5})) is None
    assert db.tables.get("upsell_rules", []) == []


def test_create_rejects_self_offer_and_missing_offer() -> None:
    store, _ = _store()
    assert run(store.create("a1", "rest-A", {"offer_item_id": "a1", "discount_price": 5})) is None
    assert run(store.create("a1", "rest-A", {"discount_price": 5})) is None


def test_message_patch_updates_default_locale_column_only_for_that_locale() -> None:
    store, db = _store()
    rule_id = run(store.create("a1", "rest-A", {"offer_item_id": "a2", "discount_price": 5}))
    assert run(store.patch_message(rule_id, "rest-A", "en", "  Add fries?  "))
    row = db.tables.get("upsell_rules", [])[0]
    assert row["translations"]["en"]["custom_message"] == "Add fries?"
    assert row.get("custom_message") != "Add fries?"  # en is not the default locale (he)
    assert run(store.patch_message(rule_id, "rest-A", "he", "להוסיף צ'יפס?"))
    assert db.tables.get("upsell_rules", [])[0]["custom_message"] == "להוסיף צ'יפס?"


def test_other_restaurant_cannot_patch_or_delete() -> None:
    store, db = _store()
    rule_id = run(store.create("a1", "rest-A", {"offer_item_id": "a2", "discount_price": 5}))
    assert run(store.patch_message(rule_id, "rest-B", "en", "x")) is False
    assert run(store.delete(rule_id, "rest-B")) is False
    assert len(db.tables.get("upsell_rules", [])) == 1
    assert run(store.delete(rule_id, "rest-A")) is True
    assert db.tables.get("upsell_rules", []) == []
