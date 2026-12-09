"""Auth/permission matrix, generated from the app's real route table.

Any new /api/owner or /api/superadmin route is automatically covered, so a
route added without an auth dependency fails the anonymous test.
"""

from __future__ import annotations

import pytest
from fastapi.routing import APIRoute

from main import app
from tests.conftest import OWNER_A, OWNER_B, STRANGER, SUPER, auth

SLUG_PARAMS = {"restaurant_slug": "bravo"}  # restaurant B; OWNER_A is not a member


def _routes(prefix: str) -> list[tuple[str, str]]:
    out = []
    for r in app.routes:
        if isinstance(r, APIRoute) and r.path.startswith(prefix):
            for m in sorted(r.methods - {"HEAD", "OPTIONS"}):
                out.append((m, r.path))
    return out



def _fill_any(path: str) -> str:
    import re

    return re.sub(r"\{(\w+)\}", lambda m: "bravo" if "slug" in m.group(1) else "some-id", path)


OWNER_ROUTES = _routes("/api/owner")
SUPER_ROUTES = _routes("/api/superadmin")
ALL_PROTECTED = OWNER_ROUTES + SUPER_ROUTES
ids = lambda routes: [f"{m} {p}" for m, p in routes]  # noqa: E731


def test_route_table_is_not_empty() -> None:
    assert len(OWNER_ROUTES) > 20 and len(SUPER_ROUTES) > 8


@pytest.mark.parametrize(("method", "path"), ALL_PROTECTED, ids=ids(ALL_PROTECTED))
def test_anonymous_is_rejected(client, method, path) -> None:
    assert client.request(method, _fill_any(path)).status_code == 401


@pytest.mark.parametrize(
    "header",
    ["Basic abc", "Bearer", "Bearer not-a-real-token", "tok-owner-a"],
    ids=["wrong-scheme", "empty-token", "unknown-token", "no-scheme"],
)
def test_invalid_credentials_rejected(client, header) -> None:
    r = client.get("/api/owner/bravo/menu", headers={"Authorization": header})
    assert r.status_code == 401


@pytest.mark.parametrize(("method", "path"), OWNER_ROUTES, ids=ids(OWNER_ROUTES))
def test_non_member_cannot_use_slug_scoped_owner_routes(client, method, path) -> None:
    if "{restaurant_slug}" not in path:
        pytest.skip("not restaurant-scoped")
    # OWNER_A and STRANGER are authenticated but not members of restaurant B.
    for who in (OWNER_A, STRANGER):
        r = client.request(method, _fill_any(path), headers=auth(who))
        assert r.status_code == 403, (who, r.status_code, r.text)


@pytest.mark.parametrize(("method", "path"), SUPER_ROUTES, ids=ids(SUPER_ROUTES))
def test_owner_cannot_use_superadmin_routes(client, method, path) -> None:
    for who in (OWNER_A, OWNER_B):
        r = client.request(method, _fill_any(path), headers=auth(who))
        assert r.status_code == 403, (who, r.status_code, r.text)


def test_unknown_restaurant_is_404_not_403(client) -> None:
    r = client.get("/api/owner/nope/menu", headers=auth(OWNER_A))
    assert r.status_code == 404


def test_member_passes_auth_on_own_restaurant(client) -> None:
    r = client.patch("/api/owner/bravo/items/item-B1", json={"name": "x"}, headers=auth(OWNER_B))
    assert r.status_code == 200


def test_superadmin_passes_auth_on_any_restaurant(client) -> None:
    for slug, item in (("alpha", "item-A1"), ("bravo", "item-B1")):
        r = client.patch(f"/api/owner/{slug}/items/{item}", json={"name": "x"}, headers=auth(SUPER))
        assert r.status_code == 200


def test_superadmin_ping_and_owner_ping(client) -> None:
    assert client.get("/api/superadmin/ping", headers=auth(SUPER)).status_code == 200
    assert client.get("/api/owner/ping", headers=auth(OWNER_A)).status_code == 200


def test_slug_is_case_insensitive_for_membership(client) -> None:
    r = client.patch("/api/owner/BRAVO/items/item-B1", json={"name": "x"}, headers=auth(OWNER_B))
    assert r.status_code == 200
    assert client.patch("/api/owner/BRAVO/items/item-B1", json={"name": "x"}, headers=auth(OWNER_A)).status_code == 403


def test_public_diner_routes_need_no_auth(client) -> None:
    r = client.get("/api/diner/menus/does-not-exist")
    assert r.status_code not in (401, 403)
