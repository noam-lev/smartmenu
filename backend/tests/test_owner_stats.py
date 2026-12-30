import pytest

from db.stores import platform_flags
from tests.conftest import OWNER_A, OWNER_B, SUPER, auth
from tests.fakes import FakeSupabase

URL = "/api/owner/alpha/stats"


@pytest.fixture(autouse=True)
def _stats(fake_db: FakeSupabase):
    platform_flags.reset_cache()
    fake_db.menu_stats = {
        "views": 5, "visitors": 3, "daily": [{"day": "2026-12-30", "views": 5, "orders": 2}],
        "dishes": [], "languages": [], "hours": [], "sources": [], "tables": [],
        "orders": 2, "revenue": [{"currency": "ILS", "total": 40}], "waiter_calls": 1,
    }
    yield
    platform_flags.reset_cache()


def _subscribe(fake_db: FakeSupabase, tier: str, status: str) -> None:
    fake_db.tables["subscriptions"] = [{"restaurant_id": "rest-A", "plan_tier": tier, "status": status}]


@pytest.mark.parametrize(
    ("tier", "status", "level"),
    [
        ("starter", "active", "basic"),
        ("free", "expired", "basic"),
        ("free", "trialing", "full"),
        ("pro", "active", "full"),
        ("enterprise", "active", "studio"),
    ],
)
def test_the_plan_decides_what_is_returned(client, fake_db: FakeSupabase, tier, status, level) -> None:
    _subscribe(fake_db, tier, status)
    res = client.get(f"{URL}?days=7", headers=auth(OWNER_A))
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["level"], body["days"], body["views"]) == (level, 30 if level == "basic" else 7, 5)
    assert ("dishes" in body) == (level != "basic")
    assert ("revenue" in body) == (level == "studio")
    if level == "full":
        assert "orders" not in body["daily"][0]


def test_only_the_owner_or_superadmin(client) -> None:
    assert client.get(URL, headers=auth(OWNER_B)).status_code == 403
    assert client.get(URL).status_code in (401, 403)
    assert client.get(URL, headers=auth(SUPER)).json()["level"] == "studio"
