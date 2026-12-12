"""Server-Timing header and DB-call accounting."""

from __future__ import annotations

import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.timing import TimingMiddleware
from db.stores.base import Store


def _app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(TimingMiddleware)

    @app.get("/two-db-calls")
    async def two_db_calls() -> dict[str, bool]:
        await Store._run(lambda: None)
        await Store._run(lambda: None)
        return {"ok": True}

    return app


def test_server_timing_header_counts_db_calls() -> None:
    resp = TestClient(_app()).get("/two-db-calls")
    assert resp.status_code == 200
    header = resp.headers["server-timing"]
    assert header.startswith("app;dur=")
    assert 'desc="2 calls"' in header
    assert resp.headers["timing-allow-origin"] == "*"


def test_db_calls_outside_a_request_are_ignored() -> None:
    asyncio.run(Store._run(lambda: None))  # must not raise without a request context
