"""RestaurantStore.import_full input validation (no DB calls reached)."""

from __future__ import annotations

import asyncio

import pytest

from db.stores.restaurants import RestaurantStore


def _import(payload: dict) -> None:
    store = RestaurantStore.__new__(RestaurantStore)
    asyncio.run(store.import_full(payload))


@pytest.mark.parametrize(
    "payload, message",
    [
        ({"restaurant_slug": "x", "categories": []}, "restaurant_name"),
        ({"restaurant_name": "X", "restaurant_slug": " ", "categories": []}, "restaurant_slug"),
        ({"restaurant_name": "X", "restaurant_slug": "x", "categories": "no"}, "categories"),
    ],
)
def test_import_rejects_invalid_payload(payload: dict, message: str) -> None:
    with pytest.raises(RuntimeError, match=message):
        _import(payload)


def test_list_for_user_reads_menus_from_the_restaurant_query() -> None:
    from tests.fakes import FakeSupabase

    db = FakeSupabase()
    db.add("restaurant_members", restaurant_id="r1", user_id="u1", role="owner")
    db.add(
        "restaurants",
        id="r1",
        name="R",
        slug="r",
        is_active=True,
        settings={},
        menus=[
            {"id": "m2", "name": "B", "is_active": False, "translations": None},
            {"id": "m1", "name": "A", "is_active": True, "translations": {"en": {"name": "A"}}},
        ],
    )
    store = RestaurantStore(db)
    out = store._list_restaurants_for_user_sync("u1", False)
    assert [m["id"] for m in out[0]["menus"]] == ["m1", "m2"]
    assert out[0]["role"] == "owner"
