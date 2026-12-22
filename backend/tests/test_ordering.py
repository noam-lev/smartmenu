from __future__ import annotations

import pytest

from core.ordering import ordering_capabilities, parse_ordering_settings
from db.stores import platform_flags

from tests.conftest import OWNER_A, SUPER

ALL_ON = {"ordering": {"channels": {"table": True, "general": True, "named": True, "waiter": True},
                       "waiter_call": True, "table_count": 12}}


def test_everything_is_off_until_the_owner_turns_it_on():
    caps = ordering_capabilities("pro", "active", {}, free_gets_pro=True)
    assert caps.allowed and caps.diner_channels == () and not caps.waiter and not caps.waiter_call


@pytest.mark.parametrize(
    ("tier", "status", "free_gets_pro", "allowed"),
    [
        ("free", "trialing", True, True),
        ("free", "trialing", False, False),
        ("free", "grace", True, False),
        ("free", "expired", True, False),
        ("starter", "active", True, False),
        ("pro", "active", False, True),
        ("enterprise", "trialing", False, True),
        # a cancelled / inactive subscription falls back to the free tier
        ("pro", "inactive", False, False),
    ],
)
def test_plan_gate(tier, status, free_gets_pro, allowed):
    caps = ordering_capabilities(tier, status, ALL_ON, free_gets_pro=free_gets_pro)
    assert caps.allowed is allowed
    assert bool(caps.diner_channels) is allowed
    assert caps.waiter is allowed
    assert caps.waiter_call is allowed


def test_malformed_settings_count_as_off():
    for raw in (None, "x", {"ordering": "x"}, {"ordering": {"channels": ["table"]}},
                {"ordering": {"channels": {"table": "yes"}, "table_count": True}}):
        prefs = parse_ordering_settings(raw)
        assert prefs.diner_channels() == [] and prefs.table_count is None


def test_superadmin_can_turn_the_free_tier_perk_off(client):
    platform_flags.reset_cache()
    headers = {"Authorization": f"Bearer tok-{SUPER}"}
    assert client.get("/api/superadmin/feature-flags", headers=headers).json() == {
        "free_gets_pro_ordering": True
    }
    res = client.put("/api/superadmin/feature-flags", headers=headers, json={"free_gets_pro_ordering": False})
    assert res.status_code == 200
    assert client.get("/api/superadmin/feature-flags", headers=headers).json() == {
        "free_gets_pro_ordering": False
    }
    platform_flags.reset_cache()


def test_feature_flags_are_superadmin_only(client):
    res = client.put(
        "/api/superadmin/feature-flags",
        headers={"Authorization": f"Bearer tok-{OWNER_A}"},
        json={"free_gets_pro_ordering": False},
    )
    assert res.status_code == 403
