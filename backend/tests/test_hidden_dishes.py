"""A hidden dish: kept for owners and waiters, never sent to diners, never orderable."""

from __future__ import annotations

from core.menu_localize import slim_menu_payload
from db.stores.menu_read import _visible_item_count, _without_hidden
from tests.conftest import OWNER_A, auth
from tests.fakes import FakeSupabase
from tests.test_price_consistency import diner_view


def _hide(client, item_id: str = "item-A1"):
    return client.patch(f"/api/owner/alpha/items/{item_id}", json={"is_visible": False}, headers=auth(OWNER_A))


def _items(payload):
    return {i.id: i for c in payload.menu.categories for i in c.items}


def test_owner_hides_and_shows_a_dish(client, fake_db: FakeSupabase) -> None:
    res = _hide(client)
    assert res.status_code == 200
    assert res.json()["item"]["is_visible"] is False
    client.patch("/api/owner/alpha/items/item-A1", json={"is_visible": True}, headers=auth(OWNER_A))
    assert _items(diner_view(fake_db))["item-A1"].is_visible is True


def test_hidden_dish_is_dropped_for_diners_and_flagged_for_staff(client, fake_db: FakeSupabase) -> None:
    _hide(client)
    full = diner_view(fake_db)
    assert "item-A1" not in _items(_without_hidden(full, keep_dishes=False))
    assert _items(slim_menu_payload(_without_hidden(full, keep_dishes=True), "en"))["item-A1"].is_visible is False
    assert _visible_item_count(full) == len(_items(full)) - 1
    assert "item-A1" in _items(full)  # the cached tree the owner editor reads is untouched


def test_offers_of_a_hidden_dish_are_dropped(client, fake_db: FakeSupabase) -> None:
    fake_db.add(
        "menu_items",
        **{**fake_db.tables["menu_items"][0], "id": "item-extra", "name": "Extra", "is_visible": False},
    )
    full = diner_view(fake_db)
    trigger = _items(full)["item-A1"]
    from db.mappers import _build_upsell_rule

    rule = _build_upsell_rule(
        {"id": "u1", "offer_item": {"id": "item-extra", "restaurant_id": "rest-A", "is_visible": False}},
        "rest-A",
    )
    trigger.upsell_rules.append(rule)
    assert _items(_without_hidden(full, keep_dishes=True))["item-A1"].upsell_rules == []


def test_staff_menu_is_for_the_team_only(client) -> None:
    assert client.get("/api/owner/alpha/staff-menu").status_code == 401
    assert client.get("/api/owner/alpha/staff-menu", headers=auth("owner-b")).status_code in (401, 403)
