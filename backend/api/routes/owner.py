import asyncio
import logging
from datetime import timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from core.dietary_icons import normalize_dietary_icons
from supabase import Client
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from api.dependencies import (
    RestaurantAccessContext,
    get_accounts,
    get_current_user,
    get_db,
    get_menus,
    get_supabase_client,
    verify_restaurant_access,
)
from api.edit_events import report_menu_edit
from db.repository import MenuRepository
from db.stores.accounts import AccountStore
from db.stores.menus import MenuStore
from db.stores.onboarding import OnboardingStore
from db.stores.plan_limits import PlanLimitsStore
from core.currencies import normalize_currency
from core.locales import (
    SUPPORTED_LOCALES,
    LanguageLimitError,
    clean_locale_list,
)
from core.features import (
    DEFAULT_PLAN_TIER,
    MAX_UPLOAD_BYTES,
    RESTAURANT_UPLOADS_PER_DAY,
    can_auto_translate,
    effective_limit,
)
from core.locks import keyed_lock
from core.social_links import SOCIAL_PLATFORMS, SocialLinksValidationError
from core.exceptions import MenuNotFoundError
from core.menu_schedule import ScheduleError, validate_timezone
from models.schemas import (
    CategoryCreateRequest,
    CategoryPatchRequest,
    ItemReorderRequest,
    MAX_ITEM_SIZES,
    MenuItemCreateRequest,
    MenuPayload,
    MenuUpdateRequest,
    ModifierGroupLibraryResponse,
    ModifierOptionResponse,
    SourceCategory,
    SizePayload,
    SourceItem,
    SourceMenu,
    check_sizes,
)
from services import analytics

logger = logging.getLogger(__name__)
from services.ai_service import translate_menu_item_fields, translate_source_menu
from services.translation_quota import (
    TranslationLimitError,
    reserve_translation_units,
    restaurant_kind,
)
from services.image_service import (
    delete_image as cloudinary_delete,
    restaurant_folder,
    upload_image as cloudinary_upload,
    url_in_restaurant_scope,
)


router = APIRouter(tags=["owner"], dependencies=[Depends(report_menu_edit)])


def get_plan_limits(client: Client = Depends(get_supabase_client)) -> PlanLimitsStore:
    return PlanLimitsStore(client)


async def _enforce_plan_limit(
    access: RestaurantAccessContext, limits: PlanLimitsStore, kind: str
) -> None:
    """403 when adding one more `kind` ("items" or "categories") would exceed the plan limit.
    Superadmins are exempt."""
    if access.get("role") == "superadmin":
        return
    key = f"max_{kind}"
    limit = effective_limit(str(access.get("plan_tier") or DEFAULT_PLAN_TIER), key, await limits.overrides())
    count = await (limits.count_items if kind == "items" else limits.count_categories)(access["restaurant_id"])
    if count >= limit:
        analytics.capture(access["user_id"], "limit_hit", {"limit": f"{kind}_limit"})
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Plan limit reached: up to {limit} {kind} on your plan. Upgrade to add more.",
        )

_ALLOWED_UPSELL_LOCALES = SUPPORTED_LOCALES


class MenuItemPatchPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    is_available: bool | None = None
    is_visible: bool | None = None
    name: str | None = None
    description: str | None = None
    base_price: float | None = Field(default=None, ge=0)
    image_url: str | None = None
    translations: dict[str, Any] | None = None
    dietary_icons: list[str] | None = None
    sizes: list[SizePayload] | None = None

    _sizes = field_validator("sizes")(check_sizes)

    @field_validator("dietary_icons")
    @classmethod
    def validate_dietary_icons(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return normalize_dietary_icons(value)

    @field_validator("name", "description", mode="before")
    @classmethod
    def strip_optional_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


class TranslateMenuItemRequest(BaseModel):
    name: str
    description: str = ""
    target_locale: str
    sizes: list[str] = Field(default_factory=list, max_length=MAX_ITEM_SIZES)

    @field_validator("name", "description", mode="before")
    @classmethod
    def strip_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("target_locale")
    @classmethod
    def normalize_target_locale(cls, value: str) -> str:
        low = value.strip().lower()
        if low not in _ALLOWED_UPSELL_LOCALES:
            raise ValueError("target_locale is not a supported language.")
        return low


class UpsellRulePatchPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    message: str
    locale: str

    @field_validator("message", mode="before")
    @classmethod
    def strip_message(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("locale")
    @classmethod
    def normalize_locale(cls, value: str) -> str:
        low = value.strip().lower()
        if low not in _ALLOWED_UPSELL_LOCALES:
            raise ValueError("locale is not a supported language.")
        return low


class UpsellRuleCreatePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    offer_item_id: str
    discount_price: float = Field(..., ge=0)
    custom_message: str | None = None

    @field_validator("custom_message", mode="before")
    @classmethod
    def strip_optional_message(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            return value.strip()
        return value


class ModifierOptionInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str | None = None
    name: str
    translations: dict[str, Any] | None = None
    price_delta: float = 0
    is_default: bool = False
    is_available: bool = True

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


class ModifierGroupCreatePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    translations: dict[str, Any] | None = None
    selection_mode: str = "single"
    min_select: int = Field(0, ge=0)
    max_select: int = Field(1, ge=0)
    options: list[ModifierOptionInput] = Field(..., min_length=1)
    attach_to_item_id: str

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("selection_mode")
    @classmethod
    def normalize_selection_mode(cls, value: str) -> str:
        low = value.strip().lower()
        if low not in ("single", "multi"):
            raise ValueError("selection_mode must be 'single' or 'multi'.")
        return low


class ModifierGroupUpdatePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str
    translations: dict[str, Any] | None = None
    selection_mode: str = "single"
    min_select: int = Field(0, ge=0)
    max_select: int = Field(1, ge=0)
    options: list[ModifierOptionInput] = Field(..., min_length=1)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("selection_mode")
    @classmethod
    def normalize_selection_mode(cls, value: str) -> str:
        low = value.strip().lower()
        if low not in ("single", "multi"):
            raise ValueError("selection_mode must be 'single' or 'multi'.")
        return low


class DeleteImagePayload(BaseModel):
    file_url: str

    @field_validator("file_url")
    @classmethod
    def normalize_file_url(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("file_url is required.")
        return trimmed

    model_config = ConfigDict(extra="ignore")


_ALLOWED_RESTAURANT_LOCALES = SUPPORTED_LOCALES


class RestaurantPatchPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    banner_url: str | None = None
    qr_logo_url: str | None = None
    social_links: dict[str, str | None] | None = None
    default_locale: str | None = None
    supported_locales: list[str] | None = None
    currency: str | None = None
    timezone: str | None = None  # IANA name, e.g. "Asia/Jerusalem"; null resets to the default

    @field_validator("timezone")
    @classmethod
    def validate_timezone_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            return validate_timezone(value)
        except ScheduleError as exc:
            raise ValueError(str(exc)) from exc

    @field_validator("default_locale")
    @classmethod
    def validate_default_locale(cls, value: str | None) -> str | None:
        if value is None:
            return None
        low = value.strip().lower()
        if low not in _ALLOWED_RESTAURANT_LOCALES:
            raise ValueError("default_locale is not a supported language.")
        return low

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        code = normalize_currency(value)
        if code is None:
            raise ValueError("currency is not a supported currency.")
        return code

    @field_validator("supported_locales")
    @classmethod
    def validate_supported_locales(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned = clean_locale_list(value)
        if not cleaned or len(cleaned) != len({str(v).strip().lower() for v in value}):
            raise ValueError("supported_locales must be a non-empty list of supported languages.")
        return cleaned

    @field_validator("banner_url", "qr_logo_url", mode="before")
    @classmethod
    def normalize_nullable_url(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            trimmed = value.strip()
            return trimmed or None
        return value

    @field_validator("social_links")
    @classmethod
    def validate_social_link_keys(
        cls,
        value: dict[str, str | None] | None,
    ) -> dict[str, str | None] | None:
        if value is None:
            return None
        for key in value:
            platform = str(key or "").strip().lower()
            if platform not in SOCIAL_PLATFORMS:
                raise ValueError(f"Unknown social platform: {platform}")
        return value


class CategoryReorderPayload(BaseModel):
    category_ids: list[str] = Field(default_factory=list, min_length=1)

    @field_validator("category_ids")
    @classmethod
    def validate_category_ids(cls, value: list[str]) -> list[str]:
        normalized = [str(item or "").strip() for item in value]
        if any(not item for item in normalized):
            raise ValueError("category_ids must contain non-empty ids.")
        if len(normalized) != len(set(normalized)):
            raise ValueError("category_ids must not contain duplicates.")
        return normalized



@router.get("/ping")
async def ping_owner(_user_id: str = Depends(get_current_user)) -> dict[str, str]:
    return {"status": "ok", "scope": "owner"}


@router.get("/{restaurant_slug}/menu", response_model=MenuPayload)
async def get_owner_menu(
    restaurant_slug: str,
    menu: str | None = Query(default=None, description="Menu slug; omit for the default menu."),
    _access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
) -> MenuPayload:
    """Full multilingual menu tree for owner admin / editors (never schedule-dependent)."""
    menu = await db.get_fat_menu_by_slug(restaurant_slug, menu)
    if menu is None:
        code = await db.diagnose_menu_not_found_reason(restaurant_slug)
        raise MenuNotFoundError(code=code)
    return menu


@router.patch("/{restaurant_slug}/menu")
async def patch_menu(
    restaurant_slug: str,
    payload: MenuUpdateRequest,
    menu: str | None = Query(default=None, description="Menu slug; omit for the default menu."),
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    menus: MenuStore = Depends(get_menus),
) -> dict[str, object]:
    row = await menus.update(access["restaurant_id"], menu or "", {"names": payload.names()})
    updated = (
        {k: row[k] for k in ("id", "name", "slug", "last_updated", "translations")}
        if row
        else None
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Menu not found.",
        )

    return {"success": True, "menu": updated}


@router.get("/me/restaurants")
async def list_my_restaurants(
    current_slug: str | None = Query(default=None),
    user_id: str = Depends(get_current_user),
    accounts: AccountStore = Depends(get_accounts),
    db: MenuRepository = Depends(get_db),
    limits: PlanLimitsStore = Depends(get_plan_limits),
) -> dict[str, object]:
    is_superadmin = await accounts.profile_role(user_id) == "superadmin"

    restaurants = await db.list_restaurants_for_user(
        user_id,
        is_superadmin,
        current_slug=current_slug,
        limit_overrides=await limits.overrides(),
    )
    return {"restaurants": restaurants}


@router.post("/{restaurant_slug}/categories")
async def create_category(
    restaurant_slug: str,
    payload: CategoryCreateRequest,
    menu: str | None = Query(default=None, description="Menu slug; omit for the default menu."),
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
    limits: PlanLimitsStore = Depends(get_plan_limits),
) -> dict[str, object]:
    await _enforce_plan_limit(access, limits, "categories")
    created = await db.create_category(
        access["restaurant_id"],
        {**payload.model_dump(), "menu_slug": menu},
    )
    if created is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not create category.",
        )

    return {"success": True, "category": created}


@router.patch("/{restaurant_slug}/categories/{category_id}")
async def patch_category(
    restaurant_slug: str,
    category_id: str,
    payload: CategoryPatchRequest,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
) -> dict[str, object]:
    updated = await db.update_category(
        category_id,
        access["restaurant_id"],
        locale=payload.locale,
        name=payload.name,
        header_color=payload.header_color,
        update_header_color="header_color" in payload.model_fields_set,
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found.",
        )

    return {"success": True, "category": updated}


@router.put("/{restaurant_slug}/categories/reorder")
async def reorder_categories(
    restaurant_slug: str,
    payload: CategoryReorderPayload,
    menu: str | None = Query(default=None, description="Menu slug; omit for the default menu."),
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
) -> dict[str, object]:
    ok = await db.update_categories_order(
        access["restaurant_id"],
        payload.category_ids,
        menu,
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not reorder categories. Check category ids.",
        )
    return {"success": True}


@router.delete("/{restaurant_slug}/categories/{category_id}")
async def delete_category_route(
    restaurant_slug: str,
    category_id: str,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
) -> dict[str, object]:
    deleted = await db.delete_category(category_id, access["restaurant_id"])
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found.",
        )

    return {"success": True, "deleted_id": category_id}


@router.patch("/{restaurant_slug}/categories/{category_id}/items/reorder")
async def reorder_category_items(
    restaurant_slug: str,
    category_id: str,
    payload: ItemReorderRequest,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
) -> dict[str, object]:
    body = [row.model_dump() for row in payload.items]
    ok = await db.bulk_update_item_orders(category_id, access["restaurant_id"], body)
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not reorder items. Check category and item ids.",
        )

    return {"success": True}


@router.post("/{restaurant_slug}/categories/{category_id}/items")
async def create_menu_item(
    restaurant_slug: str,
    category_id: str,
    payload: MenuItemCreateRequest,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
    limits: PlanLimitsStore = Depends(get_plan_limits),
) -> dict[str, object]:
    await _enforce_plan_limit(access, limits, "items")
    created = await db.create_menu_item(
        category_id,
        payload.model_dump(exclude_none=True),
        access["restaurant_id"],
    )

    if created is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found.",
        )

    return {"success": True, "item": created}


@router.patch("/{restaurant_slug}/items/{item_id}")
async def patch_menu_item(
    restaurant_slug: str,
    item_id: str,
    payload: MenuItemPatchPayload,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
) -> dict[str, object]:
    patch = payload.model_dump(exclude_none=True)
    if not patch:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields to update.",
        )

    updated_item = await db.update_menu_item(item_id, patch, access["restaurant_id"])

    if updated_item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Menu item not found.",
        )
    return {"success": True, "item": updated_item}


