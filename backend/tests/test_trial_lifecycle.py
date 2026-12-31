"""Trial-end lifecycle: notice ladder, grace read-only, offline, scheduler endpoint."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from db.stores.lifecycle import LifecycleStore
from services.trial_lifecycle import decide, run_lifecycle
from tests.conftest import OWNER_A, auth

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)


def _sub(end: datetime, status: str = "trialing", notice: str | None = None) -> dict[str, Any]:
    return {"status": status, "current_period_end": end.isoformat(), "lifecycle_notice": notice}


@pytest.mark.parametrize(
    ("end", "status", "notice", "expected"),
    [
        (NOW + timedelta(days=20), "trialing", None, None),
        (NOW + timedelta(days=6), "trialing", None, "d23"),
        (NOW + timedelta(days=6), "trialing", "d23", None),
        (NOW + timedelta(days=1), "trialing", "d23", "d28"),
        (NOW + timedelta(days=1), "trialing", None, "d28"),  # missed day: skip straight to the latest
        (NOW - timedelta(hours=1), "trialing", "d28", "ended"),
        (NOW - timedelta(days=3), "grace", "ended", None),
        (NOW - timedelta(days=8), "grace", "ended", "offline"),
        (NOW - timedelta(days=9), "grace", "offline", None),
        (NOW - timedelta(days=50), "expired", "offline", None),
        (NOW - timedelta(days=91), "expired", "offline", "purge_warn"),
        (NOW - timedelta(days=91), "expired", "purge_warn", None),
        (NOW - timedelta(days=98), "expired", "purge_warn", "purge"),
        (NOW - timedelta(days=200), "expired", None, None),  # expired by an admin, not by this job
    ],
)
def test_decide(end, status, notice, expected) -> None:
    assert decide(_sub(end, status, notice), NOW) == expected


def _add_trial(fake_db, slug: str, end: datetime, status="trialing", notice=None) -> str:
    rid = next(r["id"] for r in fake_db.tables["restaurants"] if r["slug"] == slug)
    fake_db.tables["subscriptions"] = [s for s in fake_db.tables.get("subscriptions", []) if s["restaurant_id"] != rid]
    fake_db.add("subscriptions", id=f"sub-{rid}", restaurant_id=rid, plan_tier="free", status=status,
                current_period_end=end.isoformat(), lifecycle_notice=notice)
    return rid


def test_run_moves_through_the_steps_once(fake_db, monkeypatch) -> None:
    rid = _add_trial(fake_db, "alpha", NOW - timedelta(hours=1))
    sent: list[tuple[list[str], str]] = []

    async def send(to, mail):
        sent.append((to, mail.subject))

    async def emails(self, restaurant_id):
        return ["owner@x.com"]

    monkeypatch.setattr(LifecycleStore, "owner_emails", emails)
    store = LifecycleStore(fake_db)
    assert asyncio.run(run_lifecycle(store, send, NOW))["ended"] == 1
    sub = next(s for s in fake_db.tables["subscriptions"] if s["restaurant_id"] == rid)
    assert sub["status"] == "grace" and sub["lifecycle_notice"] == "ended"
    assert len(sent) == 1 and sent[0][0] == ["owner@x.com"]

    assert asyncio.run(run_lifecycle(store, send, NOW))["ended"] == 0  # idempotent
    assert len(sent) == 1

    later = NOW + timedelta(days=8)
    assert asyncio.run(run_lifecycle(store, send, later))["offline"] == 1
    assert next(r for r in fake_db.tables["restaurants"] if r["id"] == rid)["is_active"] is False
    assert next(s for s in fake_db.tables["subscriptions"] if s["restaurant_id"] == rid)["status"] == "expired"


def test_email_failure_keeps_state_and_does_not_raise(fake_db, monkeypatch) -> None:
    rid = _add_trial(fake_db, "alpha", NOW - timedelta(hours=1))

    async def boom(to, mail):
        raise RuntimeError("resend down")

    async def emails(self, restaurant_id):
        return ["owner@x.com"]

    monkeypatch.setattr(LifecycleStore, "owner_emails", emails)
    counts = asyncio.run(run_lifecycle(LifecycleStore(fake_db), boom, NOW))
    assert counts["errors"] == 1
    assert next(s for s in fake_db.tables["subscriptions"] if s["restaurant_id"] == rid)["status"] == "grace"


def test_grace_makes_the_owner_admin_read_only(client, fake_db) -> None:
    _add_trial(fake_db, "alpha", NOW, status="grace")
    r = client.patch("/api/owner/alpha/categories/x", json={}, headers=auth(OWNER_A))
    assert r.status_code == 403 and r.json()["detail"]["reason"] == "read_only_grace"
    assert client.get("/api/owner/alpha/menu", headers=auth(OWNER_A)).status_code != 403


def test_cron_endpoint_needs_the_secret(client, monkeypatch) -> None:
    from core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "lifecycle_enabled", True)
    monkeypatch.setattr(settings, "cron_secret", "")
    assert client.post("/api/internal/lifecycle/run").status_code == 404
    monkeypatch.setattr(settings, "cron_secret", "s3cret")
    assert client.post("/api/internal/lifecycle/run").status_code == 403
    assert client.post("/api/internal/lifecycle/run", headers={"X-Cron-Secret": "wrong"}).status_code == 403
    r = client.post("/api/internal/lifecycle/run", headers={"X-Cron-Secret": "s3cret"})
    assert r.status_code == 200 and r.json()["errors"] == 0


def test_paying_restaurants_are_never_touched(client, fake_db, monkeypatch) -> None:
    async def emails(self, restaurant_id):
        return ["owner@x.com"]

    sent: list[str] = []

    async def send(to, mail):
        sent.append(mail.subject)

    monkeypatch.setattr(LifecycleStore, "owner_emails", emails)
    past = NOW - timedelta(days=40)
    rid_a = _add_trial(fake_db, "alpha", past)  # paid plan, stale "trialing" status
    next(s for s in fake_db.tables["subscriptions"] if s["restaurant_id"] == rid_a)["plan_tier"] = "pro"
    rid_b = _add_trial(fake_db, "bravo", past, status="active")  # free tier but marked active by an admin
    counts = asyncio.run(run_lifecycle(LifecycleStore(fake_db), send, NOW))
    assert sum(v for k, v in counts.items() if k != "errors") == 0 and not sent
    for rid in (rid_a, rid_b):
        assert next(r for r in fake_db.tables["restaurants"] if r["id"] == rid).get("is_active", True) is not False

    # upgraded during the grace week (tier changed, status left as "grace"): admin is writable again
    sub = next(s for s in fake_db.tables["subscriptions"] if s["restaurant_id"] == rid_a)
    sub["status"] = "grace"
    r = client.patch("/api/owner/alpha/categories/x", json={}, headers=auth(OWNER_A))
    assert r.status_code != 403


def test_lifecycle_email_uses_owner_profile_locale(fake_db, monkeypatch) -> None:
    _add_trial(fake_db, "alpha", NOW - timedelta(hours=1))
    sent: list[str] = []

    async def send(to, mail):
        sent.append(mail.subject)

    async def emails(self, restaurant_id):
        return ["owner@x.com"]

    async def locale(self, restaurant_id):
        return "en"

    monkeypatch.setattr(LifecycleStore, "owner_emails", emails)
    monkeypatch.setattr(LifecycleStore, "owner_locale", locale)
    asyncio.run(run_lifecycle(LifecycleStore(fake_db), send, NOW))
    assert sent and "trial has ended" in sent[0]


def test_purge_is_dormant_unless_enabled_and_deletes_after_retention(fake_db, monkeypatch) -> None:
    rid = _add_trial(fake_db, "alpha", NOW - timedelta(days=98), status="expired", notice="purge_warn")
    sent: list[str] = []

    async def send(to, mail):
        sent.append(mail.subject)

    async def emails(self, restaurant_id):
        return ["owner@x.com"]

    monkeypatch.setattr(LifecycleStore, "owner_emails", emails)
    store = LifecycleStore(fake_db)
    assert asyncio.run(run_lifecycle(store, send, NOW))["purge"] == 0  # flag off: nothing happens
    assert any(r["id"] == rid for r in fake_db.tables["restaurants"])
    assert asyncio.run(run_lifecycle(store, send, NOW, purge_enabled=True))["purge"] == 1
    assert not any(r["id"] == rid for r in fake_db.tables["restaurants"])


def test_lifecycle_endpoint_is_dormant_by_default(client, monkeypatch) -> None:
    from core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "cron_secret", "s3cret")
    monkeypatch.setattr(settings, "lifecycle_enabled", False)
    assert client.post("/api/internal/lifecycle/run", headers={"X-Cron-Secret": "s3cret"}).status_code == 404


def test_compose_points_payable_steps_at_the_billing_page():
    from services.trial_lifecycle import compose

    for step in ("d23", "d28", "ended"):
        mail = compose(step, "Rosa", "en", "https://tafrito.com", "hi@tafrito.com", "rosa")
        assert "https://tafrito.com/restaurants/rosa/admin/billing" in mail.html
        assert "mailto:hi@tafrito.com" not in mail.html  # only the footer contact button
    offline = compose("offline", "Rosa", "en", "https://tafrito.com", "hi@tafrito.com", "rosa")
    assert "mailto:hi@tafrito.com" in offline.html
