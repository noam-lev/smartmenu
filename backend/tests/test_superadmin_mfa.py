"""Superadmins with an authenticator app must have used it in the current session."""

from __future__ import annotations

import base64
import json
from types import SimpleNamespace

from tests.conftest import OWNER_A, SUPER


def _token(fake_db, aal: str) -> str:
    claims = base64.urlsafe_b64encode(json.dumps({"aal": aal}).encode()).decode().rstrip("=")
    token = f"h.{claims}.s"
    fake_db.tokens[token] = SUPER
    return token


def _get(client, path: str, token: str):
    return client.get(path, headers={"Authorization": f"Bearer {token}"})


def _enrol(fake_db, status: str = "verified") -> None:
    fake_db.factors[SUPER] = [SimpleNamespace(status=status)]


def test_without_an_authenticator_nothing_changes(client, fake_db):
    token = _token(fake_db, "aal1")
    assert _get(client, "/api/superadmin/ping", token).status_code == 200
    assert _get(client, "/api/owner/alpha/orders", token).status_code == 200
    _enrol(fake_db, status="unverified")  # an abandoned setup locks nobody out
    assert _get(client, "/api/superadmin/ping", token).status_code == 200


def test_once_set_up_a_password_alone_is_not_enough(client, fake_db):
    _enrol(fake_db)
    weak = _token(fake_db, "aal1")
    res = _get(client, "/api/superadmin/ping", weak)
    assert res.status_code == 403 and res.json()["detail"]["code"] == "mfa_required"
    # Nor does the superadmin role open other people's restaurants.
    assert _get(client, "/api/owner/alpha/orders", weak).status_code == 403
    strong = _token(fake_db, "aal2")
    assert _get(client, "/api/superadmin/ping", strong).status_code == 200
    assert _get(client, "/api/owner/alpha/orders", strong).status_code == 200


def test_it_can_be_made_mandatory(client, fake_db, monkeypatch):
    monkeypatch.setenv("SUPERADMIN_REQUIRE_MFA", "true")
    assert _get(client, "/api/superadmin/ping", _token(fake_db, "aal1")).status_code == 403
    assert _get(client, "/api/superadmin/ping", _token(fake_db, "aal2")).status_code == 200
    # Owners are not affected.
    assert _get(client, "/api/owner/alpha/orders", f"tok-{OWNER_A}").status_code == 200