async def _require_auto_translate(access: RestaurantAccessContext) -> None:
    """Automatic translation is a Pro-and-up feature (the superadmin is exempt)."""
    if access.get("role") == "superadmin":
        return
    if not can_auto_translate(str(access.get("plan_tier") or DEFAULT_PLAN_TIER)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Automatic translation is available on the Pro plan and up.",
        )


async def _reserve_translation(
    access: RestaurantAccessContext, limits: PlanLimitsStore, *, units: int
) -> list[Any]:
    """Count `units` against the restaurant's daily translation cap (429 when it would be exceeded)."""
    try:
        ids, _cap = await reserve_translation_units(
            limits,
            kind=restaurant_kind(access["restaurant_id"]),
            units=units,
            plan_tier=str(access.get("plan_tier") or DEFAULT_PLAN_TIER),
            user_id=access.get("user_id"),
        )
    except TranslationLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Daily translation limit reached ({exc.limit} texts per day). Try again tomorrow.",
        ) from exc
    return ids


class TranslateMissingRequest(BaseModel):
    target_locale: str
    categories: list[dict[str, str]] = Field(default_factory=list)
    items: list[dict[str, str]] = Field(default_factory=list)


_TRANSLATE_MISSING_MAX = 300
_TRANSLATE_CHUNK = 40


