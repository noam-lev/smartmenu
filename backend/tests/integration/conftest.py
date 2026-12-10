"""Integration fixtures: the real DAL against a real PostgREST over a migrated Postgres.

Enabled only when SUPABASE_TEST_URL (PostgREST base URL) and SUPABASE_TEST_JWT_SECRET are set;
CI's `backend-integration` workflow provides both. Everything else skips.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import uuid
from typing import Any

import pytest
from supabase import Client, create_client

from db.supabase_dal import SupabaseDAL

TEST_URL = os.getenv("SUPABASE_TEST_URL", "")
JWT_SECRET = os.getenv("SUPABASE_TEST_JWT_SECRET", "")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if TEST_URL and JWT_SECRET:
        return
    skip = pytest.mark.skip(reason="SUPABASE_TEST_URL / SUPABASE_TEST_JWT_SECRET not set")
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _service_jwt() -> str:
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = _b64(json.dumps({"role": "service_role"}).encode())
    sig = hmac.new(JWT_SECRET.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64(sig)}"


@pytest.fixture(scope="session")
def client() -> Client:
    c = create_client(TEST_URL, _service_jwt())
    # supabase-py appends /rest/v1; a bare PostgREST serves at the root.
    c.rest_url = TEST_URL.rstrip("/")  # type: ignore[assignment]
    return c


@pytest.fixture()
def dal(client: Client) -> SupabaseDAL:
    return SupabaseDAL(client=client)


class Seeded:
    """One restaurant with a menu, two categories and two items; unique slug per test."""

    def __init__(self, client: Client, tag: str) -> None:
        def ins(table: str, row: dict[str, Any]) -> dict[str, Any]:
            return client.table(table).insert(row).execute().data[0]

        self.slug = f"it-{tag}-{uuid.uuid4().hex[:8]}"
        self.restaurant_id = ins("restaurants", {"name": f"Resto {tag}", "slug": self.slug})["id"]
        self.menu_id = ins(
            "menus", {"restaurant_id": self.restaurant_id, "name": "Main", "is_active": True}
        )["id"]
        self.cat_a = ins("categories", {"menu_id": self.menu_id, "name": "Mains", "sort_order": 0})["id"]
        self.cat_b = ins("categories", {"menu_id": self.menu_id, "name": "Drinks", "sort_order": 1})["id"]
        self.item_a = self._item(ins, "Burger", self.cat_a, 40)
        self.item_b = self._item(ins, "Cola", self.cat_b, 10)

    def _item(self, ins: Any, name: str, category_id: str, price: float) -> str:
        item = ins(
            "menu_items",
            {
                "restaurant_id": self.restaurant_id,
                "menu_id": self.menu_id,
                "category_id": category_id,
                "name": name,
                "base_price": price,
            },
        )
        ins("item_variants", {"menu_item_id": item["id"], "name": "Regular", "price": price})
        return item["id"]


@pytest.fixture()
def seeded(client: Client) -> Seeded:
    return Seeded(client, "a")


@pytest.fixture()
def other(client: Client) -> Seeded:
    """A second restaurant, to prove tenant isolation."""
    return Seeded(client, "b")
