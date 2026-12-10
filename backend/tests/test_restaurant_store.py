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
