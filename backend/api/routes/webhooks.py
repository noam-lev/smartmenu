"""Inbound provider webhooks. Disabled (404) until the matching secret is configured."""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from supabase import Client

from api.dependencies import get_supabase_client
from core.config import get_settings
from db.stores.billing import BillingStore
from services import billing
from services.billing_email import notify_payment_failed

logger = logging.getLogger(__name__)
router = APIRouter(tags=["webhooks"])


@router.post("/polar")
async def polar_webhook(request: Request, client: Client = Depends(get_supabase_client)) -> dict[str, str]:
    settings = get_settings()
    if not settings.polar_webhook_secret:
        raise HTTPException(status_code=404, detail="Not found.")
    body = await request.body()
    headers = {k.lower(): v for k, v in request.headers.items()}
    if not billing.verify_signature(settings.polar_webhook_secret, headers, body):
        raise HTTPException(status_code=403, detail="Invalid signature.")
    try:
        event = json.loads(body)
        event_type = str(event["type"])
        data = event["data"]
    except (ValueError, KeyError, TypeError):
        raise HTTPException(status_code=400, detail="Malformed event.") from None
    if event_type not in billing.HANDLED_EVENTS or not isinstance(data, dict):
        return {"result": "ignored"}

    fields = billing.subscription_update(data, billing.parse_product_ids(settings.polar_product_ids))
    if fields is None:
        return {"result": "ignored"}

    store = BillingStore(client)
    event_id = headers.get("webhook-id", "")
    if not await store.claim_event(event_id, event_type):
        return {"result": "duplicate"}
    try:
        result, failed_for = await store.apply_subscription_detail(
            billing.restaurant_id_of(data), str(data.get("id") or ""), fields
        )
    except Exception:
        await store.release_event(event_id)
        logger.exception("Polar webhook %s (%s) failed; Polar will retry", event_id, event_type)
        raise HTTPException(status_code=500, detail="Processing failed.") from None
    if result == "unknown":
        logger.error("Polar subscription %s has no restaurant_id metadata and no known row: payment NOT applied", data.get("id"))
    if failed_for:
        await notify_payment_failed(client, failed_for)
    return {"result": result}
