from core.currencies import CURRENCIES, DEFAULT_CURRENCY, SUPPORTED_CURRENCIES, normalize_currency
from tests.conftest import OWNER_A, OWNER_B, auth

H = auth(OWNER_A)


def _settings(fake_db, rid="rest-A"):
    return next(r for r in fake_db.tables["restaurants"] if r["id"] == rid)["settings"]


def test_list_is_the_iso_set() -> None:
    assert len(CURRENCIES) == len(SUPPORTED_CURRENCIES) > 140
    assert {"ILS", "USD", "EUR", "JPY", "HUF", "AED", "BRL"} <= SUPPORTED_CURRENCIES
    assert DEFAULT_CURRENCY in SUPPORTED_CURRENCIES
    assert all(len(c) == 3 and c.isupper() for c in CURRENCIES)


def test_normalize_currency() -> None:
    assert normalize_currency(" jpy ") == "JPY"
    assert normalize_currency("XXX") is None and normalize_currency(None) is None


def test_owner_can_change_the_currency(client, fake_db) -> None:
    r = client.patch("/api/owner/alpha/restaurant", json={"currency": "jpy"}, headers=H)
    assert r.status_code == 200, r.text
    assert _settings(fake_db)["currency"] == "JPY"


def test_unknown_currency_is_rejected(client, fake_db) -> None:
    assert client.patch("/api/owner/alpha/restaurant", json={"currency": "ZZZ"}, headers=H).status_code == 422


def test_other_tenant_cannot_change_currency(client, fake_db) -> None:
    r = client.patch("/api/owner/alpha/restaurant", json={"currency": "EUR"}, headers=auth(OWNER_B))
    assert r.status_code in (403, 404)
