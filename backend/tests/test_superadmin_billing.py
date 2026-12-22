"""Superadmin vs Polar-managed subscriptions: guard, cancel (period end / now), detach."""

from __future__ import annotations

import json

import httpx
import pytest

from api.routes import superadmin_restaurants as sr
from core.config import get_settings
from services.polar_client import PolarClient
from tests.conftest import OWNER_A, SUPER, auth

SEEN: list[httpx.Request] = []


@pytest.fixture
def polar(monkeypatch):
    SEEN.clear()
    s = get_settings()
    monkeypatch.setattr(s, "polar_access_token", "tok", raising=False)
    monkeypatch.setattr(s, "polar_server", "sandbox", raising=False)

    def handler(req: httpx.Request) -> httpx.Response:
        SEEN.append(req)
        return httpx.Response(200, json={})

    monkeypatch.setattr(sr, "PolarClient", lambda settings: PolarClient(settings, transport=httpx.MockTransport(handler)))


def _polar_row(fake_db):
    fake_db.add(
        "subscriptions", id="s1", restaurant_id="rest-A", plan_tier="pro", status="active",
        payment_provider="polar", external_subscription_id="sub-1", external_customer_id="cus-1",
    )


def test_manual_change_blocked_on_polar_row(client, fake_db):
    _polar_row(fake_db)
    r = client.patch(
        "/api/superadmin/restaurants/alpha/subscription", json={"plan_tier": "starter"}, headers=auth(SUPER)
    )
    assert r.status_code == 409


def test_manual_change_still_works_without_polar(client, fake_db):
    fake_db.add("subscriptions", id="s1", restaurant_id="rest-A", plan_tier="free", status="active")
    r = client.patch("/api/superadmin/restaurants/alpha/subscription", json={"plan_tier": "pro"}, headers=auth(SUPER))
    assert r.status_code == 200


def test_cancel_at_period_end(client, fake_db, polar):
    _polar_row(fake_db)
    r = client.post("/api/superadmin/restaurants/alpha/subscription/cancel", json={}, headers=auth(SUPER))
    assert r.status_code == 200
    assert SEEN[0].method == "PATCH" and SEEN[0].url.path == "/v1/subscriptions/sub-1"
    assert json.loads(SEEN[0].content) == {"cancel_at_period_end": True}


def test_cancel_immediately_revokes(client, fake_db, polar):
    _polar_row(fake_db)
    client.post("/api/superadmin/restaurants/alpha/subscription/cancel", json={"immediate": True}, headers=auth(SUPER))
    assert json.loads(SEEN[0].content) == {"revoke": True}


def test_cancel_without_polar_subscription_is_409(client, fake_db, polar):
    r = client.post("/api/superadmin/restaurants/alpha/subscription/cancel", json={}, headers=auth(SUPER))
    assert r.status_code == 409
    assert SEEN == []


def test_detach_makes_plan_manual_again(client, fake_db, polar):
    _polar_row(fake_db)
    assert client.post("/api/superadmin/restaurants/alpha/subscription/detach", headers=auth(SUPER)).status_code == 200
    row = fake_db.tables["subscriptions"][0]
    assert row["payment_provider"] is None and row["external_subscription_id"] is None
    r = client.patch("/api/superadmin/restaurants/alpha/subscription", json={"plan_tier": "starter"}, headers=auth(SUPER))
    assert r.status_code == 200
    assert SEEN == []


def test_owners_cannot_use_superadmin_billing(client, fake_db, polar):
    _polar_row(fake_db)
    r = client.post("/api/superadmin/restaurants/alpha/subscription/cancel", json={}, headers=auth(OWNER_A))
    assert r.status_code == 403


# --- cancel now + refund the unused time -------------------------------------------------

from datetime import UTC, datetime, timedelta  # noqa: E402

from services.billing import unused_time_refund  # noqa: E402


def _period(days_left: float, length: int = 30):
    now = datetime.now(UTC)
    end = now + timedelta(days=days_left)
    return end - timedelta(days=length), end


def test_unused_time_refund_is_proportional():
    start = datetime(2026, 12, 1, tzinfo=UTC)
    end = datetime(2026, 12, 31, tzinfo=UTC)
    now = datetime(2026, 12, 16, tzinfo=UTC)
    assert unused_time_refund(10000, 0, start, end, now) == 5000
    assert unused_time_refund(10000, 4000, start, end, now) == 5000  # still within what is refundable
    assert unused_time_refund(10000, 8000, start, end, now) == 2000  # capped by what is left on the order
    assert unused_time_refund(10000, 0, start, end, end + timedelta(days=1)) == 0
    assert unused_time_refund(10000, 0, start, end, start - timedelta(days=1)) == 10000
    assert unused_time_refund(0, 0, start, end, now) == 0


