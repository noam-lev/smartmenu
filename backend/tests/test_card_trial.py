"""Card trial: eligibility, what the webhook writes, checkout, plan change and pay-now."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from api.routes import owner_billing
from core.config import get_settings
from db.stores.billing import BillingStore
from services import billing
from services.card_trial_reminder import discounted, run_card_reminders
from services.email import build_email
from services.polar_client import PolarClient
from tests.conftest import OWNER_A, auth

PRODUCTS = json.dumps({"pro": {"month": "prod-pro-m"}, "starter": {"month": "prod-st-m"}})
NOW = datetime(2027, 1, 10, tzinfo=UTC)
SEEN: list[httpx.Request] = []
LIVE: dict = {}


def _ago(days: float) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).isoformat()


def _handler(request: httpx.Request) -> httpx.Response:
    SEEN.append(request)
    path = request.url.path
    if path == "/v1/checkouts/":
        return httpx.Response(201, json={"url": "https://sandbox.polar.sh/checkout/abc"})
    if path == "/v1/discounts/":
        return httpx.Response(200, json={"items": [{"id": "disc-1", "code": "WELCOME"}]})
    if path.startswith("/v1/products/"):
        return httpx.Response(200, json={"prices": [{"price_amount": 100, "price_currency": "usd"}]})
    if path.startswith("/v1/subscriptions/"):
        if request.method == "PATCH":
            body = json.loads(request.content)
            if body.get("trial_end") == "now":
                LIVE["status"] = "active"
        return httpx.Response(200, json=LIVE)
    return httpx.Response(404)


@pytest.fixture
def polar(monkeypatch):
    SEEN.clear()
    LIVE.clear()
    owner_billing._coupon_tries.clear()
    owner_billing._coupon_seen.clear()
    LIVE.update(status="trialing", product_id="prod-st-m", trial_end="2027-02-01T00:00:00Z", currency="usd")
    s = get_settings()
    monkeypatch.setattr(s, "polar_access_token", "tok", raising=False)
    monkeypatch.setattr(s, "polar_server", "sandbox", raising=False)
    monkeypatch.setattr(s, "polar_product_ids", PRODUCTS, raising=False)
    monkeypatch.setattr(
        owner_billing, "PolarClient", lambda settings: PolarClient(settings, transport=httpx.MockTransport(_handler))
    )


def _free_trial(fake_db, created_days_ago: float = 10):
    for row in fake_db.tables["restaurants"]:
        row["created_at"] = _ago(created_days_ago)
    fake_db.tables["subscriptions"] = []
    fake_db.add(
        "subscriptions", id="sub-row", restaurant_id="rest-A", plan_tier="free", status="trialing",
        current_period_end=_ago(-(30 - created_days_ago)), created_at=_ago(created_days_ago),
    )


def _card_trial(fake_db):
    _free_trial(fake_db)
    for row in fake_db.tables["subscriptions"]:
        row.update(
            plan_tier="pro", billed_tier="starter", status="active", billing_interval="month",
            payment_provider="polar", external_subscription_id="sub-1",
            card_trial_end=_ago(-40), current_period_end=_ago(-40),
        )


def _post(client, path, body):
    return client.post(f"/api/owner/alpha/billing/{path}", json=body, headers=auth(OWNER_A))


def test_offer_counts_from_restaurant_creation_and_only_during_the_free_trial():
    row = {"status": "trialing", "plan_tier": "free", "current_period_end": "2027-01-20T00:00:00Z"}
    created = "2026-12-21T12:00:00Z"
    assert billing.card_trial_offer_days(row, created, NOW) == 40  # rounded down
    assert billing.card_trial_offer_days({**row, "status": "grace"}, created, NOW) == 0
    assert billing.card_trial_offer_days({**row, "current_period_end": "2027-01-09T00:00:00Z"}, created, NOW) == 0
    assert billing.card_trial_offer_days({**row, "external_subscription_id": "s"}, created, NOW) == 0


def test_trialing_webhook_unlocks_pro_and_remembers_the_billed_plan():
    products = billing.parse_product_ids(PRODUCTS)
    sub = {"id": "s", "product_id": "prod-st-m", "status": "trialing", "trial_end": "2027-02-01T00:00:00Z"}
    fields = billing.subscription_update(sub, products)
    assert (fields["plan_tier"], fields["billed_tier"], fields["status"]) == ("pro", "starter", "active")
    assert fields["card_trial_end"].startswith("2027-02-01")
    paid = billing.subscription_update({**sub, "status": "active"}, products)
    assert (paid["plan_tier"], paid["card_trial_end"]) == ("starter", None)


def test_trial_checkout_sends_the_remaining_days_and_coupon(client, fake_db, polar):
    _free_trial(fake_db)
    r = _post(client, "checkout", {"plan": "starter", "trial": True, "code": "welcome"})
    assert r.status_code == 200, r.text
    body = json.loads(SEEN[-1].content)
    assert (body["trial_interval"], body["trial_interval_count"], body["discount_id"]) == ("day", 49, "disc-1")


def test_pay_now_checkout_never_gets_a_trial(client, fake_db, polar):
    _free_trial(fake_db)
    assert _post(client, "checkout", {"plan": "starter"}).status_code == 200
    body = json.loads(SEEN[-1].content)
    assert body["allow_trial"] is False and "trial_interval" not in body


def test_trial_checkout_refused_after_the_free_trial(client, fake_db, polar):
    _free_trial(fake_db, created_days_ago=31)
    assert _post(client, "checkout", {"plan": "starter", "trial": True}).status_code == 409


def test_billing_summary_shows_offer_then_billed_plan(client, fake_db, polar):
    _free_trial(fake_db)
    data = client.get("/api/owner/alpha/billing", headers=auth(OWNER_A)).json()
    assert data["card_trial_offer"]["days"] == 49 and data["card_trial_end"] is None
    _card_trial(fake_db)
    data = client.get("/api/owner/alpha/billing", headers=auth(OWNER_A)).json()
    assert data["plan_tier"] == "starter" and data["card_trial_end"] and data["card_trial_offer"] is None


def test_changing_plan_in_a_trial_charges_nothing(client, fake_db, polar):
    _card_trial(fake_db)
    r = _post(client, "change-plan", {"plan": "pro"})
    assert r.json() == {"result": "scheduled", "applies_at": "2027-02-01T00:00:00Z"}
    patches = [json.loads(q.content) for q in SEEN if q.method == "PATCH"]
    assert patches == [{"product_id": "prod-pro-m", "proration_behavior": "next_period"}]


def test_pay_now_ends_the_trial(client, fake_db, polar):
    _card_trial(fake_db)
    r = _post(client, "pay-now", {"plan": "starter"})
    assert r.json() == {"result": "charged"}, r.text
    assert json.loads(SEEN[-1].content) == {"trial_end": "now"}


def test_pay_now_needs_a_trial(client, fake_db, polar):
    _free_trial(fake_db)
    assert _post(client, "pay-now", {"plan": "starter"}).status_code == 409


def test_welcome_is_due_for_a_card_trial_and_names_the_billed_plan():
    fields = billing.subscription_update(
        {"id": "s", "product_id": "prod-st-m", "status": "trialing", "trial_end": "2027-02-01T00:00:00Z"},
        billing.parse_product_ids(PRODUCTS),
    )
    assert billing.owner_notice(None, fields, "trialing") == "card_welcome"
    for locale in ("en", "he", "ja"):
        for kind in ("card_welcome", "card_reminder"):
            mail = build_email(
                kind, locale, name="Alpha", site="https://x", cta_url="https://x/b",
                date=datetime(2027, 2, 1, tzinfo=UTC), plan="starter", amount="$29",
            )
            assert "{" not in mail.subject + mail.text
    assert "60" in build_email("trial_d23", "en", name="Alpha", site="https://x").text


def test_reminder_goes_once_a_week_before_with_the_pending_plan_price(client, fake_db, polar, monkeypatch):
    _card_trial(fake_db)
    for row in fake_db.tables["subscriptions"]:
        row.update(card_trial_end=_ago(-5), card_reminder_sent_at=None, cancel_at_period_end=False)
    LIVE.update(amount=2900, pending_update={"product_id": "prod-pro-m"})
    sent: list = []

    async def notify(*args):
        sent.append(args)

    async def run():
        store = BillingStore(fake_db)
        polar_client = PolarClient(get_settings(), transport=httpx.MockTransport(_handler))
        return await run_card_reminders(store, polar_client, get_settings(), notify, datetime.now(UTC))

    assert asyncio.run(run())["card_reminders"] == 1
    assert sent[0][2:] == ("pro", "$1")  # the mocked price of the pending plan
    assert asyncio.run(run())["card_reminders"] == 0


def test_pay_now_with_another_plan_schedules_it_before_ending_the_trial(client, fake_db, polar):
    _card_trial(fake_db)
    assert _post(client, "pay-now", {"plan": "pro"}).json() == {"result": "charged"}
    patches = [json.loads(q.content) for q in SEEN if q.method == "PATCH"]
    assert patches == [{"product_id": "prod-pro-m", "proration_behavior": "next_period"}, {"trial_end": "now"}]


def test_reminder_price_keeps_the_coupon():
    assert discounted(5900, {"basis_points": 5000}, "usd") == 2950
    assert discounted(5900, {"amounts": {"usd": 1000}}, "usd") == 4900
    assert discounted(5900, None, "usd") == 5900


def test_coupon_check_tells_what_the_code_gives(client, fake_db, polar):
    _free_trial(fake_db)
    assert _post(client, "coupon", {"code": "nope"}).json() == {"valid": False}
    data = _post(client, "coupon", {"code": "welcome"}).json()
    assert data["valid"] and "starter:month" in data["offers"]
    assert not billing.usable_discount({"ends_at": "2027-01-01T00:00:00Z"}, NOW)
    assert not billing.usable_discount({"max_redemptions": 1, "redemptions_count": 1}, NOW)


def test_coupon_guessing_stops_looking_codes_up(client, fake_db, polar):
    _free_trial(fake_db)
    for n in range(8):
        assert _post(client, "checkout", {"plan": "starter", "code": f"GUESS{n}"}).status_code == 200
    assert sum(q.url.path == "/v1/discounts/" for q in SEEN) == 5
    assert _post(client, "coupon", {"code": "ANOTHER"}).status_code == 429
