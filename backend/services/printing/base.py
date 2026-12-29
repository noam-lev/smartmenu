from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Protocol

from fastapi import Request, Response
from PIL import Image


@dataclass
class PrintQueue:
    """What a connector may do with one printer's jobs."""

    next_job: Callable[[], Awaitable[dict[str, Any] | None]]  # waiting job, not yet handed out
    get_job: Callable[[str], Awaitable[dict[str, Any] | None]]
    mark_sent: Callable[[dict[str, Any]], Awaitable[None]]
    finish: Callable[[str, bool], Awaitable[None]]  # job id, printed?
    oldest_sent: Callable[[], Awaitable[dict[str, Any] | None]]
    render: Callable[[dict[str, Any]], Awaitable[Image.Image]]  # 1-bit ticket


class PrintConnector(Protocol):
    kind: str
    label: str

    async def handle(self, request: Request, queue: PrintQueue) -> Response:
        """Answer one request from the printer, which polls the server."""
        ...


CONNECTORS: dict[str, PrintConnector] = {}


def register(connector: PrintConnector) -> None:
    CONNECTORS[connector.kind] = connector
