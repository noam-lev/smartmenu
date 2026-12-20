"""Superadmin PATCH /restaurants/{slug}/subscription accepts every status the system uses."""

from __future__ import annotations

import pytest

from tests.conftest import SUPER, auth

H = auth(SUPER)


def _patch(client, tier="pro", status=None):
    body = {"plan_tier": tier}
    if status is not None:
        body["subscription_status"] = status
    return client.patch("/api/superadmin/restaurants/alpha/subscription", json=body, headers=H)


@pytest.mark.parametrize("status", ["active", "inactive", "trialing", "grace", "expired", " Trialing "])
def test_known_statuses_accepted(client, fake_db, status):
    r = _patch(client, status=status)
    assert r.status_code == 200, r.text
    assert r.json()["subscription"]["status"] == status.strip().lower()


def test_default_status_is_active(client, fake_db):
    assert _patch(client).json()["subscription"]["status"] == "active"


@pytest.mark.parametrize("status", ["bogus", "", "cancelled"])
def test_unknown_status_rejected(client, fake_db, status):
    assert _patch(client, status=status).status_code == 422


def test_unknown_tier_rejected(client, fake_db):
    assert _patch(client, tier="platinum").status_code == 422
