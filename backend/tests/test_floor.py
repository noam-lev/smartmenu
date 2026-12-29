from __future__ import annotations

import uuid

import pytest

from db.stores import platform_flags
from tests.conftest import OWNER_A, OWNER_B, auth
from tests.fakes import FakeSupabase

WAITER = "waiter-1"
BASE = "/api/owner/alpha"


@pytest.fixture(autouse=True)
def _setup(fake_db: FakeSupabase):
    platform_flags.reset_cache()
    restaurant = next(r for r in fake_db.tables["restaurants"] if r["id"] == "rest-A")
    restaurant["settings"] = {"ordering": {"tables": True, "channels": {"waiter": True}, "table_count": 5}}
    fake_db.add("subscriptions", id="s", restaurant_id="rest-A", plan_tier="pro", status="active")
    fake_db.tokens[f"tok-{WAITER}"] = WAITER
    fake_db.add("restaurant_members", id="m-w", restaurant_id="rest-A", user_id=WAITER, role="staff")
    yield
    platform_flags.reset_cache()


def _place(client, table: int) -> None:
    body = {"lines": [{"item_id": "item-A1", "quantity": 1}], "idempotency_key": str(uuid.uuid4()),
            "table_number": table}
    assert client.post(f"{BASE}/staff-orders", json=body, headers=auth(WAITER)).status_code == 201


def _floor(client) -> dict:
    res = client.get(f"{BASE}/floor", headers=auth(WAITER))
    assert res.status_code == 200, res.text
    return res.json()


def test_table_stays_open_until_closed_and_the_next_order_starts_again(client, fake_db: FakeSupabase) -> None:
    _place(client, 2)
    _place(client, 2)
    session = _floor(client)["sessions"][0]
    assert session["table_number"] == 2 and len(session["orders"]) == 2

    assert client.get(f"{BASE}/floor", headers=auth(OWNER_B)).status_code == 403
    refused = client.post(f"{BASE}/tables/2/close", headers=auth(WAITER))
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "unserved"

    closed = client.post(f"{BASE}/tables/2/close?force=true", headers=auth(WAITER))
    assert closed.status_code == 200 and closed.json() == {"total": 20.0}
    assert all(o["served_at"] for o in fake_db.tables["orders"])
    assert fake_db.tables["table_sessions"][0]["closed_by"] == WAITER
    assert _floor(client)["sessions"] == []
    assert client.post(f"{BASE}/tables/2/close", headers=auth(WAITER)).status_code == 404

    _place(client, 2)
    assert len(_floor(client)["sessions"][0]["orders"]) == 1


def test_served_and_the_waiter_cannot_cancel_an_accepted_order(client, fake_db: FakeSupabase) -> None:
    _place(client, 1)
    order = fake_db.tables["orders"][0]
    order["id"] = "00000000-0000-0000-0000-0000000000aa"
    url = f"{BASE}/orders/{order['id']}"

    refused = client.patch(url, json={"status": "cancelled"}, headers=auth(WAITER))
    assert refused.status_code == 403
    assert client.post(f"{url}/served", headers=auth(WAITER)).status_code == 200
    assert order["status"] == "completed" and order["served_at"]
    assert client.post(f"{BASE}/tables/1/close", headers=auth(WAITER)).status_code == 200


def test_a_waiting_order_blocks_closing(client, fake_db: FakeSupabase) -> None:
    _place(client, 3)
    fake_db.tables["orders"][0]["status"] = "new"
    res = client.post(f"{BASE}/tables/3/close?force=true", headers=auth(OWNER_A))
    assert res.status_code == 409 and res.json()["detail"]["code"] == "pending_orders"


def test_a_new_order_without_a_table_is_reported(client, fake_db: FakeSupabase) -> None:
    _place(client, 1)
    fake_db.tables["orders"][0].update(status="new", table_number=None, table_session_id=None)
    assert _floor(client)["unseated"] == [fake_db.tables["orders"][0]["id"]]