@router.post("/{restaurant_slug}/translate-missing")
async def translate_missing(
    restaurant_slug: str,
    payload: TranslateMissingRequest,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    accounts: AccountStore = Depends(get_accounts),
    limits: PlanLimitsStore = Depends(get_plan_limits),
) -> dict[str, Any]:
    """Translate category and dish texts (sent as {id, name[, description]}) into one language.

    Nothing is written here: the owner app saves the results through the normal edit endpoints."""
    await _require_auto_translate(access)
    target = payload.target_locale.strip().lower()
    default_locale = await accounts.default_locale(access["restaurant_id"])
    if target not in SUPPORTED_LOCALES or target == default_locale:
        raise HTTPException(status_code=400, detail="Unsupported target language.")
    categories = [c for c in payload.categories if str(c.get("id") or "") and str(c.get("name") or "").strip()]
    items = [i for i in payload.items if str(i.get("id") or "") and str(i.get("name") or "").strip()]
    total = len(categories) + len(items)
    if total == 0:
        return {"categories": [], "items": []}
    if total > _TRANSLATE_MISSING_MAX:
        raise HTTPException(status_code=400, detail=f"Translate up to {_TRANSLATE_MISSING_MAX} texts at a time.")

    reserved = await _reserve_translation(access, limits, units=total)
    entries: list[tuple[str, dict[str, str]]] = [("category", c) for c in categories] + [("item", i) for i in items]
    out_categories: list[dict[str, str]] = []
    out_items: list[dict[str, str]] = []
    try:
        for start in range(0, len(entries), _TRANSLATE_CHUNK):
            chunk = entries[start : start + _TRANSLATE_CHUNK]
            menu = SourceMenu(
                categories=[
                    SourceCategory(
                        name="Menu",
                        items=[
                            SourceItem(
                                name=str(e.get("name") or "").strip(),
                                description=(str(e.get("description") or "").strip() or None),
                                base_price=0,
                                sizes=[str(s).strip() for s in e.get("sizes") or []],
                            )
                            for _kind, e in chunk
                        ],
                    )
                ]
            )
            translated = await translate_source_menu(menu, default_locale, target)
            result_items = translated.categories[0].items if len(translated.categories) == 1 else []
            if len(result_items) != len(chunk):
                raise RuntimeError("Translation returned an unexpected shape.")
            for (kind, entry), res in zip(chunk, result_items, strict=True):
                row: dict[str, Any] = {
                    "id": str(entry["id"]),
                    "name": res.name.strip(),
                    "description": (res.description or "").strip(),
                }
                if entry.get("sizes") and len(res.sizes) == len(entry["sizes"]):
                    row["sizes"] = [s.strip() for s in res.sizes]
                (out_categories if kind == "category" else out_items).append(row)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Bulk translation failed for %s", restaurant_slug)
        await limits.refund_translation_units(reserved)
        raise HTTPException(status_code=502, detail="Translation failed, please try again.") from exc
    return {"categories": out_categories, "items": out_items}


