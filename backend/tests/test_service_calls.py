from __future__ import annotations

import pytest

from db.stores import platform_flags
from tests.conftest import OWNER_A, OWNER_B, auth
from tests.fakes import FakeSupabase

URL = "/api/diner/service-calls/alpha"


@pytest.fixture(autouse=True)
def _setup(fake_db: FakeSupabase):
    platform_flags.reset_cache()
    restaurant = next(r for r in fake_db.tables["restaurants"] if r["id"] == "rest-A")
    restaurant["settings"] = {"ordering": {"waiter_call": True, "tables": True, "table_count": 5}}
    fake_db.add("subscriptions", id="s", restaurant_id="rest-A", plan_tier="pro", status="active")
    yield
    platform_flags.reset_cache()


def test_call_is_listed_once_handled_and_cools_down(client, fake_db: FakeSupabase) -> None:
    for expected in ("open", "already"):
        res = client.post(URL, json={"table_number": 2, "kind": "waiter"})
        assert res.status_code == 201 and res.json() == {"status": expected}
    board = client.get("/api/owner/alpha/orders", headers=auth(OWNER_A)).json()
    assert [(c["table_number"], c["kind"]) for c in board["calls"]] == [(2, "waiter")]

    call_id = fake_db.tables["service_calls"][0]["id"]
    fake_db.tables["service_calls"][0]["id"] = "00000000-0000-0000-0000-000000000001"
    url = "/api/owner/alpha/service-calls/00000000-0000-0000-0000-000000000001"
    assert call_id
    assert client.patch(url, headers=auth(OWNER_B)).status_code == 403
    assert client.patch(url, headers=auth(OWNER_A)).status_code == 204
    # A second screen (or a double tap) handling the same call is not an error.
    assert client.patch(url, headers=auth(OWNER_A)).status_code == 204
    unknown = "/api/owner/alpha/service-calls/00000000-0000-0000-0000-000000000009"
    assert client.patch(unknown, headers=auth(OWNER_A)).status_code == 404

    again = client.post(URL, json={"table_number": 2, "kind": "waiter"})
    assert again.status_code == 429 and again.json()["detail"]["code"] == "cooldown"


def test_refused_when_off_or_unknown_table_or_too_many(client, fake_db: FakeSupabase) -> None:
    assert client.post(URL, json={"table_number": 9, "kind": "bill"}).status_code == 400
    for table in range(1, 6):
        assert client.post(URL, json={"table_number": table, "kind": "bill"}).status_code == 201
    for table in range(1, 6):
        assert client.post(URL, json={"table_number": table, "kind": "waiter"}).status_code == 201
    next(r for r in fake_db.tables["restaurants"] if r["id"] == "rest-A")["settings"] = {}
    assert client.post(URL, json={"table_number": 1, "kind": "bill"}).status_code == 403
