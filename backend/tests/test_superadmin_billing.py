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
