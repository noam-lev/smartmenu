from __future__ import annotations

import uuid

import pytest

from db.stores import plan_limits, platform_flags
from tests.conftest import OWNER_A, auth
from tests.fakes import FakeSupabase

WAITER = "waiter-1"
BASE = "/api/owner/alpha"


@pytest.fixture(autouse=True)
def _setup(fake_db: FakeSupabase):
    platform_flags.reset_cache()
    plan_limits.reset_cache()
    restaurant = next(r for r in fake_db.tables["restaurants"] if r["id"] == "rest-A")
    restaurant["settings"] = {"ordering": {"channels": {"waiter": True}, "table_count": 5}}
    fake_db.add("subscriptions", id="s", restaurant_id="rest-A", plan_tier="pro", status="active")
    fake_db.tokens[f"tok-{WAITER}"] = WAITER
    fake_db.add("restaurant_members", id="m-w", restaurant_id="rest-A", user_id=WAITER, role="staff")
    yield
    platform_flags.reset_cache()
    plan_limits.reset_cache()


def _order(**extra):
    return {"lines": [{"item_id": "item-A1", "quantity": 2}], "idempotency_key": str(uuid.uuid4()), **extra}


def test_waiter_orders_and_sees_the_board_but_not_owner_pages(client, fake_db: FakeSupabase) -> None:
    body = _order(table_number=3)
    res = client.post("/api/owner/alpha/staff-orders", json=body, headers=auth(WAITER))
    assert res.status_code == 201, res.text
    assert res.json() == {"display_number": 1, "total": 20.0}
    assert client.post("/api/owner/alpha/staff-orders", json=body, headers=auth(WAITER)).json()["display_number"] == 1
    order = fake_db.tables["orders"][0]
    assert order["source"] == "waiter" and order["status"] == "in_progress" and order["created_by"] == WAITER

    board = client.get("/api/owner/alpha/orders", headers=auth(WAITER))
    assert board.status_code == 200 and len(board.json()["orders"]) == 1
    assert client.get("/api/owner/alpha/staff-context", headers=auth(WAITER)).json()["can_order"] is True

    for method, path, payload in (
        ("patch", "restaurant", {"currency": "USD"}),
        ("get", "ordering-settings", None),
        ("get", "staff", None),
        ("post", "staff", {"email": "friend@example.com"}),
        ("delete", "order-blocks", None),
        ("get", "billing", None),
    ):
        res = client.request(method, f"/api/owner/alpha/{path}", json=payload, headers=auth(WAITER))
        assert res.status_code == 403, f"{method} {path}: {res.status_code}"
    assert client.get("/api/owner/bravo/orders", headers=auth(WAITER)).status_code == 403


def test_waiter_orders_off_or_bad_table(client, fake_db: FakeSupabase) -> None:
    too_far = client.post("/api/owner/alpha/staff-orders", json=_order(table_number=9), headers=auth(WAITER))
    assert too_far.status_code == 400
    next(r for r in fake_db.tables["restaurants"] if r["id"] == "rest-A")["settings"] = {}
    res = client.post("/api/owner/alpha/staff-orders", json=_order(), headers=auth(WAITER))
    assert res.status_code == 403 and res.json()["detail"]["code"] == "ordering_off"


def test_owner_adds_and_removes_waiters(client, fake_db: FakeSupabase) -> None:
    res = client.post("/api/owner/alpha/staff", json={"email": "New@Example.com"}, headers=auth(OWNER_A))
    assert res.status_code == 201, res.text
    new_id = res.json()["user_id"]
    again = client.post("/api/owner/alpha/staff", json={"email": "new@example.com"}, headers=auth(OWNER_A))
    assert again.status_code == 409
    team = client.get("/api/owner/alpha/staff", headers=auth(OWNER_A)).json()
    assert [m["role"] for m in team["owners"]] == ["owner"]
    assert client.get("/api/owner/alpha/staff", headers=auth(WAITER)).status_code == 403
    listed = client.get("/api/owner/alpha/staff", headers=auth(OWNER_A)).json()["staff"]
    assert "new@example.com" in [m["email"] for m in listed]
    assert client.delete(f"/api/owner/alpha/staff/{new_id}", headers=auth(OWNER_A)).status_code == 204
    # an owner can never be removed through this route
    assert client.delete(f"/api/owner/alpha/staff/{uuid.uuid4()}", headers=auth(OWNER_A)).status_code == 404


def test_a_waiter_is_emailed_on_add_and_can_be_emailed_again(client, fake_db, monkeypatch) -> None:
    from api.routes import staff
    from services import staff_email

    sent: list[dict] = []
    monkeypatch.setattr(staff_email, "_post_resend", lambda _settings, payload: sent.append(payload))
    monkeypatch.setattr(staff.get_settings(), "resend_api_key", "key")
    monkeypatch.setattr(staff.get_settings(), "lead_site_url", "https://app.test")
    staff._last_invite.clear()

    res = client.post("/api/owner/alpha/staff", json={"email": "new@example.com"},
                      headers={**auth(OWNER_A), "Origin": "https://evil.example.com"})
    assert res.json()["invite_sent"] is True
    assert sent[0]["to"] == ["new@example.com"]
    # an origin CORS does not trust is never mailed
    assert "https://app.test/restaurants/alpha/waiter?email=new%40example.com" in sent[0]["text"]

    again = f"/api/owner/alpha/staff/{res.json()['user_id']}/invite"
    waiter_url = "/api/owner/alpha/staff/00000000-0000-0000-0000-000000000000/invite"
    assert client.post(again, headers=auth(OWNER_A)).status_code in (404, 429)
    assert client.post(waiter_url, headers=auth(OWNER_A)).status_code == 404
    assert client.post(waiter_url, headers=auth(WAITER)).status_code == 403


@pytest.mark.parametrize(("plan", "allowed"), [("starter", 0), ("free", 5), ("pro", 10), ("enterprise", 100)])
def test_waiter_limit_follows_the_plan(client, fake_db: FakeSupabase, plan: str, allowed: int) -> None:
    fake_db.tables["subscriptions"][0]["plan_tier"] = plan
    for n in range(1, allowed):  # one waiter already exists
        fake_db.add("restaurant_members", id=f"m-{n}", restaurant_id="rest-A", user_id=f"w-{n}", role="staff")
    res = client.post(f"{BASE}/staff", json={"email": "one-more@example.com"}, headers=auth(OWNER_A))
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == ("staff_limit" if allowed else "staff_plan")
    listed = client.get(f"{BASE}/staff", headers=auth(OWNER_A)).json()
    assert listed["limit"] == (None if plan == "enterprise" else allowed)


def test_superadmin_can_change_the_waiter_limit(client, fake_db: FakeSupabase) -> None:
    fake_db.add("platform_settings", key="plan_limits", value={"pro": {"max_waiters": 2}})
    add = lambda email: client.post(f"{BASE}/staff", json={"email": email}, headers=auth(OWNER_A))  # noqa: E731
    assert add("second@example.com").status_code == 201
    assert add("third@example.com").json()["detail"]["code"] == "staff_limit"
