"""Inbound provider webhooks. Disabled (404) until the matching secret is configured."""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from supabase import Client

from api.dependencies import get_supabase_client
from core.config import get_settings
from db.stores.billing import BillingStore
from services import analytics, billing
from services.billing_email import notify_owner

logger = logging.getLogger(__name__)
router = APIRouter(tags=["webhooks"])


# Polar event -> product event. `created` and `updated` also fire for changes nobody cares about.
_ANALYTICS_EVENTS = {
    "subscription.active": "subscription_activated",
    "subscription.canceled": "subscription_canceled",
    "subscription.uncanceled": "subscription_resumed",
    "subscription.revoked": "subscription_ended",
    "subscription.past_due": "payment_failed",
}


async def _report(
    store: BillingStore, event_type: str, restaurant_id: str | None, subscription_id: str, fields: dict
) -> None:
    """Send the billing event under the owner's user id. Never fails the webhook."""
    event = _ANALYTICS_EVENTS.get(event_type)
    if not event or not analytics.enabled():
        return
    try:
        found = await store.owner_of_subscription(restaurant_id, subscription_id)
        if found is None:
            return
        owner_id, restaurant_id = found
        analytics.capture(owner_id, event, {
            "restaurant_id": restaurant_id,
            "plan": fields.get("billed_tier") or fields.get("plan_tier"),
            "billing_interval": fields.get("billing_interval"),
        })
    except Exception:
        logger.warning("Billing event %s was not reported", event_type, exc_info=True)


async def _email_owner(
    store: BillingStore,
    client: Client,
    restaurant_id: str,
    before: dict | None,
    fields: dict,
    polar_status: str,
) -> None:
    """Send the email this change calls for, once. Never fails the webhook."""
    kind = billing.owner_notice(before, fields, polar_status)
    if not kind:
        return
    try:
        if not await store.claim_event(billing.notice_key(kind, fields), "email"):
            return
    except Exception:
        logger.exception("Could not record the %s email for restaurant %s", kind, restaurant_id)
        return
    extra = {"plan": fields.get("billed_tier")} if kind == "card_welcome" else {}
    await notify_owner(client, restaurant_id, kind, fields.get("current_period_end"), **extra)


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
        result, restaurant_id, before = await store.apply_subscription_detail(
            billing.restaurant_id_of(data), str(data.get("id") or ""), fields
        )
    except Exception:
        await store.release_event(event_id)
        logger.exception("Polar webhook %s (%s) failed; Polar will retry", event_id, event_type)
        raise HTTPException(status_code=500, detail="Processing failed.") from None
    if result == "unknown":
        logger.error("Polar subscription %s has no restaurant_id metadata and no known row: payment NOT applied", data.get("id"))
    if result == "applied" and restaurant_id:
        await _email_owner(store, client, restaurant_id, before, fields, str(data.get("status") or "").lower())
    if result == "applied":
        await _report(store, event_type, billing.restaurant_id_of(data), str(data.get("id") or ""), fields)
    return {"result": result}
