"""Superadmin coupon screen: list, create, delete against a mocked Polar."""

from __future__ import annotations

import json

import httpx
import pytest

from api.routes import superadmin_coupons
from core.config import get_settings
from main import app
from services.polar_client import PolarClient
from tests.conftest import SUPER, auth

H = auth(SUPER)
PRODUCTS = json.dumps({"pro": {"month": "prod-pm", "year": "prod-py"}})
DISCOUNT = {
    "id": "d1", "name": "Launch", "code": "LAUNCH20", "type": "percentage", "basis_points": 2000,
    "duration": "once", "max_redemptions": 5, "redemptions_count": 5, "ends_at": None, "starts_at": None,
    "products": [{"id": "prod-pm"}],
}
NEW = {"name": "Friends", "code": "FRIENDS50", "type": "percentage", "percent": 50, "duration": "repeating",
       "duration_in_months": 3, "max_redemptions": 10, "ends_at": "2999-01-01T00:00:00Z", "products": ["pro:month"]}


@pytest.fixture
def polar(client, monkeypatch):
    calls: list[tuple[str, str, dict]] = []
    state = {"status": 200}

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else {}
        calls.append((request.method, request.url.path, body))
        if state["status"] != 200:
            return httpx.Response(state["status"], json={"detail": "nope"})
        if request.method == "GET":
            return httpx.Response(200, json={"items": [DISCOUNT], "pagination": {"max_page": 1}})
        if request.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(201, json={**DISCOUNT, **body, "id": "d2", "redemptions_count": 0, "products": []})

    s = get_settings()
    monkeypatch.setattr(s, "polar_product_ids", PRODUCTS, raising=False)
    monkeypatch.setattr(s, "polar_access_token", "tok", raising=False)
    app.dependency_overrides[superadmin_coupons.get_polar] = lambda: PolarClient(
        s, transport=httpx.MockTransport(handler)
    )
    yield calls, state
    app.dependency_overrides.pop(superadmin_coupons.get_polar, None)


def test_list_names_plans_and_marks_used_up(client, polar):
    data = client.get("/api/superadmin/coupons", headers=H).json()
    assert data["plans"] == ["pro:month", "pro:year"]
    (row,) = data["coupons"]
    assert row["products"] == ["pro:month"] and row["usable"] is False


def test_create_sends_polar_shape(client, polar):
    calls, _ = polar
    r = client.post("/api/superadmin/coupons", json=NEW, headers=H)
    assert r.status_code == 201, r.text
    body = calls[-1][2]
    assert body["basis_points"] == 5000 and body["products"] == ["prod-pm"]
    assert body["duration_in_months"] == 3 and body["max_redemptions"] == 10
    assert "percent" not in body and "amounts" not in body


def test_create_fixed_amount(client, polar):
    calls, _ = polar
    payload = {"name": "Ten", "code": "TEN10", "type": "fixed", "amounts": {"usd": 1000}, "duration": "once"}
    assert client.post("/api/superadmin/coupons", json=payload, headers=H).status_code == 201
    assert calls[-1][2]["amounts"] == {"usd": 1000}


@pytest.mark.parametrize("change", [
    {"code": "has space"}, {"percent": None}, {"percent": 101}, {"duration_in_months": None},
    {"ends_at": "2000-01-01T00:00:00Z"}, {"starts_at": "2999-02-01T00:00:00Z"}, {"max_redemptions": 0},
    {"type": "fixed"},
])
def test_create_rejects_bad_input(client, polar, change):
    calls, _ = polar
    assert client.post("/api/superadmin/coupons", json={**NEW, **change}, headers=H).status_code == 422
    assert not calls


def test_unknown_plan(client, polar):
    r = client.post("/api/superadmin/coupons", json={**NEW, "products": ["starter:month"]}, headers=H)
    assert r.status_code == 400


def test_delete(client, polar):
    calls, _ = polar
    assert client.delete("/api/superadmin/coupons/d1", headers=H).status_code == 204
    assert calls[-1][:2] == ("DELETE", "/v1/discounts/d1")


def test_missing_permission_is_named(client, polar):
    _, state = polar
    state["status"] = 403
    r = client.post("/api/superadmin/coupons", json=NEW, headers=H)
    assert r.status_code == 502 and "discounts:write" in r.json()["detail"]
