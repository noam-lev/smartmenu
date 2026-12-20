import asyncio

import httpx
import pytest

from services import turnstile


def _run(coro):
    return asyncio.run(coro)


def _mock(monkeypatch, payload):
    real = httpx.AsyncClient

    def factory(*a, **kw):
        kw["transport"] = httpx.MockTransport(lambda req: httpx.Response(200, json=payload))
        return real(*a, **kw)

    monkeypatch.setattr(turnstile.httpx, "AsyncClient", factory)


def test_skipped_without_secret(monkeypatch):
    monkeypatch.delenv("TURNSTILE_SECRET_KEY", raising=False)
    assert _run(turnstile.verify_turnstile(None, None)) is True


def test_missing_token_rejected(monkeypatch):
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "s")
    assert _run(turnstile.verify_turnstile(None, "1.1.1.1")) is False


@pytest.mark.parametrize(
    "payload,action,hosts,ok",
    [
        ({"success": True, "action": "lead", "hostname": "tafrito.com"}, "lead", "", True),
        ({"success": False}, "lead", "", False),
        ({"success": True, "action": "other", "hostname": "tafrito.com"}, "lead", "", False),
        ({"success": True, "action": "lead", "hostname": "evil.com"}, "lead", "tafrito.com", False),
        ({"success": True, "action": "lead", "hostname": "tafrito.com"}, "lead", "tafrito.com", True),
    ],
)
def test_siteverify_checks(monkeypatch, payload, action, hosts, ok):
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "s")
    monkeypatch.setenv("TURNSTILE_HOSTNAMES", hosts)
    _mock(monkeypatch, payload)
    assert _run(turnstile.verify_turnstile("tok", "1.1.1.1", action=action)) is ok