@router.post("/{restaurant_slug}/translate")
async def translate_menu_item(
    restaurant_slug: str,
    payload: TranslateMenuItemRequest,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    accounts: AccountStore = Depends(get_accounts),
    limits: PlanLimitsStore = Depends(get_plan_limits),
) -> dict[str, Any]:
    await _require_auto_translate(access)
    default_locale = await accounts.default_locale(access["restaurant_id"])
    if payload.target_locale == default_locale:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Target locale must differ from the restaurant default locale.",
        )

    if not payload.name.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Source name is required for translation.",
        )

    reserved = await _reserve_translation(access, limits, units=1)
    try:
        result = await translate_menu_item_fields(
            name=payload.name,
            description=payload.description,
            target_locale=payload.target_locale,
            **({"sizes": payload.sizes} if payload.sizes else {}),
        )
    except RuntimeError as exc:
        await limits.refund_translation_units(reserved)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except Exception:
        await limits.refund_translation_units(reserved)
        raise

    out: dict[str, Any] = {
        "name": result.name.strip(),
        "description": result.description.strip(),
    }
    if payload.sizes and len(result.sizes) == len(payload.sizes):
        out["sizes"] = [s.strip() for s in result.sizes]
    return out


@router.patch("/{restaurant_slug}/restaurant")
async def patch_restaurant(
    restaurant_slug: str,
    payload: RestaurantPatchPayload,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
    limits: PlanLimitsStore = Depends(get_plan_limits),
) -> dict[str, object]:
    patch_fields = payload.model_dump(exclude_unset=True)
    if not patch_fields:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields to update.",
        )

    banner_url = patch_fields.get("banner_url", ...)
    qr_logo_url = patch_fields.get("qr_logo_url", ...)
    social_links = patch_fields.get("social_links", ...)
    default_locale = patch_fields.get("default_locale", ...)
    timezone = patch_fields.get("timezone", ...)
    supported_locales = patch_fields.get("supported_locales", ...)
    currency = patch_fields.get("currency", ...)
    max_languages = (
        None
        if access.get("role") == "superadmin"
        else effective_limit(
            str(access.get("plan_tier") or DEFAULT_PLAN_TIER), "max_languages", await limits.overrides()
        )
    )
    try:
        updated = await db.patch_restaurant_settings(
            access["restaurant_id"],
            banner_url=banner_url,
            qr_logo_url=qr_logo_url,
            social_links=social_links,
            default_locale=default_locale,
            timezone=timezone,
            supported_locales=supported_locales,
            max_languages=max_languages,
            currency=currency,
        )
    except LanguageLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "languages_limit", "message": str(exc), "limit": exc.limit},
        ) from exc
    except SocialLinksValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found.",
        )
    return {"success": True, "restaurant": updated}


