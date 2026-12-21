"""Owner billing endpoints: plan summary, Polar checkout, customer portal."""

from __future__ import annotations

import json

import httpx
import pytest

from api.routes import owner_billing
from core.config import get_settings
from services.polar_client import PolarClient
from tests.conftest import OWNER_A, OWNER_B, STRANGER, auth

PRODUCTS = json.dumps({"pro": {"month": "prod-pro-m", "year": "prod-pro-y"}, "starter": {"month": "prod-st-m"}})
SEEN: list[httpx.Request] = []


def _handler(request: httpx.Request) -> httpx.Response:
    SEEN.append(request)
    if request.url.path == "/v1/checkouts/":
        return httpx.Response(201, json={"url": "https://sandbox.polar.sh/checkout/abc"})
    if request.url.path == "/v1/customer-sessions/":
        return httpx.Response(201, json={"customer_portal_url": "https://sandbox.polar.sh/portal/xyz"})
    return httpx.Response(404)


@pytest.fixture
def polar(monkeypatch):
    SEEN.clear()
    s = get_settings()
    monkeypatch.setattr(s, "polar_access_token", "tok", raising=False)
    monkeypatch.setattr(s, "polar_server", "sandbox", raising=False)
    monkeypatch.setattr(s, "polar_product_ids", PRODUCTS, raising=False)
    monkeypatch.setattr(s, "polar_redirect_app_url", "https://app.example", raising=False)
    monkeypatch.setattr(
        owner_billing, "PolarClient", lambda settings: PolarClient(settings, transport=httpx.MockTransport(_handler))
    )


def _checkout(client, who=OWNER_A, plan="pro", interval="month", slug="alpha"):
    return client.post(
        f"/api/owner/{slug}/billing/checkout", json={"plan": plan, "interval": interval}, headers=auth(who)
    )


def test_checkout_returns_polar_url_and_sends_restaurant_metadata(client, fake_db, polar):
    r = _checkout(client)
    assert r.status_code == 200, r.text
    assert r.json() == {"url": "https://sandbox.polar.sh/checkout/abc"}
    req = SEEN[0]
    assert str(req.url).startswith("https://sandbox-api.polar.sh/")
    assert req.headers["authorization"] == "Bearer tok"
    body = json.loads(req.content)
    assert body["products"] == ["prod-pro-m"]
    assert body["external_customer_id"] == OWNER_A
    assert body["metadata"] == {"restaurant_id": "rest-A"}
    assert body["success_url"] == "https://app.example/alpha/admin?billing=success"


def test_checkout_picks_yearly_product(client, fake_db, polar):
    _checkout(client, interval="year")
    assert json.loads(SEEN[0].content)["products"] == ["prod-pro-y"]


def test_unconfigured_plan_is_503(client, fake_db, polar):
    assert _checkout(client, plan="enterprise").status_code == 503


def test_billing_not_configured_is_503(client, fake_db):
    assert _checkout(client).status_code == 503


def test_other_restaurant_and_strangers_are_refused(client, fake_db, polar):
    assert _checkout(client, who=OWNER_B).status_code == 403
    assert _checkout(client, who=STRANGER).status_code == 403
    assert SEEN == []


def test_checkout_still_allowed_after_trial_ended(client, fake_db, polar):
    fake_db.add("subscriptions", id="s1", restaurant_id="rest-A", plan_tier="free", status="grace")
    assert _checkout(client).status_code == 200


def test_already_paid_on_polar_must_use_portal(client, fake_db, polar):
    fake_db.add(
        "subscriptions", id="s1", restaurant_id="rest-A", plan_tier="pro", status="active",
        payment_provider="polar", external_subscription_id="sub-1", external_customer_id="cus-1",
    )
    assert _checkout(client).status_code == 409


def test_manually_granted_plan_can_still_checkout(client, fake_db, polar):
    fake_db.add("subscriptions", id="s1", restaurant_id="rest-A", plan_tier="pro", status="active")
    assert _checkout(client).status_code == 200


def test_portal_requires_polar_subscription(client, fake_db, polar):
    r = client.post("/api/owner/alpha/billing/portal", headers=auth(OWNER_A))
    assert r.status_code == 404


def test_portal_returns_link_for_polar_customer(client, fake_db, polar):
    fake_db.add(
        "subscriptions", id="s1", restaurant_id="rest-A", plan_tier="pro", status="active",
        payment_provider="polar", external_subscription_id="sub-1", external_customer_id="cus-1",
    )
    r = client.post("/api/owner/alpha/billing/portal", headers=auth(OWNER_A))
    assert r.json() == {"url": "https://sandbox.polar.sh/portal/xyz"}
    assert json.loads(SEEN[0].content)["customer_id"] == "cus-1"


def test_polar_failure_is_502(client, fake_db, monkeypatch, polar):
    monkeypatch.setattr(
        owner_billing,
        "PolarClient",
        lambda s: PolarClient(s, transport=httpx.MockTransport(lambda r: httpx.Response(500))),
    )
    assert _checkout(client).status_code == 502


def test_billing_summary(client, fake_db, polar):
    fake_db.add(
        "subscriptions", id="s1", restaurant_id="rest-A", plan_tier="pro", status="active",
        payment_provider="polar", billing_interval="year", cancel_at_period_end=True,
    )
    data = client.get("/api/owner/alpha/billing", headers=auth(OWNER_A)).json()
    assert data["plan_tier"] == "pro"
    assert data["billing_interval"] == "year"
    assert data["cancel_at_period_end"] is True
    assert data["managed_by_provider"] is True
    assert data["billing_enabled"] is True


# --- prices from Polar ----------------------------------------------------------------------

def _price_handler(request: httpx.Request) -> httpx.Response:
    SEEN.append(request)
    if request.url.path.startswith("/v1/products/"):
        pid = request.url.path.rsplit("/", 1)[1]
        base = 100 if pid.endswith("-m") else 1000
        return httpx.Response(
            200,
            json={"prices": [
                {"amount_type": "fixed", "price_amount": base * 3, "price_currency": "ils"},
                {"amount_type": "fixed", "price_amount": base, "price_currency": "usd"},
                {"amount_type": "free"},
            ]},
        )
    return httpx.Response(404)


@pytest.fixture
def priced(monkeypatch, polar):
    from api.routes import owner_billing as ob

    ob._price_cache.update(at=0.0, key="", data=None)
    monkeypatch.setattr(
        owner_billing, "PolarClient", lambda settings: PolarClient(settings, transport=httpx.MockTransport(_price_handler))
    )


def test_prices_come_from_polar_per_plan_and_interval(client, fake_db, priced):
    data = client.get("/api/owner/alpha/billing/prices", headers=auth(OWNER_A)).json()["plans"]
    assert data["pro"]["month"] == {"ils": 300, "usd": 100}
    assert data["pro"]["year"] == {"ils": 3000, "usd": 1000}
    assert data["starter"]["month"]["usd"] == 100


def test_prices_are_cached(client, fake_db, priced):
    client.get("/api/owner/alpha/billing/prices", headers=auth(OWNER_A))
    n = len(SEEN)
    client.get("/api/owner/alpha/billing/prices", headers=auth(OWNER_A))
    assert len(SEEN) == n


def test_prices_owner_only(client, fake_db, priced):
    assert client.get("/api/owner/alpha/billing/prices", headers=auth(OWNER_B)).status_code == 403


def test_prices_unavailable_without_billing(client, fake_db):
    assert client.get("/api/owner/alpha/billing/prices", headers=auth(OWNER_A)).status_code == 503
