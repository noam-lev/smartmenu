"""Dishes with several sizes: owner editing, diner menu, ordering and publishing a draft."""

import uuid

from core.draft_menu import coerce_menu, merge_translation, to_spec_categories
from tests.conftest import OWNER_A
from tests.test_orders import _setup, body, post  # noqa: F401  (autouse ordering fixture)

AUTH = {"Authorization": f"Bearer tok-{OWNER_A}"}
SIZES = [
    {"name": "Large", "price": 18, "translations": {"he": {"name": "גדול"}}},
    {"name": "Small", "price": 10, "translations": {"he": {"name": "קטן"}}},
]


def _patch(client, **fields):
    return client.patch("/api/owner/alpha/items/item-A1", json=fields, headers=AUTH)


def _variants(fake_db):
    return [v for v in fake_db.tables["item_variants"] if v["menu_item_id"] == "item-A1"]


def test_owner_sets_and_removes_sizes(client, fake_db) -> None:
    res = _patch(client, sizes=SIZES, base_price=99)
    assert res.status_code == 200, res.text
    assert sorted((v["name"], v["price"]) for v in _variants(fake_db)) == [("Large", 18), ("Small", 10)]
    item = next(i for i in fake_db.tables["menu_items"] if i["id"] == "item-A1")
    assert item["base_price"] == 10  # the cheapest size, not what the client sent

    assert _patch(client, sizes=[], base_price=12).status_code == 200
    assert [(v["name"], v["price"]) for v in _variants(fake_db)] == [("Regular", 12)]


def test_one_size_or_two_with_one_name_are_rejected(client) -> None:
    assert _patch(client, sizes=SIZES[:1]).status_code == 422
    assert _patch(client, sizes=[SIZES[0], SIZES[0]]).status_code == 422


def test_ordering_a_size_is_billed_and_named(client, fake_db) -> None:
    _patch(client, sizes=SIZES)
    large = next(v for v in _variants(fake_db) if v["name"] == "Large")
    line = {"item_id": "item-A1", "quantity": 1, "variant_id": large["id"]}
    res = post(client, body(lines=[line]))
    assert res.status_code == 201, res.text
    assert fake_db.tables["orders"][-1]["subtotal"] == 18
    assert fake_db.tables["order_lines"][-1]["variant_name"] == "גדול"  # in the restaurant's language

    # Without a size the cheapest one is billed.
    res = post(client, body(lines=[{"item_id": "item-A1", "quantity": 1}], idempotency_key=str(uuid.uuid4())))
    assert res.status_code == 201, res.text
    assert fake_db.tables["orders"][-1]["subtotal"] == 10


def test_draft_sizes_reach_the_publish_spec_and_translation() -> None:
    menu = coerce_menu(
        {"categories": [{"name": "Bakery", "items": [{"name": "Bureka", "base_price": 0, "sizes": [
            {"name": "Small", "price": 10}, {"name": "Large", "price": 18}]}]}]},
        "en",
    )
    translated = {"categories": [{"name": "מאפים", "items": [{"name": "בורקס", "sizes": ["קטן", "גדול"]}]}]}
    assert merge_translation(menu, translated, "he")
    item = to_spec_categories(menu, "en")[0]["items"][0]
    assert item["base_price"] == 10
    assert [(s["name"], s["price"], s["translations"]["he"]["name"]) for s in item["sizes"]] == [
        ("Small", 10, "קטן"), ("Large", 18, "גדול")]
