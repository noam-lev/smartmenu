from __future__ import annotations

import pytest

from db.stores import platform_flags
from tests.conftest import OWNER_A, OWNER_B, SUPER, auth
from tests.fakes import FakeSupabase

URL = "/api/owner/alpha/ordering-settings"
BODY = {
    "ordering": {"channels": {"table": True, "named": True}, "auto_accept": True, "table_count": 12},
    "tax": {"mode": "inclusive", "rate": 18, "label": "VAT"},
    "country": "IL",
}


@pytest.fixture(autouse=True)
def _flags():
    platform_flags.reset_cache()
    yield
    platform_flags.reset_cache()


def test_owner_saves_and_reads_settings_without_touching_other_keys(client, fake_db: FakeSupabase) -> None:
    restaurant = next(r for r in fake_db.tables["restaurants"] if r["id"] == "rest-A")
    restaurant["settings"] = {"currency": "ILS"}
    res = client.put(URL, json=BODY, headers=auth(OWNER_A))
    assert res.status_code == 200, res.text
    assert restaurant["settings"]["currency"] == "ILS" and restaurant["settings"]["country"] == "IL"
    view = client.get(URL, headers=auth(OWNER_A)).json()
    assert view["ordering"]["channels"] == {"table": True, "general": False, "named": True, "waiter": False}
    assert view["tax"] == {"mode": "inclusive", "rate": 18.0, "label": "VAT"}
    assert {"IL", "US"} <= {c["code"] for c in view["tax_countries"]}

    off = {**BODY, "tax": {"mode": "none"}, "country": ""}
    assert client.put(URL, json=off, headers=auth(OWNER_A)).status_code == 200
    assert "tax" not in restaurant["settings"] and "country" not in restaurant["settings"]


def test_bad_settings_and_strangers_are_refused(client) -> None:
    assert client.put(URL, json=BODY, headers=auth(OWNER_B)).status_code == 403
    no_rate = {**BODY, "tax": {"mode": "exclusive", "rate": 0}}
    assert client.put(URL, json=no_rate, headers=auth(OWNER_A)).status_code == 400
    extra = {**BODY, "ordering": {**BODY["ordering"], "online_payment": True}}
    assert client.put(URL, json=extra, headers=auth(OWNER_A)).status_code == 422


def test_only_superadmin_edits_country_defaults(client) -> None:
    url = "/api/superadmin/tax-countries"
    body = {"countries": [{"code": "CY", "mode": "inclusive", "rate": 9, "label": "VAT"}]}
    assert client.put(url, json=body, headers=auth(OWNER_A)).status_code == 403
    assert client.put(url, json=body, headers=auth(SUPER)).status_code == 200
    assert client.get(url, headers=auth(SUPER)).json()["countries"] == body["countries"]
    assert client.get(URL, headers=auth(OWNER_A)).json()["tax_countries"] == body["countries"]