@pytest.fixture
def polar_refund(monkeypatch):
    SEEN.clear()
    s = get_settings()
    monkeypatch.setattr(s, "polar_access_token", "tok", raising=False)
    monkeypatch.setattr(s, "polar_server", "sandbox", raising=False)
    start, end = _period(15)
    state = {"refund_status": 201, "sub_extra": {}}

    def handler(req: httpx.Request) -> httpx.Response:
        SEEN.append(req)
        if req.method == "GET" and req.url.path == "/v1/subscriptions/sub-1":
            return httpx.Response(200, json={"current_period_start": start.isoformat(), "current_period_end": end.isoformat(), **state["sub_extra"]})
        if req.method == "GET" and req.url.path == "/v1/orders/":
            return httpx.Response(
                200,
                json={"items": [
                    {"id": "ord-0", "status": "pending", "total_amount": 1, "refunded_amount": 0},
                    {"id": "ord-credit", "status": "paid", "total_amount": -9, "refunded_amount": 0, "currency": "ils"},
                    {"id": "ord-1", "status": "paid", "total_amount": 10000, "refunded_amount": 0, "currency": "ils"},
                ]},
            )
        if req.method == "PATCH":
            return httpx.Response(200, json={})
        if req.method == "POST" and req.url.path == "/v1/refunds/":
            return httpx.Response(state["refund_status"], json={"status": "succeeded"})
        return httpx.Response(404)

    monkeypatch.setattr(sr, "PolarClient", lambda settings: PolarClient(settings, transport=httpx.MockTransport(handler)))
    return state


def test_refund_preview_suggests_the_unused_share(client, fake_db, polar_refund):
    _polar_row(fake_db)
    data = client.get("/api/superadmin/restaurants/alpha/subscription/refund-preview", headers=auth(SUPER)).json()
    assert data["currency"] == "ils" and data["paid_total"] == 10000
    assert 4900 <= data["suggested_amount"] <= 5000  # about half of a 30 day period is left


def test_cancel_and_refund_cancels_first_then_refunds(client, fake_db, polar_refund):
    _polar_row(fake_db)
    r = client.post(
        "/api/superadmin/restaurants/alpha/subscription/cancel-and-refund", json={"amount": 4000}, headers=auth(SUPER)
    )
    assert r.status_code == 200, r.text
    writes = [(q.method, q.url.path) for q in SEEN if q.method != "GET"]
    assert writes == [("PATCH", "/v1/subscriptions/sub-1"), ("POST", "/v1/refunds/")]
    refund = json.loads([q for q in SEEN if q.url.path == "/v1/refunds/"][0].content)
    assert refund["order_id"] == "ord-1" and refund["amount"] == 4000


def test_refund_on_an_already_cancelled_subscription_skips_the_cancel(client, fake_db, polar_refund):
    _polar_row(fake_db)
    polar_refund["sub_extra"] = {"status": "canceled", "ended_at": "2026-12-20T10:00:00Z"}
    r = client.post(
        "/api/superadmin/restaurants/alpha/subscription/cancel-and-refund", json={"amount": 4000}, headers=auth(SUPER)
    )
    assert r.status_code == 200, r.text
    assert [(q.method, q.url.path) for q in SEEN if q.method != "GET"] == [("POST", "/v1/refunds/")]


def test_refund_more_than_refundable_is_rejected_before_anything_happens(client, fake_db, polar_refund):
    _polar_row(fake_db)
    r = client.post(
        "/api/superadmin/restaurants/alpha/subscription/cancel-and-refund", json={"amount": 10001}, headers=auth(SUPER)
    )
    assert r.status_code == 422
    assert [q for q in SEEN if q.method != "GET"] == []


def test_failed_refund_still_reports_the_cancellation(client, fake_db, polar_refund):
    _polar_row(fake_db)
    polar_refund["refund_status"] = 500
    r = client.post(
        "/api/superadmin/restaurants/alpha/subscription/cancel-and-refund", json={"amount": 1000}, headers=auth(SUPER)
    )
    assert r.status_code == 502 and "was cancelled" in r.json()["detail"]


def test_cancel_and_refund_needs_a_polar_subscription(client, fake_db, polar_refund):
    r = client.post(
        "/api/superadmin/restaurants/alpha/subscription/cancel-and-refund", json={"amount": 1000}, headers=auth(SUPER)
    )
    assert r.status_code == 409


def test_cancel_and_refund_is_superadmin_only(client, fake_db, polar_refund):
    _polar_row(fake_db)
    r = client.post(
        "/api/superadmin/restaurants/alpha/subscription/cancel-and-refund", json={"amount": 1000}, headers=auth(OWNER_A)
    )
    assert r.status_code == 403
