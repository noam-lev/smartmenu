"""Waiters: the owner manages them; they enter orders from their own screen."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from supabase import Client

from api.dependencies import (
    RestaurantAccessContext,
    get_accounts,
    get_db,
    get_supabase_client,
    verify_restaurant_access,
    verify_staff_access,
)
from api.routes.orders import OrderLineBody, _refuse, get_menu_reader, get_orders
from core.config import get_settings
from core.exceptions import MenuNotFoundError
from core.features import DEFAULT_PLAN_TIER, effective_limit
from core.locales import FALLBACK_LOCALE
from core.menu_localize import resolve_effective_locale, slim_menu_payload
from core.order_pricing import OrderError
from core.ordering import Capabilities, ordering_capabilities
from db.repository import MenuRepository
from db.stores.accounts import AccountStore
from db.stores.admin import AdminStore, UserLookupError
from db.stores.menu_read import MenuReadStore
from db.stores.onboarding import OnboardingStore
from db.stores.orders import OrderStore
from db.stores.plan_limits import PlanLimitsStore
from db.stores.platform_flags import PlatformFlagsStore
from models.schemas import MenuPayload
from services.order_service import place_order
from services.staff_email import app_origin, send_staff_invite
from services import analytics

logger = logging.getLogger(__name__)

router = APIRouter(tags=["owner"])

RESEND_AFTER_SECONDS = 60
# Invite mails go to any address the owner types and carry the restaurant's name, so they are capped.
INVITES_PER_DAY = 30
_last_invite: dict[tuple[str, str], float] = {}


async def _invite_allowed(usage: OnboardingStore, restaurant_id: str, owner_id: str | None) -> bool:
    kind = f"invite:{restaurant_id}"
    # Recorded before counting, so parallel requests cannot all slip under the limit.
    await usage.record_usage(kind, owner_id, None)
    return await usage.usage_count(kind, within=timedelta(days=1)) <= INVITES_PER_DAY


async def _invite(
    store: OrderStore, usage: OnboardingStore, slug: str, owner_id: str | None, user_id: str,
    email: str, request: Request,
) -> bool:
    restaurant = await store.restaurant(slug) or {}
    if not await _invite_allowed(usage, str(restaurant.get("id")), owner_id):
        return False
    settings = get_settings()
    _last_invite[(str(restaurant.get("id")), user_id)] = time.monotonic()
    return await asyncio.to_thread(
        send_staff_invite,
        settings,
        email=email,
        restaurant_name=str(restaurant.get("name") or slug),
        slug=slug,
        locale=str((restaurant.get("settings") or {}).get("default_locale") or FALLBACK_LOCALE),
        site=app_origin(settings, request.headers.get("origin")),
    )


def get_plan_limits(client: Client = Depends(get_supabase_client)) -> PlanLimitsStore:
    return PlanLimitsStore(client)


async def _waiter_limit(access: RestaurantAccessContext, limits: PlanLimitsStore) -> int | None:
    """How many waiters this restaurant may have; None for superadmins (exempt)."""
    if access.get("role") == "superadmin":
        return None
    tier = str(access.get("plan_tier") or DEFAULT_PLAN_TIER)
    return effective_limit(tier, "max_waiters", await limits.overrides())


def get_usage(client: Client = Depends(get_supabase_client)) -> OnboardingStore:
    return OnboardingStore(client)


def get_admin(client: Client = Depends(get_supabase_client)) -> AdminStore:
    return AdminStore(client)


class StaffBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    email: EmailStr


class StaffOrderBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    lines: list[OrderLineBody] = Field(min_length=1, max_length=50)
    idempotency_key: uuid.UUID
    table_number: int | None = Field(default=None, ge=1, le=9999)
    name: str = Field(default="", max_length=40)
    notes: str = Field(default="", max_length=300)


async def _capabilities(
    slug: str, store: OrderStore, accounts: AccountStore, client: Client
) -> tuple[dict[str, Any], Capabilities]:
    restaurant = await store.restaurant(slug)
    if restaurant is None:
        raise _refuse("not_found", "Restaurant not found.", status.HTTP_404_NOT_FOUND)
    sub_status, plan_tier = await accounts.subscription_status(str(restaurant["id"]))
    flags = await PlatformFlagsStore(client).flags()
    return restaurant, ordering_capabilities(
        plan_tier or "free", sub_status, restaurant.get("settings"),
        free_gets_pro=flags["free_gets_pro_ordering"],
    )


@router.get("/{restaurant_slug}/staff-context")
async def staff_context(
    restaurant_slug: str,
    access: RestaurantAccessContext = Depends(verify_staff_access),
    store: OrderStore = Depends(get_orders),
    accounts: AccountStore = Depends(get_accounts),
    client: Client = Depends(get_supabase_client),
) -> dict[str, Any]:
    """What the waiter screen needs to know before it shows anything."""
    _, caps = await _capabilities(restaurant_slug, store, accounts, client)
    return {"can_order": caps.waiter, "table_count": caps.table_count, "tables": caps.tables, "role": access["role"]}


@router.get("/{restaurant_slug}/staff-menu", response_model=MenuPayload)
async def staff_menu(
    restaurant_slug: str,
    lang: str | None = Query(default=None),
    menu: str | None = Query(default=None),
    _access: RestaurantAccessContext = Depends(verify_staff_access),
    db: MenuRepository = Depends(get_db),
) -> MenuPayload:
    """The menu page as owners and waiters see it: hidden dishes included, flagged is_visible=False."""
    payload = await db.get_fat_menu_by_slug(restaurant_slug, menu, scheduled=True, include_hidden=True)
    if payload is None:
        raise MenuNotFoundError(code=await db.diagnose_menu_not_found_reason(restaurant_slug))
    return slim_menu_payload(payload, resolve_effective_locale(lang, payload.restaurant.default_locale))


@router.post("/{restaurant_slug}/staff-orders", status_code=status.HTTP_201_CREATED)
async def create_staff_order(
    restaurant_slug: str,
    body: StaffOrderBody,
    access: RestaurantAccessContext = Depends(verify_staff_access),
    store: OrderStore = Depends(get_orders),
    menus: MenuReadStore = Depends(get_menu_reader),
    accounts: AccountStore = Depends(get_accounts),
    client: Client = Depends(get_supabase_client),
) -> dict[str, Any]:
    restaurant, caps = await _capabilities(restaurant_slug, store, accounts, client)
    if not caps.waiter:
        raise _refuse("ordering_off", "Waiter orders are turned off.", status.HTTP_403_FORBIDDEN)
    if body.table_number and caps.table_count and body.table_number > caps.table_count:
        raise _refuse("bad_table", "There is no table with that number.")

    restaurant_id = str(restaurant["id"])
    key = str(body.idempotency_key)
    order = await store.by_idempotency_key(restaurant_id, key)
    if order is None:
        try:
            # A signed-in waiter: no spam limits, and any menu may be ordered from at any hour.
            order = await place_order(
                store=store,
                menus=menus,
                restaurant=restaurant,
                lines=[line.requested() for line in body.lines],
                check_schedule=False,
                order={
                    "source": "waiter",
                    "table_number": body.table_number,
                    "guest_label": body.name,
                    "notes": body.notes,
                    "status": "in_progress",  # entered by staff: straight to the kitchen
                    "idempotency_key": key,
                    "created_by": access["user_id"],
                },
            )
        except OrderError as exc:
            raise _refuse(exc.code, exc.message) from exc
    return {"display_number": int(order["display_number"]), "total": float(order["total"])}


@router.get("/{restaurant_slug}/staff")
async def list_staff(
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    admin: AdminStore = Depends(get_admin),
    limits: PlanLimitsStore = Depends(get_plan_limits),
) -> dict[str, Any]:
    members = await admin.list_members(access["restaurant_id"])
    limit = await _waiter_limit(access, limits)
    return {
        # Enterprise is unlimited as far as the owner is concerned (the spam cap is not shown).
        "limit": None if access.get("plan_tier") == "enterprise" else limit,
        "staff": [m for m in members if m["role"] == "staff"],
        "owners": [m for m in members if m["role"] != "staff"],
    }


@router.post("/{restaurant_slug}/staff", status_code=status.HTTP_201_CREATED)
async def add_staff(
    restaurant_slug: str,
    body: StaffBody,
    request: Request,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    admin: AdminStore = Depends(get_admin),
    store: OrderStore = Depends(get_orders),
    limits: PlanLimitsStore = Depends(get_plan_limits),
    usage: OnboardingStore = Depends(get_usage),
) -> dict[str, Any]:
    """Give an email access to the waiter screen.

    No password is set: the waiter is mailed the link to the screen and signs in with a code
    sent to that address (or with Google), so the owner never controls the account.
    """
    restaurant_id = access["restaurant_id"]
    members = await admin.list_members(restaurant_id)
    limit = await _waiter_limit(access, limits)
    if limit == 0:
        raise _refuse("staff_plan", "Waiters are not included in this plan.", status.HTTP_403_FORBIDDEN)
    if limit is not None and sum(1 for m in members if m["role"] == "staff") >= limit:
        raise _refuse("staff_limit", f"Up to {limit} waiters on this plan.", status.HTTP_403_FORBIDDEN)
    email = str(body.email).lower()
    try:
        user_id = await admin.find_user_id_by_email(email) or await admin.create_user(email)
    except UserLookupError as exc:
        raise _refuse("lookup_failed", "Could not add this address.", status.HTTP_502_BAD_GATEWAY) from exc
    if not await admin.add_member(restaurant_id, user_id, "staff"):
        raise _refuse("already_member", "This person already has access.", status.HTTP_409_CONFLICT)
    waiters = sum(1 for m in members if m["role"] == "staff") + 1
    analytics.capture(access["user_id"], "waiter_added", {"restaurant_id": restaurant_id, "waiters": waiters})
    sent = await _invite(store, usage, restaurant_slug, access["user_id"], user_id, email, request)
    return {"user_id": user_id, "email": email, "invite_sent": sent}


@router.post("/{restaurant_slug}/staff/{user_id}/invite")
async def resend_invite(
    restaurant_slug: str,
    user_id: uuid.UUID,
    request: Request,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    admin: AdminStore = Depends(get_admin),
    store: OrderStore = Depends(get_orders),
    usage: OnboardingStore = Depends(get_usage),
) -> dict[str, bool]:
    members = await admin.list_members(access["restaurant_id"])
    member = next((m for m in members if m["user_id"] == str(user_id) and m["role"] == "staff"), None)
    if member is None or not member.get("email"):
        raise _refuse("not_found", "Waiter not found.", status.HTTP_404_NOT_FOUND)
    last = _last_invite.get((str(access["restaurant_id"]), str(user_id)))
    if last is not None and time.monotonic() - last < RESEND_AFTER_SECONDS:
        raise _refuse("too_soon", "Wait a minute before sending again.", status.HTTP_429_TOO_MANY_REQUESTS)
    sent = await _invite(
        store, usage, restaurant_slug, access["user_id"], str(user_id), str(member["email"]), request
    )
    return {"sent": sent}


@router.delete("/{restaurant_slug}/staff/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_staff(
    user_id: uuid.UUID,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    admin: AdminStore = Depends(get_admin),
) -> None:
    members = await admin.list_members(access["restaurant_id"])
    # Only waiters can be removed here, never an owner.
    if not any(m["user_id"] == str(user_id) and m["role"] == "staff" for m in members):
        raise _refuse("not_found", "Waiter not found.", status.HTTP_404_NOT_FOUND)
    await admin.remove_member(access["restaurant_id"], str(user_id))