async def _count_upload(
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    client: Client = Depends(get_supabase_client),
) -> RestaurantAccessContext:
    """Daily cap on a restaurant's image uploads (they are stored, and storage costs money)."""
    usage = OnboardingStore(client)
    kind = f"upload:{access['restaurant_id']}"
    async with keyed_lock(kind):
        if await usage.usage_count(kind, within=timedelta(days=1)) >= RESTAURANT_UPLOADS_PER_DAY:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="You reached today's image upload limit.",
            )
        await usage.record_usage(kind, access.get("user_id"), None)
    return access


@router.post("/{restaurant_slug}/upload-image")
async def upload_image(
    restaurant_slug: str,
    file: UploadFile = File(...),
    _access: RestaurantAccessContext = Depends(_count_upload),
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
        folder=restaurant_folder(restaurant_slug),
        content_type=file.content_type or "image/jpeg",
    )
    return {"public_url": public_url}


@router.post("/{restaurant_slug}/delete-image")
async def delete_image(
    restaurant_slug: str,
    payload: DeleteImagePayload,
    _access: RestaurantAccessContext = Depends(verify_restaurant_access),
) -> dict[str, object]:
    # Require the slug folder as a full path segment under an allowed root (a plain
    # substring check let other tenants' folders such as "xsmartmenu/<slug>/" match).
    if not url_in_restaurant_scope(payload.file_url, restaurant_slug):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot delete images outside this restaurant scope.",
        )

    deleted = cloudinary_delete(payload.file_url)
    return {"success": deleted}


@router.delete("/{restaurant_slug}/items/{item_id}")
async def delete_menu_item(
    restaurant_slug: str,
    item_id: str,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
) -> dict[str, object]:
    deleted = await db.delete_menu_item(item_id, access["restaurant_id"])

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Menu item not found.",
        )

    return {"success": True, "deleted_id": item_id}


@router.patch("/{restaurant_slug}/upsells/{rule_id}")
async def patch_upsell_rule(
    restaurant_slug: str,
    rule_id: str,
    payload: UpsellRulePatchPayload,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
) -> dict[str, object]:
    updated = await db.patch_upsell_rule_message(
        rule_id,
        access["restaurant_id"],
        payload.locale,
        payload.message,
    )
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Upsell rule not found.",
        )

    return {"success": True, "id": rule_id}


@router.post("/{restaurant_slug}/items/{item_id}/upsells")
async def create_item_upsell_rule(
    restaurant_slug: str,
    item_id: str,
    payload: UpsellRuleCreatePayload,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
) -> dict[str, object]:
    body = payload.model_dump(exclude_none=True)
    new_id = await db.create_upsell_rule(item_id, access["restaurant_id"], body)
    if new_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not create upsell rule. Check trigger and offer items.",
        )

    return {"success": True, "id": new_id}


@router.delete("/{restaurant_slug}/upsells/{rule_id}")
async def delete_upsell_rule_route(
    restaurant_slug: str,
    rule_id: str,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
) -> dict[str, object]:
    deleted = await db.delete_upsell_rule(rule_id, access["restaurant_id"])
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Upsell rule not found.",
        )

    return {"success": True, "deleted_id": rule_id}


