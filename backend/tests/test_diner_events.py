import uuid
from typing import Any

import pytest

from api.routes import diner_events

AGENT = {"user-agent": "Mozilla/5.0 (iPhone) Safari"}


@pytest.fixture(autouse=True)
def _reset_limit() -> None:
    diner_events._recent.clear()


def _batch(*events: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"menu_id": str(uuid.uuid4()), "events": list(events) or [{"type": "menu_viewed"}], **extra}


def _send(client, body: dict[str, Any], headers: dict[str, str] = AGENT, slug: str = "alpha"):
    return client.post(f"/api/diner/events/{slug}", json=body, headers=headers)


def test_views_are_saved_without_the_address(client, fake_db) -> None:
    foreign = str(uuid.uuid4())
    body = _batch({"type": "menu_viewed", "locale": "he"}, {"type": "item_opened", "item_id": foreign},
                  source="qr", lcp_ms=900)
    assert _send(client, body).status_code == 204
    viewed, opened = fake_db.tables["events"]
    assert (viewed["source"], viewed["lcp_ms"], viewed["locale"]) == ("qr", 900, "he")
    assert opened["item_id"] is None and opened["lcp_ms"] is None  # not this restaurant's dish
    assert viewed["visitor"] == opened["visitor"] and len(viewed["visitor"]) == 16
    assert not any("testclient" in str(value) for value in viewed.values())


def test_bots_and_unknown_restaurants_are_not_counted(client, fake_db) -> None:
    assert _send(client, _batch(), headers={"user-agent": "Googlebot/2.1"}).status_code == 204
    assert _send(client, _batch(), slug="no-such-place").status_code == 204
    assert not fake_db.tables.get("events")


def test_rate_limit_drops_quietly(client, fake_db, monkeypatch) -> None:
    monkeypatch.setattr(diner_events, "_MAX_PER_WINDOW", 2)
    for _ in range(4):
        assert _send(client, _batch()).status_code == 204
    assert len(fake_db.tables["events"]) == 2


def test_the_scanned_table_is_kept(client, fake_db) -> None:
    assert _send(client, _batch(source="table", table=7)).status_code == 204
    assert fake_db.tables["events"][0]["table_number"] == 7
