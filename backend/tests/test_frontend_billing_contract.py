"""The frontend billing client must call routes that exist, with the method each route accepts.

A mismatch (e.g. a GET against a POST-only route) surfaces to owners as a bare
{"detail":"Method Not Allowed"}, so catch it here instead of on a deployed environment.
"""

from __future__ import annotations

import re
from pathlib import Path

from main import app

CLIENT = Path(__file__).resolve().parents[2] / "frontend" / "lib" / "billingApi.ts"
CALL = re.compile(r'billingUrl\(slug(?:,\s*"(?P<tail>[^"]*)")?\)\s*,\s*\{(?P<opts>[^}]*)\}', re.S)


def _client_calls() -> list[tuple[str, str]]:
    calls = []
    for m in CALL.finditer(CLIENT.read_text()):
        method = re.search(r'method:\s*"(\w+)"', m["opts"])
        calls.append(((method.group(1) if method else "GET").upper(), m["tail"] or ""))
    return calls


def test_frontend_billing_calls_match_backend_routes() -> None:
    routes: dict[str, set[str]] = {}
    for route in app.routes:
        path = getattr(route, "path", "")
        prefix = "/api/owner/{restaurant_slug}/billing"
        if path.startswith(prefix):
            routes.setdefault(path[len(prefix):], set()).update(getattr(route, "methods", set()))
    calls = _client_calls()
    assert len(calls) >= 5, "billingApi.ts parsing found too few calls; update this test"
    for method, tail in calls:
        assert tail in routes, f"frontend calls missing backend route .../billing{tail}"
        assert method in routes[tail], f"frontend uses {method} on .../billing{tail}, backend allows {routes[tail]}"
