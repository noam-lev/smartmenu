"""Polar webhook: signature check, product mapping, idempotency, lifecycle of a paid subscription."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from datetime import UTC, datetime

import pytest

from core.config import get_settings
from services import billing

SECRET = "whsec_" + base64.b64encode(b"super-secret-key").decode()
PRODUCTS = {"prod-pro-m": ("pro", "month"), "prod-ent-y": ("enterprise", "year")}
PRODUCT_ENV = json.dumps({"pro": {"month": "prod-pro-m"}, "enterprise": {"year": "prod-ent-y"}})


def _sign(msg_id: str, body: bytes, ts: int | None = None, key: bytes = b"super-secret-key") -> dict[str, str]:
    ts = ts or int(time.time())
    sig = base64.b64encode(hmac.new(key, f"{msg_id}.{ts}.".encode() + body, hashlib.sha256).digest()).decode()
    return {"webhook-id": msg_id, "webhook-timestamp": str(ts), "webhook-signature": f"v1,{sig}"}


def _sub(status="active", product="prod-pro-m", ext="sub-1", rid="rest-A", **extra):
    return {
        "id": ext,
        "status": status,
        "product_id": product,
        "modified_at": "2026-12-20T10:00:00Z",
        "current_period_end": "2027-01-20T10:00:00Z",
        "cancel_at_period_end": False,
        "customer": {"id": "cus-1"},
        "metadata": {"restaurant_id": rid} if rid else {},
        **extra,
    }


@pytest.fixture
def polar(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "polar_webhook_secret", SECRET, raising=False)
    monkeypatch.setattr(s, "polar_product_ids", PRODUCT_ENV, raising=False)


def _post(client, event_type, data, msg_id="evt-1"):
    body = json.dumps({"type": event_type, "data": data}).encode()
    return client.post("/api/webhooks/polar", content=body, headers=_sign(msg_id, body))


def _row(fake_db, rid="rest-A"):
    rows = [r for r in fake_db.tables["subscriptions"] if r["restaurant_id"] == rid]
    return rows[-1]


def test_disabled_without_secret(client):
    assert client.post("/api/webhooks/polar", content=b"{}").status_code == 404


def test_bad_signature_rejected(client, polar):
    body = b'{"type":"subscription.active","data":{}}'
    headers = _sign("e", body, key=b"wrong")
    assert client.post("/api/webhooks/polar", content=body, headers=headers).status_code == 403


def test_old_timestamp_rejected(client, polar):
    body = b"{}"
    headers = _sign("e", body, ts=int(time.time()) - 3600)
    assert client.post("/api/webhooks/polar", content=body, headers=headers).status_code == 403


def test_raw_secret_without_prefix_also_verifies():
    body = b"{}"
    headers = _sign("e", body, key=b"plain-secret")
    assert billing.verify_signature("plain-secret", headers, body)


def test_active_subscription_sets_paid_tier(client, fake_db, polar):
    assert _post(client, "subscription.active", _sub()).json() == {"result": "applied"}
    row = _row(fake_db)
    assert (row["plan_tier"], row["status"], row["billing_interval"]) == ("pro", "active", "month")
    assert row["payment_provider"] == "polar"
    assert row["external_subscription_id"] == "sub-1"
    assert row["past_due"] is False


def test_duplicate_delivery_is_ignored(client, fake_db, polar):
    _post(client, "subscription.active", _sub())
    assert _post(client, "subscription.active", _sub()).json() == {"result": "duplicate"}


def test_unknown_product_ignored(client, fake_db, polar):
    assert _post(client, "subscription.active", _sub(product="other")).json() == {"result": "ignored"}


def test_past_due_keeps_tier_and_flags(client, fake_db, polar):
    _post(client, "subscription.active", _sub())
    _post(client, "subscription.past_due", _sub(status="past_due", modified_at="2026-12-21T10:00:00Z"), "evt-2")
    row = _row(fake_db)
    assert (row["plan_tier"], row["status"], row["past_due"]) == ("pro", "active", True)


def test_cancel_at_period_end_keeps_tier(client, fake_db, polar):
    _post(client, "subscription.active", _sub())
    _post(client, "subscription.canceled", _sub(cancel_at_period_end=True, modified_at="2026-12-21T10:00:00Z"), "evt-2")
    row = _row(fake_db)
    assert (row["plan_tier"], row["cancel_at_period_end"]) == ("pro", True)


def test_revoked_returns_to_free_grace(client, fake_db, polar):
    _post(client, "subscription.active", _sub())
    _post(client, "subscription.revoked", _sub(status="canceled", modified_at="2026-12-22T10:00:00Z"), "evt-2")
    row = _row(fake_db)
    assert (row["plan_tier"], row["status"]) == ("free", "grace")


def test_out_of_order_older_event_ignored(client, fake_db, polar):
    _post(client, "subscription.updated", _sub(modified_at="2026-12-22T10:00:00Z"))
    r = _post(client, "subscription.updated", _sub(status="past_due", modified_at="2026-12-21T10:00:00Z"), "evt-2")
    assert r.json() == {"result": "stale"}
    assert _row(fake_db)["past_due"] is False


def test_upgrade_replaces_plan_on_existing_row(client, fake_db, polar):
    fake_db.add("subscriptions", id="s1", restaurant_id="rest-A", plan_tier="free", status="trialing")
    _post(client, "subscription.active", _sub(product="prod-ent-y"))
    rows = [r for r in fake_db.tables["subscriptions"] if r["restaurant_id"] == "rest-A"]
    assert len(rows) == 1
    assert (rows[0]["plan_tier"], rows[0]["billing_interval"]) == ("enterprise", "year")


def test_old_subscription_revocation_does_not_downgrade_new_one(client, fake_db, polar):
    _post(client, "subscription.active", _sub(ext="sub-new"))
    r = _post(client, "subscription.revoked", _sub(status="canceled", ext="sub-old"), "evt-2")
    assert r.json() == {"result": "stale"}
    assert _row(fake_db)["plan_tier"] == "pro"


def test_parse_product_ids_handles_garbage():
    assert billing.parse_product_ids("not json") == {}
    assert billing.parse_product_ids("") == {}
    assert billing.parse_product_ids(PRODUCT_ENV) == PRODUCTS


def test_canceled_period_end_is_now():
    out = billing.subscription_update(
        _sub(status="canceled"), PRODUCTS, now=datetime(2026, 12, 22, tzinfo=UTC)
    )
    assert out and out["current_period_end"].startswith("2026-12-22")


# --- edge cases: restaurants in every pre-payment state ----------------------------------

def _restaurant(fake_db, rid="rest-A"):
    return next(r for r in fake_db.tables["restaurants"] if r["id"] == rid)


def test_paying_during_trial_ends_the_trial_ladder(client, fake_db, polar):
    fake_db.add(
        "subscriptions", id="s1", restaurant_id="rest-A", plan_tier="free", status="trialing",
        lifecycle_notice="d23", current_period_end="2027-01-01T00:00:00+00:00",
    )
    _post(client, "subscription.active", _sub())
    row = _row(fake_db)
    assert (row["plan_tier"], row["status"], row["lifecycle_notice"]) == ("pro", "active", None)


def test_paying_in_grace_unlocks_the_restaurant(client, fake_db, polar):
    fake_db.add("subscriptions", id="s1", restaurant_id="rest-A", plan_tier="free", status="grace", lifecycle_notice="ended")
    _post(client, "subscription.active", _sub())
    assert (_row(fake_db)["plan_tier"], _row(fake_db)["status"]) == ("pro", "active")


def test_paying_after_menu_went_offline_brings_it_back(client, fake_db, polar):
    _restaurant(fake_db)["is_active"] = False
    fake_db.add("subscriptions", id="s1", restaurant_id="rest-A", plan_tier="free", status="expired", lifecycle_notice="offline")
    _post(client, "subscription.active", _sub())
    assert _restaurant(fake_db)["is_active"] is True


def test_admin_deactivated_restaurant_stays_off_when_it_pays(client, fake_db, polar):
    _restaurant(fake_db)["is_active"] = False
    fake_db.add("subscriptions", id="s1", restaurant_id="rest-A", plan_tier="pro", status="active")  # manual plan
    _post(client, "subscription.active", _sub())
    assert _restaurant(fake_db)["is_active"] is False


def test_manual_restaurant_is_never_touched_by_other_restaurants_events(client, fake_db, polar):
    fake_db.add("subscriptions", id="s1", restaurant_id="rest-B", plan_tier="enterprise", status="active")
    _post(client, "subscription.active", _sub(rid="rest-A"))
    b = [r for r in fake_db.tables["subscriptions"] if r["restaurant_id"] == "rest-B"][0]
    assert (b["plan_tier"], b["status"], b.get("payment_provider")) == ("enterprise", "active", None)


def test_event_without_restaurant_is_not_applied(client, fake_db, polar):
    before = len(fake_db.tables.get("subscriptions", []))
    r = _post(client, "subscription.active", _sub(rid=None))
    assert r.json() == {"result": "unknown"}
    assert len(fake_db.tables.get("subscriptions", [])) == before


def test_revoked_paid_restaurant_enters_normal_grace_ladder(client, fake_db, polar):
    _post(client, "subscription.active", _sub())
    _post(client, "subscription.revoked", _sub(status="canceled", modified_at="2026-12-22T10:00:00Z"), "evt-2")
    row = _row(fake_db)
    assert (row["plan_tier"], row["status"], row["lifecycle_notice"]) == ("free", "grace", None)
    assert row["current_period_end"]


def test_first_failed_payment_emails_owner_once(client, fake_db, polar, monkeypatch):
    sent: list[str] = []

    async def fake_notify(_client, restaurant_id, kind, _end=None):
        if kind == "payment_failed":
            sent.append(restaurant_id)

    monkeypatch.setattr("api.routes.webhooks.notify_owner", fake_notify)
    _post(client, "subscription.active", _sub())
    _post(client, "subscription.past_due", _sub(status="past_due", modified_at="2026-12-21T10:00:00Z"), "evt-2")
    _post(client, "subscription.past_due", _sub(status="past_due", modified_at="2026-12-21T11:00:00Z"), "evt-3")
    assert sent == ["rest-A"]
    # Recovering and failing again is a new failure.
    _post(client, "subscription.active", _sub(modified_at="2026-12-21T12:00:00Z"), "evt-4")
    _post(client, "subscription.past_due", _sub(status="past_due", modified_at="2026-12-21T13:00:00Z"), "evt-5")
    assert sent == ["rest-A", "rest-A"]


def test_applied_events_are_reported_under_the_owner(client, fake_db, polar, monkeypatch):
    from services import analytics

    sent = []
    monkeypatch.setattr(analytics, "enabled", lambda: True)
    monkeypatch.setattr(analytics, "capture", lambda user, event, props=None: sent.append((user, event, props)))
    owner = next(
        m["user_id"] for m in fake_db.tables["restaurant_members"]
        if m["restaurant_id"] == "rest-A" and m["role"] == "owner"
    )
    _post(client, "subscription.created", _sub(), msg_id="evt-a")
    _post(client, "subscription.active", _sub(), msg_id="evt-b")
    _post(client, "subscription.active", _sub(), msg_id="evt-b")  # duplicate delivery
    assert sent == [
        (owner, "subscription_activated", {"restaurant_id": "rest-A", "plan": "pro", "billing_interval": "month"})
    ]


# --- owner emails ------------------------------------------------------------------------


@pytest.fixture
def mails(monkeypatch):
    sent: list[str] = []

    async def fake_notify(_client, _restaurant_id, kind, _end=None):
        sent.append(kind)

    monkeypatch.setattr("api.routes.webhooks.notify_owner", fake_notify)
    return sent


def _at(hour):
    return f"2026-12-21T{hour:02d}:00:00Z"


def test_active_email_once_across_created_active_updated(client, fake_db, polar, mails):
    for i, event in enumerate(("subscription.created", "subscription.active", "subscription.updated")):
        _post(client, event, _sub(), f"evt-{i}")
    assert mails == ["subscription_active"]


def test_card_trial_sends_no_active_email(client, fake_db, polar, mails):
    _post(client, "subscription.created", _sub(status="trialing"))
    _post(client, "subscription.active", _sub(modified_at=_at(2)), "evt-2")
    assert mails == []


def test_cancel_then_end_emails(client, fake_db, polar, mails):
    _post(client, "subscription.active", _sub())
    canceled = _sub(cancel_at_period_end=True, modified_at=_at(1))
    _post(client, "subscription.canceled", canceled, "evt-2")
    _post(client, "subscription.updated", canceled, "evt-3")
    _post(client, "subscription.revoked", _sub(status="canceled", modified_at=_at(2)), "evt-4")
    _post(client, "subscription.updated", _sub(status="canceled", modified_at=_at(2)), "evt-5")
    assert mails == ["subscription_active", "subscription_canceling", "subscription_ended"]


def test_dunning_runs_out(client, fake_db, polar, mails):
    _post(client, "subscription.active", _sub())
    _post(client, "subscription.past_due", _sub(status="past_due", modified_at=_at(1)), "evt-2")
    _post(client, "subscription.revoked", _sub(status="unpaid", modified_at=_at(2)), "evt-3")
    assert mails == ["subscription_active", "payment_failed", "subscription_ended_unpaid"]
    assert (_row(fake_db)["plan_tier"], _row(fake_db)["status"]) == ("free", "grace")


def test_date_is_written_for_the_reader():
    from services.email import build_email

    end = datetime(2027, 1, 5, tzinfo=UTC)
    for locale, expected in (("en", "5 January 2027"), ("he", "05.01.2027"), ("ja", "2027年1月5日")):
        mail = build_email("subscription_canceling", locale, name="X", site="https://t.example", date=end)
        assert expected in mail.subject and "{date}" not in mail.text + mail.html
