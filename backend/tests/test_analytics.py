"""Scan-quality numbers and server-side product events."""

from __future__ import annotations

from typing import Any

import pytest

from api import edit_events
from api.routes import onboarding as ob
from core.scan_quality import edit_counts, scan_summary
from services import analytics
from tests.conftest import OWNER_A, STRANGER, auth
from tests.test_onboarding import _draft, _parse_and_wait, _scanned, _upload, stubs  # noqa: F401


def _menu(*dishes: tuple[str, float]) -> dict[str, Any]:
    return {"categories": [{"name": "Mains", "items": [{"name": n, "base_price": p} for n, p in dishes]}]}


def test_edit_counts() -> None:
    scanned = _menu(("Schnitzel", 55), ("Humus plate", 30), ("Cola", 10))
    final = _menu(("Schnitzel", 58), ("Hummus plate", 30), ("Lemonade", 14), ("Water", 8))
    assert edit_counts(scanned, final) == {
        "scanned": 3, "published": 4, "added": 2, "removed": 1,
        "renamed": 1, "repriced": 1, "redescribed": 0,
    }
    assert edit_counts(scanned, scanned)["repriced"] == 0


def test_same_name_twice_pairs_by_price() -> None:
    menu = _menu(("Coffee", 10), ("Coffee", 14))
    assert edit_counts(menu, _menu(("Coffee", 14), ("Coffee", 10)))["repriced"] == 0


def test_scan_summary_counts_flags() -> None:
    menu = {**_menu(("A", 1)), "failed_pages": [2]}
    menu["categories"][0]["items"][0]["flags"] = ["price_unclear"]
    assert scan_summary(menu, 12.34) == {
        "seconds": 12.3, "failed_pages": 1, "unclear_pages": 0,
        "dishes": 1, "sized": 0, "flagged": 1, "flags": {"price_unclear": 1},
    }


@pytest.fixture
def events(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str, dict[str, Any]]]:
    sent: list[tuple[str, str, dict[str, Any]]] = []
    monkeypatch.setattr(analytics, "capture", lambda user, event, props=None: sent.append((user, event, props or {})))
    return sent


def test_scan_is_kept_and_edits_are_reported_at_publish(client, fake_db, events) -> None:
    draft_id = _draft(client).json()["id"]
    _upload(client, draft_id)
    assert _parse_and_wait(client, draft_id)["status"] == "parsed"
    edited = _scanned()
    edited["categories"][0]["items"][0]["base_price"] = 60
    r = client.patch(f"/api/onboarding/drafts/{draft_id}", json={"parsed_menu": edited}, headers=auth(STRANGER))
    assert r.status_code == 200, r.text
    assert "scan_original" not in r.json()
    r = client.post(f"/api/onboarding/drafts/{draft_id}/publish", headers=auth(STRANGER))
    assert r.status_code == 200, r.text

    (row,) = [d for d in fake_db.tables["onboarding_drafts"] if d["id"] == draft_id]
    assert row["scan_original"]["categories"][0]["items"][0]["base_price"] == 55
    assert row["scan_metrics"]["edits"]["repriced"] == 1
    names = [event for _, event, _ in events]
    assert names == ["signup_completed", "scan_started", "scan_succeeded", "restaurant_published"]
    assert events[-1][2]["dishes_repriced"] == 1


def test_publish_works_before_the_migration_ran(client, monkeypatch, events) -> None:
    async def missing_column(*_args: Any) -> None:
        raise RuntimeError("column scan_original does not exist")

    original = ob.OnboardingStore.update_draft

    async def update(self: Any, draft_id: str, fields: dict[str, Any]) -> None:
        if "scan_original" in fields:
            await missing_column()
        await original(self, draft_id, fields)

    monkeypatch.setattr(ob.OnboardingStore, "update_draft", update)
    draft_id = _draft(client).json()["id"]
    _upload(client, draft_id)
    assert _parse_and_wait(client, draft_id)["status"] == "parsed"
    r = client.post(f"/api/onboarding/drafts/{draft_id}/publish", headers=auth(STRANGER))
    assert r.status_code == 200, r.text


def test_capture_is_off_without_a_key() -> None:
    assert not analytics.enabled()
    analytics.capture("user", "anything")


def test_edit_counts_sees_a_changed_size_price() -> None:
    def menu(large: int) -> dict:
        sizes = [{"name": "S", "price": 10}, {"name": "L", "price": large}]
        return {"categories": [{"items": [{"name": "Coffee", "base_price": 10, "sizes": sizes}]}]}

    assert edit_counts(menu(14), menu(16))["repriced"] == 1
    assert edit_counts(menu(14), menu(14))["repriced"] == 0


def test_signup_is_reported_once_with_its_campaign(client, events) -> None:
    utm = {"utm_source": "ig", "email": "not@kept.example"}
    assert _draft(client, utm=utm).status_code == 201
    assert _draft(client, slug="second-cafe", utm=utm).status_code == 201
    assert events == [(STRANGER, "signup_completed", {"utm_source": "ig", "$set_once": {"utm_source": "ig"}})]


def test_plan_limit_refusals_are_reported(client, monkeypatch, events) -> None:
    async def full(*_args: Any) -> tuple[int, int]:
        return 2, 2

    monkeypatch.setattr(ob.OnboardingStore, "owned_restaurant_count", full)
    r = _draft(client)
    assert r.json()["detail"]["reason"] == "restaurant_limit"
    assert events == [(STRANGER, "limit_hit", {"limit": "restaurant_limit"})]


def test_menu_edits_are_reported_once_per_kind(client, events) -> None:
    edit_events._reported.clear()
    url = "/api/owner/alpha/categories"
    assert client.post(url, json={"name": "Starters", "locale": "he"}, headers=auth(OWNER_A)).status_code < 300
    assert client.post(url, json={"name": "Mains", "locale": "he"}, headers=auth(OWNER_A)).status_code < 300
    assert client.post(url, json={"name": "Nope", "locale": "he"}, headers=auth(STRANGER)).status_code == 403
    assert client.get("/api/owner/ping", headers=auth(OWNER_A)).status_code == 200
    assert events == [(events[0][0], "menu_edited", {"kind": "category", "has_image": False})]


def test_edit_kind_comes_from_the_path() -> None:
    assert edit_events._kind("/api/owner/items/categories/1/items/reorder") == "item"
    assert edit_events._kind("/api/owner/alpha/items/1/modifier-groups/2") == "modifier"
    assert edit_events._kind("/api/owner/alpha/upload-image") is None
