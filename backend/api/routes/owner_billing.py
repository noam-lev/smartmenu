"""Owner billing: current plan, start a Polar checkout, open the Polar customer portal.

Open to the restaurant's owners (and superadmins) even after the trial ended, because that is
exactly when they need to pay. Changing plan, cancelling and updating the card happen in Polar's
portal; the webhook (api/routes/webhooks.py) is what updates our subscription row.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from api.dependencies import RestaurantAccessContext, get_accounts, get_current_user, verify_billing_access
from core.config import get_settings
from db.stores.accounts import AccountStore
from services.billing import PROVIDER, parse_product_ids
from services.polar_client import PolarClient, PolarError

logger = logging.getLogger(__name__)
router = APIRouter(tags=["owner-billing"])


class CheckoutPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan: Literal["starter", "pro", "enterprise"]
    interval: Literal["month", "year"] = "month"


def _require_owner(access: RestaurantAccessContext) -> None:
    if str(access.get("role") or "").lower() not in ("owner", "superadmin"):
        raise HTTPException(status_code=403, detail="Only the restaurant owner can manage billing.")


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else None)


def _product_for(plan: str, interval: str) -> str | None:
    for product_id, (tier, ivl) in parse_product_ids(get_settings().polar_product_ids).items():
        if (tier, ivl) == (plan, interval):
            return product_id
    return None


_PRICE_TTL_SECONDS = 600
_price_cache: dict[str, Any] = {"at": 0.0, "key": "", "data": None}


async def _plan_prices(settings: Any) -> dict[str, dict[str, dict[str, int]]]:
    """{plan: {interval: {currency: cents}}} read from Polar, cached for ten minutes."""
    key = f"{settings.polar_server}|{settings.polar_product_ids}"
    if _price_cache["data"] is not None and _price_cache["key"] == key and time.time() - _price_cache["at"] < _PRICE_TTL_SECONDS:
        return _price_cache["data"]
    products = parse_product_ids(settings.polar_product_ids)
    client = PolarClient(settings)
    ids = list(products)
    prices = await asyncio.gather(*(client.get_product_prices(pid) for pid in ids))
    out: dict[str, dict[str, dict[str, int]]] = {}
    for pid, by_currency in zip(ids, prices, strict=True):
        tier, interval = products[pid]
        out.setdefault(tier, {})[interval] = by_currency
    _price_cache.update(at=time.time(), key=key, data=out)
    return out


@router.get("/{restaurant_slug}/billing/prices")
async def get_prices(access: RestaurantAccessContext = Depends(verify_billing_access)) -> dict[str, Any]:
    """The plans' prices exactly as Polar will charge them, so the page never drifts from checkout."""
    _require_owner(access)
    settings = get_settings()
    if not settings.polar_access_token or not settings.polar_product_ids:
        raise HTTPException(status_code=503, detail="Billing is not available yet.")
    try:
        return {"plans": await _plan_prices(settings)}
    except (PolarError, KeyError, ValueError):
        raise HTTPException(status_code=502, detail="Could not load prices.") from None


@router.get("/{restaurant_slug}/billing")
async def get_billing(
    access: RestaurantAccessContext = Depends(verify_billing_access),
    accounts: AccountStore = Depends(get_accounts),
) -> dict[str, Any]:
    _require_owner(access)
    sub = await accounts.billing_summary(str(access["restaurant_id"]))
    return {
        "plan_tier": access.get("plan_tier"),
        "status": access.get("subscription_status"),
        "billing_interval": sub.get("billing_interval"),
        "current_period_end": sub.get("current_period_end"),
        "cancel_at_period_end": bool(sub.get("cancel_at_period_end")),
        "past_due": bool(sub.get("past_due")),
        "managed_by_provider": sub.get("payment_provider") == PROVIDER,
        "billing_enabled": bool(get_settings().polar_access_token and get_settings().polar_product_ids),
    }


@router.post("/{restaurant_slug}/billing/checkout")
async def start_checkout(
    payload: CheckoutPayload,
    request: Request,
    access: RestaurantAccessContext = Depends(verify_billing_access),
    user_id: str = Depends(get_current_user),
    accounts: AccountStore = Depends(get_accounts),
) -> dict[str, str]:
    _require_owner(access)
    settings = get_settings()
    product_id = _product_for(payload.plan, payload.interval)
    if not product_id or not settings.polar_access_token:
        raise HTTPException(status_code=503, detail="Billing is not available yet.")
    sub = await accounts.billing_summary(str(access["restaurant_id"]))
    if sub.get("payment_provider") == PROVIDER and sub.get("external_subscription_id") and (
        sub.get("status") == "active" and sub.get("plan_tier") != "free"
    ):
        raise HTTPException(
            status_code=409,
            detail="This restaurant already has a paid subscription. Change it from the billing portal.",
        )
    slug = str(access["restaurant_slug"])
    back = f"{settings.polar_redirect_app_url}/{slug}/admin"
    try:
        url = await PolarClient(settings).create_checkout(
            product_id=product_id,
            external_customer_id=user_id,
            restaurant_id=str(access["restaurant_id"]),
            success_url=f"{back}?billing=success",
            return_url=back,
            customer_ip=_client_ip(request),
        )
    except PolarError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
    return {"url": url}


@router.post("/{restaurant_slug}/billing/portal")
async def open_portal(
    access: RestaurantAccessContext = Depends(verify_billing_access),
    accounts: AccountStore = Depends(get_accounts),
) -> dict[str, str]:
    _require_owner(access)
    sub = await accounts.billing_summary(str(access["restaurant_id"]))
    customer_id = sub.get("external_customer_id")
    if sub.get("payment_provider") != PROVIDER or not customer_id:
        raise HTTPException(status_code=404, detail="No paid subscription to manage.")
    settings = get_settings()
    try:
        url = await PolarClient(settings).create_portal_url(
            customer_id=str(customer_id),
            return_url=f"{settings.polar_redirect_app_url}/{access['restaurant_slug']}/admin",
        )
    except PolarError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
    return {"url": url}