def _library_group_from_row(row: dict[str, Any]) -> ModifierGroupLibraryResponse:
    options = [
        ModifierOptionResponse(
            id=str(opt.get("id") or ""),
            name=str(opt.get("name") or ""),
            price_delta=float(opt.get("price_delta") or 0),
            is_default=bool(opt.get("is_default", False)),
            is_available=bool(opt.get("is_available", True)),
            sort_order=int(opt.get("sort_order") or 0),
            translations=opt.get("translations"),
        )
        for opt in row.get("options") or []
        if opt.get("id")
    ]
    return ModifierGroupLibraryResponse(
        id=str(row.get("id") or ""),
        name=str(row.get("name") or ""),
        selection_mode=str(row.get("selection_mode") or "single"),
        min_select=int(row.get("min_select") or 0),
        max_select=int(row.get("max_select") or 1),
        sort_order=int(row.get("sort_order") or 0),
        translations=row.get("translations"),
        options=options,
        attached_item_count=int(row.get("attached_item_count") or 0),
    )


@router.get("/{restaurant_slug}/modifier-groups")
async def list_modifier_groups_route(
    restaurant_slug: str,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
) -> dict[str, object]:
    rows = await db.list_modifier_groups(access["restaurant_id"])
    groups = [_library_group_from_row(row) for row in rows]
    return {"groups": groups}


@router.post("/{restaurant_slug}/modifier-groups")
async def create_modifier_group_route(
    restaurant_slug: str,
    payload: ModifierGroupCreatePayload,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
) -> dict[str, object]:
    body = payload.model_dump()
    body["options"] = [opt.model_dump(exclude_none=True) for opt in payload.options]
    group_id = await db.create_modifier_group_atomic(
        access["restaurant_id"],
        payload.attach_to_item_id,
        body,
    )
    if group_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not create modifier group. Check item, options, and migration.",
        )
    return {"success": True, "group_id": group_id}


@router.patch("/{restaurant_slug}/modifier-groups/{group_id}")
async def update_modifier_group_route(
    restaurant_slug: str,
    group_id: str,
    payload: ModifierGroupUpdatePayload,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
) -> dict[str, object]:
    body = payload.model_dump()
    body["options"] = [opt.model_dump(exclude_none=True) for opt in payload.options]
    updated = await db.update_modifier_group(group_id, access["restaurant_id"], body)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Modifier group not found.",
        )
    return {"success": True, "id": group_id}


@router.delete("/{restaurant_slug}/modifier-groups/{group_id}")
async def delete_modifier_group_route(
    restaurant_slug: str,
    group_id: str,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
) -> dict[str, object]:
    result = await db.delete_modifier_group(group_id, access["restaurant_id"])
    if result == "not_found":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Modifier group not found.",
        )
    if result == "attached":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Detach this group from all menu items before deleting.",
        )
    return {"success": True, "deleted_id": group_id}


@router.post("/{restaurant_slug}/items/{item_id}/modifier-groups/{group_id}")
async def attach_modifier_group_route(
    restaurant_slug: str,
    item_id: str,
    group_id: str,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
) -> dict[str, object]:
    attached = await db.attach_modifier_group(
        item_id,
        group_id,
        access["restaurant_id"],
    )
    if not attached:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not attach modifier group. Check item and group ids.",
        )
    return {"success": True, "item_id": item_id, "group_id": group_id}


@router.delete("/{restaurant_slug}/items/{item_id}/modifier-groups/{group_id}")
async def detach_modifier_group_route(
    restaurant_slug: str,
    item_id: str,
    group_id: str,
    access: RestaurantAccessContext = Depends(verify_restaurant_access),
    db: MenuRepository = Depends(get_db),
) -> dict[str, object]:
    detached = await db.detach_modifier_group(
        item_id,
        group_id,
        access["restaurant_id"],
    )
    if not detached:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Modifier assignment not found.",
        )
    return {"success": True, "item_id": item_id, "group_id": group_id}
