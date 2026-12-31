"""Refuse oversized request bodies before they are buffered or spooled to disk."""

from __future__ import annotations

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Uploads: up to 7 images of 10MB each, plus the multipart framing.
MAX_MULTIPART_BYTES = 72 * 1024 * 1024
# Everything else is JSON. The largest is a whole menu (thousands of items), well under this.
MAX_BODY_BYTES = 5 * 1024 * 1024


class _TooLarge(Exception):
    pass


def _too_large() -> JSONResponse:
    return JSONResponse(
        status_code=413,
        content={"detail": {"code": "request_too_large", "message": "The upload is too large."}},
    )


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope["headers"])
        multipart = headers.get(b"content-type", b"").lower().startswith(b"multipart/")
        limit = MAX_MULTIPART_BYTES if multipart else MAX_BODY_BYTES
        declared = headers.get(b"content-length", b"")
        if declared.isdigit() and int(declared) > limit:
            await _too_large()(scope, receive, send)
            return

        # A chunked request declares no length, so count what actually arrives.
        received = 0
        exceeded = False
        started = False

        async def limited_receive() -> Message:
            nonlocal received, exceeded
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    exceeded = True
                    raise _TooLarge
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal started
            # FastAPI turns a failed body read into its own 400; replace that with the 413.
            if exceeded:
                return
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except _TooLarge:
            pass
        if exceeded and not started:
            await _too_large()(scope, receive, send)
