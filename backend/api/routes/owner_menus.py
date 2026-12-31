"""Owner API for managing a restaurant's menus (decision 16: multi-menu and schedules).

Listing is open to every plan (the UI shows a locked "Add menu" button when the plan has no
`multi_menu` feature); creating, duplicating, reordering, kinds, schedules and the default
menu are Pro-and-up features. Renaming and showing/hiding the one menu of a smaller plan
stay free.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from supabase import Client

from api.dependencies import (
    FeatureAccessChecker,
    RestaurantAccessContext,
    get_menus,
    get_supabase_client,
    verify_restaurant_access,
)
from core.locales import SUPPORTED_LOCALES
from api.edit_events import report_menu_edit
from core.features import DEFAULT_PLAN_TIER, effective_limit, plan_meets_feature
from db.stores.menus import MenuError, MenuStore
from db.stores.plan_limits import PlanLimitsStore

router = APIRouter(tags=["owner-menus"], dependencies=[Depends(report_menu_edit)])

_ERROR_STATUS: dict[str, int] = {
    "menu_not_found": status.HTTP_404_NOT_FOUND,
    "menu_limit": status.HTTP_403_FORBIDDEN,
    "slug_taken": status.HTTP_409_CONFLICT,
    "menu_has_orders": status.HTTP_409_CONFLICT,
    "default_menu_rules": status.HTTP_409_CONFLICT,
    "invalid_default": status.HTTP_409_CONFLICT,
}


def _fail(exc: MenuError) -> HTTPException:
    return HTTPException(
        status_code=_ERROR_STATUS.get(exc.code, status.HTTP_400_BAD_REQUEST),
        detail={"code": exc.code, "message": str(exc)},
    )


def get_plan_limits(client: Client = Depends(get_supabase_client)) -> PlanLimitsStore:
    return PlanLimitsStore(client)


async def _max_menus(access: RestaurantAccessContext, limits: PlanLimitsStore) -> int:
    if access.get("role") == "superadmin":
        tier = "enterprise"
    else:
        tier = str(access.get("plan_tier") or DEFAULT_PLAN_TIER)
    return effective_limit(tier, "max_menus", await limits.overrides())


def _locked(access: RestaurantAccessContext) -> bool:
    return access.get("role") != "superadmin" and not plan_meets_feature(
        str(access.get("plan_tier") or DEFAULT_PLAN_TIER), "multi_menu"
    )


class MenuNames(BaseModel):
    model_config = ConfigDict(extra="ignore")

    translations: dict[str, str] = Field(default_factory=dict)

    @field_validator("translations")
    @classmethod
    def only_known_locales(cls, value: dict[str, str]) -> dict[str, str]:
        clean: dict[str, str] = {}
        for code, name in value.items():
            low = str(code).strip().lower()
            if low not in SUPPORTED_LOCALES:
                raise ValueError("translations keys must be supported language codes.")
            if str(name or "").strip():
                clean[low] = str(name).strip()
        return clean


class MenuCreatePayload(MenuNames):
    kind: Literal["rotation", "parallel"] = "rotation"
    schedule: dict[str, Any] | None = None
    is_active: bool = True


class MenuDuplicatePayload(MenuNames):
    pass


class MenuPatchPayload(MenuNames):
    is_active: bool | None = None
    kind: Literal["rotation", "parallel"] | None = None
    schedule: dict[str, Any] | None = None  # send null to clear
    sort_order: int | None = Field(default=None, ge=0, le=1000)


class MenuReorderPayload(BaseModel):
    menu_slugs: list[str] = Field(..., min_length=1)


@router.get("/{restaurant_slug}/menus")
async def list_menus(
    restaurant_slug: str,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    menus: MenuStore = Depends(get_menus),
    limits: PlanLimitsStore = Depends(get_plan_limits),
) -> dict[str, object]:
    rows = await menus.list_menus(access["restaurant_id"])
    max_menus = await _max_menus(access, limits)
    default_locale, locales = await menus.get_languages(access["restaurant_id"])
    return {
        "default_locale": default_locale,
        "supported_locales": locales,
        "restaurant_id": access["restaurant_id"],
        "menus": rows,
        "multi_menu": not _locked(access),
        "max_menus": max_menus,
        "can_add": not _locked(access) and len(rows) < max_menus,
        "timezone": await menus.get_timezone(access["restaurant_id"]),
    }


@router.post("/{restaurant_slug}/menus", status_code=status.HTTP_201_CREATED)
async def create_menu(
    restaurant_slug: str,
    payload: MenuCreatePayload,
    access: RestaurantAccessContext = Depends(FeatureAccessChecker("multi_menu")),
    menus: MenuStore = Depends(get_menus),
    limits: PlanLimitsStore = Depends(get_plan_limits),
) -> dict[str, object]:
    try:
        created = await menus.create(
            access["restaurant_id"],
            {
                "names": payload.translations,
                "kind": payload.kind,
                "schedule": payload.schedule,
                "is_active": payload.is_active,
            },
            await _max_menus(access, limits),
        )
    except MenuError as exc:
        raise _fail(exc) from exc
    return {"success": True, "menu": created}


@router.put("/{restaurant_slug}/menus/reorder")
async def reorder_menus(
    restaurant_slug: str,
    payload: MenuReorderPayload,
    access: RestaurantAccessContext = Depends(FeatureAccessChecker("multi_menu")),
    menus: MenuStore = Depends(get_menus),
) -> dict[str, object]:
    if not await menus.reorder(access["restaurant_id"], payload.menu_slugs):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "invalid_order", "message": "Send every menu slug exactly once."},
        )
    return {"success": True}


@router.patch("/{restaurant_slug}/menus/{menu_slug}")
async def patch_menu_settings(
    restaurant_slug: str,
    menu_slug: str,
    payload: MenuPatchPayload,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    menus: MenuStore = Depends(get_menus),
) -> dict[str, object]:
    sent = payload.model_fields_set
    fields: dict[str, Any] = {}
    if payload.translations:
        fields["names"] = payload.translations
    if "is_active" in sent and payload.is_active is not None:
        fields["is_active"] = payload.is_active
    gated = {
        k: getattr(payload, k)
        for k in ("kind", "schedule", "sort_order")
        if k in sent and not (k != "schedule" and getattr(payload, k) is None)
    }
    if gated and _locked(access):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Upgrade your plan to access: multi_menu",
        )
    fields.update(gated)
    if not fields:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No fields to update.")
    try:
        updated = await menus.update(access["restaurant_id"], menu_slug, fields)
    except MenuError as exc:
        raise _fail(exc) from exc
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Menu not found.")
    return {"success": True, "menu": updated}


@router.post("/{restaurant_slug}/menus/{menu_slug}/default")
async def make_default_menu(
    restaurant_slug: str,
    menu_slug: str,
    access: RestaurantAccessContext = Depends(FeatureAccessChecker("multi_menu")),
    menus: MenuStore = Depends(get_menus),
) -> dict[str, object]:
    try:
        updated = await menus.set_default(access["restaurant_id"], menu_slug)
    except MenuError as exc:
        raise _fail(exc) from exc
    return {"success": True, "menu": updated}


@router.post("/{restaurant_slug}/menus/{menu_slug}/duplicate", status_code=status.HTTP_201_CREATED)
async def duplicate_menu(
    restaurant_slug: str,
    menu_slug: str,
    payload: MenuDuplicatePayload,
    access: RestaurantAccessContext = Depends(FeatureAccessChecker("multi_menu")),
    menus: MenuStore = Depends(get_menus),
    limits: PlanLimitsStore = Depends(get_plan_limits),
) -> dict[str, object]:
    try:
        created = await menus.duplicate(
            access["restaurant_id"],
            menu_slug,
            {"names": payload.translations},
            await _max_menus(access, limits),
        )
    except MenuError as exc:
        raise _fail(exc) from exc
    return {"success": True, "menu": created}


@router.delete("/{restaurant_slug}/menus/{menu_slug}")
async def delete_menu(
    restaurant_slug: str,
    menu_slug: str,
    access: RestaurantAccessContext = Depends(FeatureAccessChecker("multi_menu")),
    menus: MenuStore = Depends(get_menus),
) -> dict[str, object]:
    try:
        deleted = await menus.delete(access["restaurant_id"], menu_slug)
    except MenuError as exc:
        raise _fail(exc) from exc
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Menu not found.")
    return {"success": True}
