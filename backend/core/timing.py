"""Per-request timing: total time and time spent in database calls.

Exposed as a `Server-Timing` response header (visible in the browser DevTools
"Timing" tab) and logged for slow requests, so we can see where time goes.
"""

from __future__ import annotations

import logging
import time
from contextvars import ContextVar
from dataclasses import dataclass

from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("timing")

SLOW_REQUEST_MS = 800.0


@dataclass
class RequestTiming:
    db_ms: float = 0.0
    db_calls: int = 0


_current: ContextVar[RequestTiming | None] = ContextVar("request_timing", default=None)


def record_db_call(elapsed_ms: float) -> None:
    timing = _current.get()
    if timing is not None:
        timing.db_ms += elapsed_ms
        timing.db_calls += 1


def server_timing_value(total_ms: float, timing: RequestTiming) -> str:
    return (
        f'app;dur={total_ms:.1f}, '
        f'db;dur={timing.db_ms:.1f};desc="{timing.db_calls} calls"'
    )


class TimingMiddleware:
    """Pure ASGI middleware (keeps streaming responses intact)."""

    def __init__(self, app: ASGIApp, slow_ms: float = SLOW_REQUEST_MS) -> None:
        self.app = app
        self.slow_ms = slow_ms

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        timing = RequestTiming()
        token = _current.set(timing)
        start = time.perf_counter()
        status_code = 0

        async def send_with_timing(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                total_ms = (time.perf_counter() - start) * 1000
                headers = list(message.get("headers", []))
                headers.append(
                    (b"server-timing", server_timing_value(total_ms, timing).encode())
                )
                headers.append((b"timing-allow-origin", b"*"))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_timing)
        finally:
            total_ms = (time.perf_counter() - start) * 1000
            _current.reset(token)
            if total_ms >= self.slow_ms:
                logger.warning(
                    "slow request %s %s status=%s total=%.0fms db=%.0fms db_calls=%d",
                    scope.get("method"),
                    scope.get("path"),
                    status_code,
                    total_ms,
                    timing.db_ms,
                    timing.db_calls,
                )
