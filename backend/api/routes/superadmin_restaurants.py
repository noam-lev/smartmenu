"""Superadmin restaurant management endpoints (JWT Bearer auth)."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from supabase import Client

from api.dependencies import get_supabase_client, verify_superadmin
from core.config import get_settings
from core.currencies import normalize_currency
from core.features import MAX_UPLOAD_BYTES
from db.stores.admin import (
    AdminStore,
    OnboardFailed,
    RestaurantNotFound,
    SlugTaken,
    UpdateFailed,
    UserLookupError,
)
from models.schemas import ParsedCategory
from services.image_service import onboarding_folder
from services.image_service import upload_image as cloudinary_upload
from services.billing import unused_time_refund
from services.polar_client import PolarClient, PolarError, order_net, order_refundable

logger = logging.getLogger(__name__)


router = APIRouter(tags=["superadmin-restaurants"])

_VALID_PLAN_TIERS = frozenset({"free", "starter", "pro", "enterprise"})
# Every status the system writes: active/inactive (manual), trialing (self-signup trial),
# grace/expired (trial lifecycle job, see services/trial_lifecycle.py).
_VALID_SUB_STATUSES = frozenset({"active", "inactive", "trialing", "grace", "expired"})


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_admin_store(supabase_client: Client = Depends(get_supabase_client)) -> AdminStore:
    return AdminStore(supabase_client)


async def _resolve_restaurant_id(admin: AdminStore, slug: str) -> str:
    rid = await admin.resolve_restaurant_id(slug)
    if not rid:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )
    return rid


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class RestaurantPatchBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = None
    slug: str | None = None
    is_active: bool | None = None
    theme_color: str | None = None
    currency: str | None = None
    default_locale: str | None = None

    @field_validator("slug", mode="before")
    @classmethod
    def normalize_slug(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().lower().replace(" ", "-")
        return value

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        code = normalize_currency(value)
        if code is None:
            raise ValueError("currency is not a supported currency.")
        return code

    @field_validator("name", "theme_color", "currency", "default_locale", mode="before")
    @classmethod
    def strip_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip() or None
        return value


class AddMemberBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    email: str
    role: str = "owner"

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("role", mode="before")
    @classmethod
    def normalize_role(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().lower()
        return value


class UpdateMemberRoleBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    role: str

    @field_validator("role", mode="before")
    @classmethod
    def normalize_role(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().lower()
        return value


class UpdateSubscriptionBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    plan_tier: str
    subscription_status: str = "active"

    @field_validator("plan_tier")
    @classmethod
    def validate_tier(cls, value: str) -> str:
        v = value.strip().lower()
        if v not in _VALID_PLAN_TIERS:
            raise ValueError(f"plan_tier must be one of: {', '.join(sorted(_VALID_PLAN_TIERS))}")
        return v

    @field_validator("subscription_status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        v = value.strip().lower()
        if v not in _VALID_SUB_STATUSES:
            raise ValueError(f"status must be one of: {', '.join(sorted(_VALID_SUB_STATUSES))}")
        return v


# ---------------------------------------------------------------------------
# 1. List restaurants
# ---------------------------------------------------------------------------

@router.get("/restaurants")
async def list_restaurants(
    search: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    _user_id: str = Depends(verify_superadmin),
    admin: AdminStore = Depends(get_admin_store),
) -> dict[str, Any]:
    return await admin.list_restaurants(search, is_active, offset, limit)


# ---------------------------------------------------------------------------
# 1b. Check slug availability (MUST be before /restaurants/{slug})
# ---------------------------------------------------------------------------

@router.get("/restaurants/check-slug/{slug}")
async def check_slug_availability(
    slug: str,
    _user_id: str = Depends(verify_superadmin),
    admin: AdminStore = Depends(get_admin_store),
) -> dict[str, Any]:
    return {"available": await admin.slug_available(slug.strip().lower())}


# ---------------------------------------------------------------------------
# 2. Get restaurant detail
# ---------------------------------------------------------------------------

@router.get("/restaurants/{slug}")
async def get_restaurant_detail(
    slug: str,
    _user_id: str = Depends(verify_superadmin),
    admin: AdminStore = Depends(get_admin_store),
) -> dict[str, Any]:
    detail = await admin.restaurant_detail(slug)
    if detail is None:
        raise HTTPException(status_code=404, detail="Restaurant not found.")
    return detail


# ---------------------------------------------------------------------------
# 3. Update restaurant
# ---------------------------------------------------------------------------

@router.patch("/restaurants/{slug}")
async def patch_restaurant(
    slug: str,
    body: RestaurantPatchBody,
    _user_id: str = Depends(verify_superadmin),
    admin: AdminStore = Depends(get_admin_store),
) -> dict[str, Any]:
    fields = body.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(status_code=400, detail="No fields to update.")

    try:
        new_slug = await admin.patch_restaurant(slug, fields)
    except RestaurantNotFound:
        raise HTTPException(status_code=404, detail="Restaurant not found.") from None
    except SlugTaken:
        raise HTTPException(status_code=409, detail="Slug already in use.") from None
    except UpdateFailed:
        raise HTTPException(status_code=500, detail="Update failed.") from None

    return {"success": True, "slug": new_slug}


# ---------------------------------------------------------------------------
# 4. Member CRUD
# ---------------------------------------------------------------------------

@router.get("/restaurants/{slug}/members")
async def list_members(
    slug: str,
    _user_id: str = Depends(verify_superadmin),
    admin: AdminStore = Depends(get_admin_store),
) -> dict[str, Any]:
    rid = await _resolve_restaurant_id(admin, slug)
    return {"members": await admin.list_members(rid)}


@router.post("/restaurants/{slug}/members", status_code=201)
async def add_member(
    slug: str,
    body: AddMemberBody,
    _user_id: str = Depends(verify_superadmin),
    admin: AdminStore = Depends(get_admin_store),
) -> dict[str, Any]:
    rid = await _resolve_restaurant_id(admin, slug)

    try:
        target_uid = await admin.find_user_id_by_email(body.email)
    except UserLookupError as exc:
        raise HTTPException(status_code=500, detail="Could not look up user.") from exc

    if target_uid is None:
        raise HTTPException(status_code=404, detail=f"No user found with email: {body.email}")
    if not target_uid:
        raise HTTPException(status_code=404, detail="User has no ID.")

    if not await admin.add_member(rid, target_uid, body.role):
        raise HTTPException(status_code=409, detail="User is already a member of this restaurant.")

    return {
        "success": True,
        "member": {
            "user_id": target_uid,
            "email": body.email,
            "role": body.role,
        },
    }


@router.patch("/restaurants/{slug}/members/{user_id}")
async def update_member_role(
    slug: str,
    user_id: str,
    body: UpdateMemberRoleBody,
    _user_id: str = Depends(verify_superadmin),
    admin: AdminStore = Depends(get_admin_store),
) -> dict[str, Any]:
    rid = await _resolve_restaurant_id(admin, slug)

    if not await admin.update_member_role(rid, user_id, body.role):
        raise HTTPException(status_code=404, detail="Member not found.")

    return {"success": True, "role": body.role}


@router.delete("/restaurants/{slug}/members/{user_id}")
async def remove_member(
    slug: str,
    user_id: str,
    _user_id: str = Depends(verify_superadmin),
    admin: AdminStore = Depends(get_admin_store),
) -> dict[str, Any]:
    rid = await _resolve_restaurant_id(admin, slug)

    if not await admin.remove_member(rid, user_id):
        raise HTTPException(status_code=404, detail="Member not found.")

    return {"success": True}


# ---------------------------------------------------------------------------
# 5. Update subscription
# ---------------------------------------------------------------------------

@router.patch("/restaurants/{slug}/subscription")
async def update_subscription(
    slug: str,
    body: UpdateSubscriptionBody,
    _user_id: str = Depends(verify_superadmin),
    admin: AdminStore = Depends(get_admin_store),
) -> dict[str, Any]:
    rid = await _resolve_restaurant_id(admin, slug)
    current = await admin.billing_row(rid)
    if current.get("payment_provider") == "polar" and current.get("external_subscription_id"):
        raise HTTPException(
            status_code=409,
            detail=(
                "This subscription is billed through Polar and would be overwritten by its next update. "
                "Cancel it, or detach it from Polar first."
            ),
        )
    await admin.set_subscription(rid, body.plan_tier, body.subscription_status)

    return {
        "success": True,
        "subscription": {
            "plan_tier": body.plan_tier,
            "status": body.subscription_status,
        },
    }


class CancelBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    immediate: bool = False


@router.post("/restaurants/{slug}/subscription/cancel")
async def cancel_polar_subscription(
    slug: str,
    body: CancelBody,
    _user_id: str = Depends(verify_superadmin),
    admin: AdminStore = Depends(get_admin_store),
) -> dict[str, Any]:
    """Cancel the Polar subscription: at period end (default) or immediately.

    The plan changes when Polar's webhook arrives. Refunds are issued by hand in the Polar dashboard.
    """
    rid = await _resolve_restaurant_id(admin, slug)
    current = await admin.billing_row(rid)
    ext_id = current.get("external_subscription_id")
    if current.get("payment_provider") != "polar" or not ext_id:
        raise HTTPException(status_code=409, detail="This restaurant has no Polar subscription.")
    try:
        await PolarClient(get_settings()).cancel_subscription(str(ext_id), immediate=body.immediate)
    except PolarError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
    return {"success": True, "immediate": body.immediate}


async def _refund_context(admin: AdminStore, slug: str) -> tuple[PolarClient, dict[str, Any], dict[str, Any], dict[str, Any]]:
    """(client, our row, Polar subscription, latest paid order) for an unused-time refund."""
    rid = await _resolve_restaurant_id(admin, slug)
    row = await admin.billing_row(rid)
    ext_id = row.get("external_subscription_id")
    if row.get("payment_provider") != "polar" or not ext_id:
        raise HTTPException(status_code=409, detail="This restaurant has no Polar subscription.")
    client = PolarClient(get_settings())
    try:
        sub = await client.get_subscription(str(ext_id))
        order = await client.latest_paid_order(str(ext_id))
    except PolarError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
    if not order:
        raise HTTPException(status_code=409, detail="No paid order found for this subscription.")
    return client, row, sub, order


def _suggested_refund(sub: dict[str, Any], order: dict[str, Any]) -> int:
    try:
        start = datetime.fromisoformat(str(sub["current_period_start"]).replace("Z", "+00:00"))
        end = datetime.fromisoformat(str(sub["current_period_end"]).replace("Z", "+00:00"))
    except (KeyError, ValueError):
        return 0
    net = order_net(order)
    # Polar takes refunds as net (pre-tax) cents and adds the matching tax itself.
    return unused_time_refund(net, net - order_refundable(order), start, end, datetime.now(UTC))


@router.get("/restaurants/{slug}/subscription/refund-preview")
async def refund_preview(
    slug: str,
    _user_id: str = Depends(verify_superadmin),
    admin: AdminStore = Depends(get_admin_store),
) -> dict[str, Any]:
    """What cancelling now would give back: the unused part of the latest paid period."""
    _client, _row, sub, order = await _refund_context(admin, slug)
    return {
        "currency": order.get("currency"),
        "paid_total": int(order.get("total_amount") or 0),
        "paid_net": order_net(order),
        "tax_amount": int(order.get("tax_amount") or 0),
        "already_refunded": int(order.get("refunded_amount") or 0),
        "refundable": order_refundable(order),
        "period_start": sub.get("current_period_start"),
        "period_end": sub.get("current_period_end"),
        "suggested_amount": _suggested_refund(sub, order),
    }


class CancelAndRefundBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: int = Field(gt=0, description="Cents to refund; at most what is still refundable on the order.")


@router.post("/restaurants/{slug}/subscription/cancel-and-refund")
async def cancel_and_refund(
    slug: str,
    body: CancelAndRefundBody,
    _user_id: str = Depends(verify_superadmin),
    admin: AdminStore = Depends(get_admin_store),
) -> dict[str, Any]:
    """Cancel immediately, then refund `amount` of the latest paid order.

    The subscription is cancelled first: a failed refund can be redone in the Polar dashboard, whereas money
    already returned cannot be taken back.
    """
    client, row, sub, order = await _refund_context(admin, slug)
    refundable = order_refundable(order)
    if body.amount > refundable:
        raise HTTPException(status_code=422, detail=f"At most {refundable} can still be refunded on this order.")
    already_ended = sub.get("status") in ("canceled", "revoked") or bool(sub.get("ended_at"))
    if not already_ended:
        try:
            await client.cancel_subscription(str(row["external_subscription_id"]), immediate=True)
        except PolarError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from None
    try:
        refund = await client.create_refund(
            order_id=str(order["id"]), amount_cents=body.amount, comment="Cancelled by superadmin: unused time"
        )
    except PolarError as exc:
        reason = f" Polar said: {exc.detail}" if exc.detail else ""
        raise HTTPException(
            status_code=502,
            detail=f"The subscription was cancelled, but the refund failed. Refund it from the Polar dashboard.{reason}",
        ) from None
    return {"success": True, "refund_status": refund.get("status"), "amount": body.amount}


@router.post("/restaurants/{slug}/subscription/detach")
async def detach_polar_subscription(
    slug: str,
    _user_id: str = Depends(verify_superadmin),
    admin: AdminStore = Depends(get_admin_store),
) -> dict[str, Any]:
    """Make the plan manual again. Does NOT cancel the subscription in Polar."""
    rid = await _resolve_restaurant_id(admin, slug)
    current = await admin.billing_row(rid)
    if current.get("payment_provider") != "polar":
        raise HTTPException(status_code=409, detail="This subscription is not managed by Polar.")
    await admin.detach_provider(str(current["id"]))
    return {"success": True}


# ---------------------------------------------------------------------------
# 6. Image upload (superadmin)
# ---------------------------------------------------------------------------

@router.post("/upload-image")
async def superadmin_upload_image(
    file: UploadFile = File(...),
    _user_id: str = Depends(verify_superadmin),
) -> dict[str, str]:
    content_type = (file.content_type or "").lower()
    if not content_type.startswith("image/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must be an image.",
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="The image must be up to 10MB.",
        )

    public_url = await asyncio.to_thread(
        cloudinary_upload,
        raw_bytes,
        folder=onboarding_folder(),
        content_type=file.content_type or "image/jpeg",
    )
    return {"public_url": public_url}


# ---------------------------------------------------------------------------
# 7. Onboard restaurant (full wizard payload)
# ---------------------------------------------------------------------------

class OnboardingItemImage(BaseModel):
    key: str
    url: str


class OnboardingPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    restaurant_name: str
    restaurant_slug: str
    categories: list[ParsedCategory] = Field(default_factory=list)
    currency: str = "ILS"
    default_locale: str = "he"
    banner_image_url: str | None = None
    qr_logo_url: str | None = None
    item_images: dict[str, str] = Field(default_factory=dict)
    owner_email: str | None = None
    plan_tier: str = "free"

    @field_validator("restaurant_slug", mode="before")
    @classmethod
    def normalize_slug(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().lower().replace(" ", "-")
        return value

    @field_validator("plan_tier")
    @classmethod
    def validate_tier(cls, value: str) -> str:
        v = value.strip().lower()
        if v not in _VALID_PLAN_TIERS:
            raise ValueError(f"plan_tier must be one of: {', '.join(sorted(_VALID_PLAN_TIERS))}")
        return v


@router.post("/restaurants/onboard")
async def onboard_restaurant(
    payload: OnboardingPayload,
    _user_id: str = Depends(verify_superadmin),
    admin: AdminStore = Depends(get_admin_store),
) -> dict[str, Any]:
    if not payload.restaurant_name.strip():
        raise HTTPException(status_code=400, detail="restaurant_name is required.")
    if not payload.restaurant_slug:
        raise HTTPException(status_code=400, detail="restaurant_slug is required.")

    try:
        return await admin.onboard(payload.model_dump())
    except SlugTaken:
        raise HTTPException(
            status_code=409, detail=f"Slug already exists: {payload.restaurant_slug}"
        ) from None
    except OnboardFailed as exc:
        raise HTTPException(status_code=500, detail=exc.message) from exc
