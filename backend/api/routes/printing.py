"""Printers: the owner registers them; the printers themselves poll their secret address."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from functools import partial
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from supabase import Client

from api.dependencies import (
    RestaurantAccessContext,
    get_accounts,
    get_supabase_client,
    verify_restaurant_access,
)
from api.routes.orders import _refuse, get_orders
from api.routes.staff import _capabilities
from db.stores.accounts import AccountStore
from db.stores.orders import OrderStore
from db.stores.printing import PrintStore
from services.printing import CONNECTORS, PrintQueue
from services.printing.ticket import render_ticket

printer_router = APIRouter(tags=["printing"])
owner_router = APIRouter(tags=["owner"])

MAX_PRINTERS = 10


def get_print_store(client: Client = Depends(get_supabase_client)) -> PrintStore:
    return PrintStore(client)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _queue(target: dict[str, Any], prints: PrintStore, orders: OrderStore) -> PrintQueue:
    target_id, restaurant_id = str(target["id"]), str(target["restaurant_id"])

    async def render(job: dict[str, Any]):
        settings = await orders.settings(restaurant_id)
        order = None
        if job.get("order_id"):
            order = await orders.for_ticket(restaurant_id, str(job["order_id"]))
        return render_ticket(
            order,
            width=int(target.get("paper_width") or 576),
            locale=str(settings.get("default_locale") or "en"),
            timezone=str(settings.get("timezone") or "Asia/Jerusalem"),
        )

    return PrintQueue(
        next_job=partial(prints.next_job, target_id),
        get_job=partial(prints.get_job, target_id),
        mark_sent=prints.mark_sent,
        finish=prints.finish,
        oldest_sent=partial(prints.oldest_sent, target_id),
        render=render,
    )


@printer_router.api_route("/{kind}/{token}", methods=["GET", "POST", "DELETE"], include_in_schema=False)
async def printer_poll(
    kind: str,
    token: str,
    request: Request,
    prints: PrintStore = Depends(get_print_store),
    orders: OrderStore = Depends(get_orders),
) -> Response:
    connector = CONNECTORS.get(kind)
    target = await prints.target_by_token(_hash(token)) if connector else None
    if connector is None or target is None or target["kind"] != kind:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown printer.")
    return await connector.handle(request, _queue(target, prints, orders))


class PrinterBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: str = Field(max_length=20)
    name: str = Field(default="", max_length=40)
    paper_width: Literal[384, 576] = 576


@owner_router.get("/{restaurant_slug}/printers")
async def list_printers(
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    prints: PrintStore = Depends(get_print_store),
) -> dict[str, Any]:
    return {
        "printers": await prints.targets(access["restaurant_id"]),
        "kinds": [{"kind": c.kind, "label": c.label} for c in CONNECTORS.values()],
    }


@owner_router.post("/{restaurant_slug}/printers", status_code=status.HTTP_201_CREATED)
async def add_printer(
    restaurant_slug: str,
    body: PrinterBody,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    prints: PrintStore = Depends(get_print_store),
    orders: OrderStore = Depends(get_orders),
    accounts: AccountStore = Depends(get_accounts),
    client: Client = Depends(get_supabase_client),
) -> dict[str, str]:
    """Register a printer. The address contains its key and is shown only now."""
    if body.kind not in CONNECTORS:
        raise _refuse("unknown_printer", "Unknown printer type.")
    _, caps = await _capabilities(restaurant_slug, orders, accounts, client)
    if not caps.allowed:
        raise _refuse("ordering_off", "Your plan does not include ordering.", status.HTTP_403_FORBIDDEN)
    if len(await prints.targets(access["restaurant_id"])) >= MAX_PRINTERS:
        raise _refuse("printer_limit", f"Up to {MAX_PRINTERS} printers.", status.HTTP_403_FORBIDDEN)
    token = secrets.token_urlsafe(24)
    row = await prints.add_target({
        "restaurant_id": access["restaurant_id"], "kind": body.kind, "name": body.name,
        "paper_width": body.paper_width, "token_hash": _hash(token), "enabled": True,
    })
    return {"id": str(row["id"]), "path": f"/api/print/{body.kind}/{token}"}


@owner_router.post("/{restaurant_slug}/printers/{printer_id}/test", status_code=status.HTTP_202_ACCEPTED)
async def print_test_page(
    printer_id: uuid.UUID,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    prints: PrintStore = Depends(get_print_store),
) -> dict[str, str]:
    targets = await prints.targets(access["restaurant_id"])
    if not any(str(t["id"]) == str(printer_id) for t in targets):
        raise _refuse("not_found", "Printer not found.", status.HTTP_404_NOT_FOUND)
    await prints.add_job(access["restaurant_id"], str(printer_id))
    return {"status": "queued"}


@owner_router.delete("/{restaurant_slug}/printers/{printer_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_printer(
    printer_id: uuid.UUID,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    prints: PrintStore = Depends(get_print_store),
) -> None:
    if not await prints.remove_target(access["restaurant_id"], str(printer_id)):
        raise _refuse("not_found", "Printer not found.", status.HTTP_404_NOT_FOUND)
