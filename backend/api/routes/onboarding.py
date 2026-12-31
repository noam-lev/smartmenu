"""Owner self-signup wizard: drafts -> upload -> background parse -> review -> publish.

Every route needs a signed-in user. Drafts are owned by their creator. Costly steps
(parse) are behind sign-in (Turnstile guards sign-up itself) and quotas counted in usage_events.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Request,
    UploadFile,
)
from pydantic import BaseModel, Field, field_validator
from supabase import Client

from api.dependencies import (
    get_accounts,
    get_current_user,
    get_menus,
    get_supabase_client,
    verify_restaurant_access,
)
from core import features as q
from core.locks import keyed_lock
from core.currencies import DEFAULT_CURRENCY, SUPPORTED_CURRENCIES
from core.draft_menu import coerce_menu, merge_translation, to_spec_categories, used_languages
from core.features import DEFAULT_PLAN_TIER, effective_limit, plan_meets_feature
from core.scan_quality import edit_counts, scan_summary
from core.locales import SUPPORTED_LOCALES, restaurant_languages
from db.stores.accounts import AccountStore
from db.stores.menus import MenuError, MenuStore
from db.stores.plan_limits import PlanLimitsStore
from db.stores.onboarding import (
    CreateFailed,
    OnboardingStore,
    RestaurantLimitReached,
    SlugTaken,
    slug_problem,
)
from models.schemas import MAX_ITEM_SIZES, SourceCategory, SourceItem, SourceMenu
from services import analytics
from services.ai_service import translate_source_menu
from services.menu_ocr import EmptyScanError, scan_menu
from services.translation_quota import TranslationLimitError, account_kind, reserve_translation_units
from services.image_service import draft_folder, upload_image
from services.pdf_service import PdfConversionError, pdf_to_jpeg_pages
from services.signup_email import notify_signup

logger = logging.getLogger(__name__)
router = APIRouter()

_SUPPORTED_LOCALES = SUPPORTED_LOCALES

_SUPPORTED_CURRENCIES = SUPPORTED_CURRENCIES
# Strong references to running parse tasks (asyncio only keeps weak ones).
_PARSE_TASKS: set[asyncio.Task[None]] = set()


def get_onboarding_store(client: Client = Depends(get_supabase_client)) -> OnboardingStore:
    return OnboardingStore(client)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client and request.client.host else "unknown"


def _now() -> datetime:
    return datetime.now(UTC)


def _err(code: int, reason: str, message: str) -> HTTPException:
    return HTTPException(status_code=code, detail={"reason": reason, "message": message})


UTM_KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content")


def _norm_slug(value: Any) -> Any:
    return value.strip().lower() if isinstance(value, str) else value


class DraftCreate(BaseModel):
    restaurant_name: str = Field(min_length=1, max_length=80)
    slug: str
    default_locale: str = "en"
    currency: str = DEFAULT_CURRENCY
    accept_terms: bool
    ui_lang: str | None = None
    utm: dict[str, str] = Field(default_factory=dict)  # campaign the owner arrived from

    _slug = field_validator("slug", mode="before")(_norm_slug)


_IMAGE_URL_PREFIX = "https://res.cloudinary.com/"


def _check_image_url(value: str | None) -> str | None:
    """Menu images must be ones we uploaded (Cloudinary); anything else is dropped."""
    if value is None or value == "":
        return None
    if not value.startswith(_IMAGE_URL_PREFIX) or len(value) > 500:
        raise ValueError("image_url must be an uploaded image")
    return value


ScanFlag = Literal[
    "price_missing", "price_unclear", "price_outlier", "name_unclear", "single_read", "duplicate"
]


class LocalizedText(BaseModel):
    name: str = Field(default="", max_length=300)
    description: str | None = Field(default=None, max_length=2000)


class DraftSize(BaseModel):
    name: str = Field(default="", max_length=100)
    price: float = Field(default=0, ge=0)
    translations: dict[str, LocalizedText] = Field(default_factory=dict)


class DraftItem(BaseModel):
    name: str = Field(default="", max_length=300)
    description: str | None = Field(default=None, max_length=2000)
    base_price: float = Field(default=0, ge=0)
    image_url: str | None = None
    translations: dict[str, LocalizedText] = Field(default_factory=dict)
    # Set by the scan: which photo the dish came from, and what the owner should check.
    page: int | None = Field(default=None, ge=1)
    flags: list[ScanFlag] = Field(default_factory=list)
    # A dish that comes in several sizes; base_price is then the cheapest one.
    sizes: list[DraftSize] = Field(default_factory=list, max_length=MAX_ITEM_SIZES)
    _image = field_validator("image_url")(_check_image_url)


class DraftCategory(BaseModel):
    name: str = Field(default="", max_length=300)
    translations: dict[str, LocalizedText] = Field(default_factory=dict)
    items: list[DraftItem] = Field(default_factory=list)


class DraftMenu(BaseModel):
    """The menu as edited in the wizard: a source language, translations, the banner and item photos."""

    categories: list[DraftCategory] = Field(default_factory=list)
    banner_image_url: str | None = None
    failed_pages: list[int] = Field(default_factory=list)
    unclear_pages: list[int] = Field(default_factory=list)
    _banner = field_validator("banner_image_url")(_check_image_url)


class DraftPatch(BaseModel):
    restaurant_name: str | None = Field(default=None, min_length=1, max_length=80)
    slug: str | None = None
    default_locale: str | None = None
    currency: str | None = None
    parsed_menu: dict[str, Any] | None = None

    _slug = field_validator("slug", mode="before")(_norm_slug)


class AddMenuDraftCreate(BaseModel):
    """A draft that adds a menu to a restaurant the user already has (instead of creating one)."""

    restaurant_slug: str
    menu_name: str = Field(min_length=1, max_length=80)

    _slug = field_validator("restaurant_slug", mode="before")(_norm_slug)


class ParseRequest(BaseModel):
    turnstile_token: str | None = None  # ignored: kept so older clients still validate


def _check_locale_currency(locale: str | None, currency: str | None) -> None:
    if locale is not None and locale not in _SUPPORTED_LOCALES:
        raise _err(400, "invalid_locale", "Unsupported menu language.")
    if currency is not None and currency not in _SUPPORTED_CURRENCIES:
        raise _err(400, "invalid_currency", "Unsupported currency.")


async def _require_free_slug(store: OnboardingStore, slug: str) -> None:
    problem = slug_problem(slug)
    if problem:
        raise _err(400, f"slug_{problem}", "This address is not allowed.")
    if not await store.slug_available(slug):
        raise _err(409, "slug_taken", "This address is already taken.")


async def _load_draft(store: OnboardingStore, user_id: str, draft_id: str) -> dict[str, Any]:
    draft = await store.get_draft(user_id, draft_id)
    if not draft:
        raise _err(404, "draft_not_found", "Draft not found.")
    return await _expire_stale_parse(store, draft)


async def _expire_stale_parse(store: OnboardingStore, draft: dict[str, Any]) -> dict[str, Any]:
    """A parse whose worker died (deploy/restart) is failed and refunded after 5 minutes."""
    if draft.get("status") != "parsing" or not draft.get("parse_started_at"):
        return draft
    started = datetime.fromisoformat(str(draft["parse_started_at"]).replace("Z", "+00:00"))
    if _now() - started < timedelta(minutes=q.STALE_PARSE_MINUTES):
        return draft
    if draft.get("parse_usage_id"):
        await store.mark_scan_failed(draft["parse_usage_id"])
    fields = {"status": "failed", "error": "parse_timeout", "parse_usage_id": None}
    await store.update_draft(draft["id"], fields)
    return {**draft, **fields}


async def _scan_caps(
    store: OnboardingStore, client: Client, user_id: str
) -> list[tuple[int, str]]:
    """The (scans allowed, period) caps of this account's highest paid plan. The free tier has
    one lifetime cap; paid tiers have a 30-day cap and a daily one."""
    tier = await store.paid_tier(user_id)
    limits = await PlanLimitsStore(client).overrides()
    if q.scan_period(tier) == "total":
        return [(effective_limit(tier, "max_scans", limits), "total")]
    return [
        (effective_limit(tier, "max_scans_month", limits), "month"),
        (effective_limit(tier, "max_scans", limits), "day"),
    ]


_SCAN_WINDOWS: dict[str, timedelta | None] = {
    "total": None,
    "month": timedelta(days=q.SCAN_MONTH_DAYS),
    "day": timedelta(days=1),
}
_SCAN_LIMIT_REASONS = {
    "total": "trial_parse_limit",
    "month": "monthly_parse_limit",
    "day": "daily_parse_limit",
}


async def _parse_quota_problem(
    store: OnboardingStore, user_id: str, ip: str, caps: list[tuple[int, str]]
) -> str | None:
    day = timedelta(days=1)
    async def attempts(**who: str) -> int:  # charged and failed scans alike
        return sum(
            [await store.usage_count(kind, within=day, **who) for kind in ("parse", "parse_failed")]
        )

    if await attempts() >= q.GLOBAL_PARSES_PER_DAY:
        return "global_parse_limit"
    if await attempts(ip=ip) >= q.PARSES_PER_IP_PER_DAY:
        return "ip_parse_limit"
    failed = await store.usage_count("parse_failed", user_id=user_id, within=day)
    if failed >= q.FAILED_SCANS_PER_ACCOUNT_PER_DAY:
        return "daily_parse_limit"
    for allowed, period in caps:
        used = await store.usage_count("parse", user_id=user_id, within=_SCAN_WINDOWS[period])
        if used >= allowed:
            return _SCAN_LIMIT_REASONS[period]
    return None


def _source_of(draft: dict[str, Any]) -> str:
    code = draft.get("default_locale")
    return code if code in _SUPPORTED_LOCALES else "en"


def _validated_menu(raw: dict[str, Any] | None, source: str) -> dict[str, Any]:
    """A menu in the current format (legacy he/en ones upgraded), checked and cleaned."""
    try:
        return DraftMenu.model_validate(coerce_menu(raw, source)).model_dump()
    except ValueError as exc:
        raise _err(422, "invalid_menu", "The menu has an invalid field.") from exc


def _draft_menu(draft: dict[str, Any]) -> dict[str, Any]:
    return _validated_menu(draft.get("parsed_menu"), _source_of(draft))


def _public_draft(draft: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in draft.items() if k not in ("user_id", "parse_usage_id", "scan_original", "scan_metrics")}
    if draft.get("parsed_menu"):
        out["parsed_menu"] = coerce_menu(draft["parsed_menu"], _source_of(draft))
    return out


# --------------------------------------------------------------------------- routes


@router.get("/slug-available/{slug}")
async def slug_available(
    slug: str,
    user_id: str = Depends(get_current_user),
    store: OnboardingStore = Depends(get_onboarding_store),
) -> dict[str, Any]:
    used = await store.usage_count("slug_check", user_id=user_id, within=timedelta(minutes=1))
    if used >= q.SLUG_CHECKS_PER_MINUTE:
        raise _err(429, "too_many_checks", "Too many checks, try again in a minute.")
    await store.record_usage("slug_check", user_id, None)
    slug = slug.strip().lower()
    problem = slug_problem(slug)
    if problem:
        return {"available": False, "reason": problem, "suggestions": []}
    if await store.slug_available(slug):
        return {"available": True, "reason": None, "suggestions": []}
    suggestions = [
        s for s in (f"{slug}-{n}" for n in range(2, 6))
        if len(s) <= 40 and await store.slug_available(s)
    ][:3]
    return {"available": False, "reason": "taken", "suggestions": suggestions}


@router.get("/status")
async def onboarding_status(
    user_id: str = Depends(get_current_user),
    client: Client = Depends(get_supabase_client),
    store: OnboardingStore = Depends(get_onboarding_store),
) -> dict[str, Any]:
    owned, max_restaurants = await store.owned_restaurant_count(user_id)
    # Report the cap with the fewest scans left (the longer period wins a tie).
    usage = []
    for allowed, period in await _scan_caps(store, client, user_id):
        used = await store.usage_count("parse", user_id=user_id, within=_SCAN_WINDOWS[period])
        usage.append((allowed, period, used))
    allowed, period, used = min(usage, key=lambda u: u[0] - u[2])
    return {
        "restaurants_owned": owned,
        "max_restaurants": max_restaurants,
        "can_create": owned < max_restaurants,
        "parses_used": used,
        "parse_limit": allowed,
        "parse_limit_period": period,
    }


@router.get("/drafts")
async def list_drafts(
    user_id: str = Depends(get_current_user),
    store: OnboardingStore = Depends(get_onboarding_store),
) -> dict[str, Any]:
    """The caller's unfinished drafts, newest first, so the wizard can offer to resume one."""
    return {"drafts": await store.list_open_drafts(user_id)}


@router.post("/drafts", status_code=201)
async def create_draft(
    payload: DraftCreate,
    user_id: str = Depends(get_current_user),
    store: OnboardingStore = Depends(get_onboarding_store),
) -> dict[str, Any]:
    if not payload.accept_terms:
        raise _err(400, "terms_required", "Please accept the terms of use.")
    _check_locale_currency(payload.default_locale, payload.currency)
    owned, max_restaurants = await store.owned_restaurant_count(user_id)
    if owned >= max_restaurants:
        raise _err(403, "restaurant_limit", "You reached the number of restaurants for your account.")
    async with keyed_lock(f"drafts:{user_id}"):
        if await store.open_draft_count(user_id) >= q.MAX_OPEN_DRAFTS:
            raise _err(403, "draft_limit", "Finish or delete an existing draft first.")
        await _require_free_slug(store, payload.slug)
        first_time = await store.accept_terms(user_id, payload.ui_lang if payload.ui_lang in ('he', 'en') else None)
        draft = await store.create_draft(
            user_id,
            {
                "restaurant_name": payload.restaurant_name.strip(),
                "slug": payload.slug,
                "default_locale": payload.default_locale,
                "currency": payload.currency,
            },
        )
    if first_time:
        utm = {k: v[:100] for k, v in payload.utm.items() if k in UTM_KEYS}
        analytics.capture(user_id, "signup_completed", {**utm, **({"$set_once": utm} if utm else {})})
    return _public_draft(draft)


async def _add_menu_access(
    restaurant_slug: str,
    request: Request,
    user_id: str,
    accounts: AccountStore,
    menus: MenuStore,
    client: Client,
) -> tuple[dict[str, Any], int]:
    """Access context and menu limit for adding a menu: the user must have access to the
    restaurant, the plan must include several menus, and there must be room for one more."""
    access = await verify_restaurant_access(restaurant_slug, request, user_id, accounts)
    tier = "enterprise" if access.get("role") == "superadmin" else str(access.get("plan_tier") or DEFAULT_PLAN_TIER)
    if not plan_meets_feature(tier, "multi_menu"):
        raise _err(403, "forbidden_plan", "Several menus are available on the Pro plan and up.")
    max_menus = effective_limit(tier, "max_menus", await PlanLimitsStore(client).overrides())
    if len(await menus.list_menus(access["restaurant_id"])) >= max_menus:
        raise _err(403, "menu_limit", "This restaurant reached its number of menus.")
    return access, max_menus


@router.post("/drafts/add-menu", status_code=201)
async def create_add_menu_draft(
    payload: AddMenuDraftCreate,
    request: Request,
    user_id: str = Depends(get_current_user),
    store: OnboardingStore = Depends(get_onboarding_store),
    accounts: AccountStore = Depends(get_accounts),
    menus: MenuStore = Depends(get_menus),
    client: Client = Depends(get_supabase_client),
) -> dict[str, Any]:
    access, _ = await _add_menu_access(payload.restaurant_slug, request, user_id, accounts, menus, client)
    async with keyed_lock(f"drafts:{user_id}"):
        if await store.open_draft_count(user_id) >= q.MAX_OPEN_DRAFTS:
            raise _err(403, "draft_limit", "Finish or delete an existing draft first.")
        basics = await store.restaurant_basics(access["restaurant_id"]) or {}
        settings = basics.get("settings") if isinstance(basics.get("settings"), dict) else {}
        locale = restaurant_languages(settings)[0]
        currency = settings.get("currency") if settings.get("currency") in _SUPPORTED_CURRENCIES else DEFAULT_CURRENCY
        draft = await store.create_draft(
            user_id,
            {
                "restaurant_name": str(basics.get("name") or payload.restaurant_slug),
                "slug": str(basics.get("slug") or payload.restaurant_slug),
                "default_locale": locale,
                "currency": currency,
                "target_restaurant_id": access["restaurant_id"],
                "menu_name": payload.menu_name.strip(),
            },
        )
    return _public_draft(draft)


@router.get("/drafts/{draft_id}")
async def get_draft(
    draft_id: str,
    user_id: str = Depends(get_current_user),
    store: OnboardingStore = Depends(get_onboarding_store),
) -> dict[str, Any]:
    return _public_draft(await _load_draft(store, user_id, draft_id))


@router.patch("/drafts/{draft_id}")
async def patch_draft(
    draft_id: str,
    payload: DraftPatch,
    user_id: str = Depends(get_current_user),
    store: OnboardingStore = Depends(get_onboarding_store),
) -> dict[str, Any]:
    draft = await _load_draft(store, user_id, draft_id)
    if draft["status"] in ("parsing", "published"):
        raise _err(409, "draft_locked", "This draft cannot be edited right now.")
    _check_locale_currency(payload.default_locale, payload.currency)
    if draft.get("target_restaurant_id") and (
        payload.slug is not None or payload.restaurant_name is not None
    ):
        raise _err(400, "target_locked", "This draft adds a menu to an existing restaurant.")
    fields: dict[str, Any] = {}
    if payload.restaurant_name is not None:
        fields["restaurant_name"] = payload.restaurant_name.strip()
    if payload.slug is not None and payload.slug != draft["slug"]:
        await _require_free_slug(store, payload.slug)
        fields["slug"] = payload.slug
    for key in ("default_locale", "currency"):
        if getattr(payload, key) is not None:
            fields[key] = getattr(payload, key)
    if payload.parsed_menu is not None:
        source = payload.default_locale or draft["default_locale"]
        fields["parsed_menu"] = _validated_menu(payload.parsed_menu, source)
        # Typing the menu by hand (no scan) makes the draft reviewable just like a scanned one.
        if draft["status"] in ("details", "uploaded", "failed"):
            fields["status"] = "parsed"
            fields["error"] = None
    if fields:
        await store.update_draft(draft_id, fields)
    return _public_draft({**draft, **fields})


@router.delete("/drafts/{draft_id}", status_code=204)
async def delete_draft(
    draft_id: str,
    user_id: str = Depends(get_current_user),
    store: OnboardingStore = Depends(get_onboarding_store),
) -> None:
    """Discard an unfinished draft (its owner only). Published drafts are history and stay.

    A scan that already ran stays counted against the quota, so deleting is not a way to
    get free scans."""
    draft = await _load_draft(store, user_id, draft_id)
    if draft["status"] == "published":
        raise _err(409, "draft_locked", "This draft was already published.")
    await store.delete_draft(user_id, draft_id)


class TranslateRequest(BaseModel):
    target_locale: str | None = None


@router.post("/drafts/{draft_id}/translate")
async def translate_draft(
    draft_id: str,
    payload: TranslateRequest | None = None,
    user_id: str = Depends(get_current_user),
    store: OnboardingStore = Depends(get_onboarding_store),
    client: Client = Depends(get_supabase_client),
) -> dict[str, Any]:
    """Add one more language to a reviewed menu. Not counted as a scan, but capped per day."""
    draft = await _load_draft(store, user_id, draft_id)
    if draft["status"] != "parsed" or not draft.get("parsed_menu"):
        raise _err(409, "not_ready", "Add some dishes to the menu first.")
    source = _source_of(draft)
    target = payload.target_locale if payload and payload.target_locale else ("en" if source == "he" else "he")
    if target not in _SUPPORTED_LOCALES or target == source:
        raise _err(400, "invalid_locale", "Unsupported menu language.")
    menu = _draft_menu(draft)
    languages = used_languages(menu, source)
    max_languages = effective_limit(DEFAULT_PLAN_TIER, "max_languages", await PlanLimitsStore(client).overrides())
    if target not in languages and len(languages) + 1 > max_languages:
        raise _err(403, "languages_limit", f"Your plan allows up to {max_languages} languages.")
    if draft.get("target_restaurant_id"):
        basics = await store.restaurant_basics(str(draft["target_restaurant_id"])) or {}
        if target not in restaurant_languages(basics.get("settings"))[1]:
            raise _err(400, "invalid_locale", "This restaurant does not use that language.")
    source_menu = SourceMenu(
        categories=[
            SourceCategory(
                name=c["name"],
                items=[
                    SourceItem(
                        name=i["name"],
                        description=i.get("description"),
                        base_price=i["base_price"],
                        sizes=[s["name"] for s in i.get("sizes") or []],
                    )
                    for i in c["items"]
                ],
            )
            for c in menu["categories"]
        ]
    )
    limits = PlanLimitsStore(client)
    try:
        reserved, _cap = await reserve_translation_units(
            limits,
            kind=account_kind(user_id),
            units=sum(1 + len(c.items) for c in source_menu.categories),
            plan_tier=await store.paid_tier(user_id),
            user_id=user_id,
        )
    except TranslationLimitError as exc:
        raise _err(429, "translate_daily_limit", str(exc)) from None
    try:
        translated = await translate_source_menu(source_menu, source, target)
    except Exception:
        await limits.refund_translation_units(reserved)
        logger.exception("Translation failed for draft %s", draft_id)
        raise _err(502, "translate_failed", "Translation failed, please try again.") from None
    if not merge_translation(menu, translated.model_dump(), target):
        raise _err(502, "translate_failed", "Translation failed, please try again.")
    fields = {"parsed_menu": menu}
    await store.update_draft(draft_id, fields)
    return _public_draft({**draft, **fields})


@router.post("/drafts/{draft_id}/images")
async def upload_draft_images(
    draft_id: str,
    files: list[UploadFile] = File(...),
    user_id: str = Depends(get_current_user),
    store: OnboardingStore = Depends(get_onboarding_store),
) -> dict[str, Any]:
    draft = await _load_draft(store, user_id, draft_id)
    if draft["status"] in ("parsing", "published"):
        raise _err(409, "draft_locked", "This draft cannot be changed right now.")

    pdfs = [f for f in files if (f.content_type or "").lower() == "application/pdf"]
    images = [f for f in files if (f.content_type or "").lower().startswith("image/")]
    if len(pdfs) + len(images) != len(files) or not files:
        raise _err(400, "bad_file_type", "Upload images or one PDF.")
    if pdfs and (images or len(pdfs) > 1):
        raise _err(400, "mixed_files", "Upload either one PDF or up to 7 images.")
    if len(images) > q.MAX_PARSE_PAGES:
        raise _err(400, "too_many_images", f"Up to {q.MAX_PARSE_PAGES} images.")

    pages: list[tuple[bytes, str]] = []
    for upload in files:
        data = await upload.read()
        if not data:
            raise _err(400, "empty_file", "One of the files is empty.")
        if len(data) > q.MAX_UPLOAD_BYTES:
            raise _err(413, "file_too_large", "Each file must be up to 10MB.")
        if pdfs:
            try:
                jpegs = await asyncio.to_thread(pdf_to_jpeg_pages, data, max_pages=q.MAX_PARSE_PAGES)
            except PdfConversionError as exc:
                raise _err(400, "bad_pdf", str(exc)) from exc
            pages.extend((j, "image/jpeg") for j in jpegs)
        else:
            pages.append((data, upload.content_type or "image/jpeg"))

    folder = draft_folder(draft_id)
    try:
        urls = [
            await asyncio.to_thread(upload_image, data, folder=folder, content_type=ctype)
            for data, ctype in pages
        ]
    except Exception as exc:
        logger.exception("Draft image upload failed for %s", draft_id)
        raise _err(502, "upload_failed", "Image upload failed, please try again.") from exc

    fields = {"image_urls": urls, "status": "uploaded", "error": None}
    await store.update_draft(draft_id, fields)
    return _public_draft({**draft, **fields})


@router.post("/drafts/{draft_id}/media")
async def upload_draft_media(
    draft_id: str,
    request: Request,
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user),
    store: OnboardingStore = Depends(get_onboarding_store),
) -> dict[str, str]:
    """Upload one banner or dish photo. Returns its URL; the client saves it into the menu."""
    draft = await _load_draft(store, user_id, draft_id)
    if draft["status"] == "published":
        raise _err(409, "draft_locked", "This draft cannot be changed.")
    content_type = (file.content_type or "").lower()
    if not content_type.startswith("image/"):
        raise _err(400, "bad_file_type", "Upload an image.")
    data = await file.read()
    if not data:
        raise _err(400, "empty_file", "The file is empty.")
    if len(data) > q.MAX_UPLOAD_BYTES:
        raise _err(413, "file_too_large", "Each file must be up to 10MB.")
    # Counted before the upload, so parallel uploads cannot all slip under the limit.
    async with keyed_lock(f"media:{user_id}"):
        if await store.usage_count("media", user_id=user_id, within=timedelta(days=1)) >= q.MEDIA_UPLOADS_PER_DAY:
            raise _err(429, "media_limit", "You reached today's image upload limit.")
        await store.record_usage("media", user_id, _client_ip(request))
    try:
        url = await asyncio.to_thread(
            upload_image, data, folder=f"{draft_folder(draft_id)}/media", content_type=content_type
        )
    except Exception as exc:
        logger.exception("Draft media upload failed for %s", draft_id)
        raise _err(502, "upload_failed", "Image upload failed, please try again.") from exc
    return {"url": url}


@router.post("/drafts/{draft_id}/parse", status_code=202)
async def start_parse(
    draft_id: str,
    payload: ParseRequest,
    request: Request,
    user_id: str = Depends(get_current_user),
    client: Client = Depends(get_supabase_client),
    store: OnboardingStore = Depends(get_onboarding_store),
) -> dict[str, Any]:
    ip = _client_ip(request)
    caps = await _scan_caps(store, client, user_id)
    # One scan start at a time: the platform-wide cap is shared, and a double click must not
    # start the same draft twice.
    async with keyed_lock("scan"):
        draft = await _load_draft(store, user_id, draft_id)
        if draft["status"] not in ("uploaded", "parsed", "failed") or not draft.get("image_urls"):
            raise _err(409, "not_ready", "Upload the menu photos first.")
        problem = await _parse_quota_problem(store, user_id, ip, caps)
        if problem:
            raise _err(429, problem, "You reached the menu-scan limit.")

        usage_id = await store.record_usage("parse", user_id, ip)
        fields = {
            "status": "parsing",
            "error": None,
            "parse_started_at": _now().isoformat(),
            "parse_usage_id": usage_id,
        }
        await store.update_draft(draft_id, fields)
    analytics.capture(user_id, "scan_started", {"pages": len(draft["image_urls"])})
    task = asyncio.create_task(_run_parse(store, draft_id, list(draft["image_urls"]), usage_id, draft.get("default_locale"), user_id))
    _PARSE_TASKS.add(task)
    task.add_done_callback(_PARSE_TASKS.discard)
    return _public_draft({**draft, **fields})


async def _run_parse(
    store: OnboardingStore, draft_id: str, image_urls: list[str], usage_id: Any,
    target_locale: str | None = None, user_id: str = "",
) -> None:
    started = time.monotonic()
    try:
        source = target_locale if target_locale in _SUPPORTED_LOCALES else "en"
        menu = _validated_menu(await scan_menu(image_urls, source), source)
        await store.update_draft(
            draft_id, {"status": "parsed", "parsed_menu": menu, "parse_usage_id": None}
        )
        metrics = {"pages": len(image_urls), **scan_summary(menu, time.monotonic() - started)}
        await store.save_scan_snapshot(draft_id, menu, metrics)
        analytics.capture(user_id, "scan_succeeded", metrics)
    except Exception as exc:
        # A scan that gave the owner nothing does not count against the quota.
        error = "parse_empty" if isinstance(exc, EmptyScanError) else "parse_failed"
        logger.exception("Menu parse failed for draft %s", draft_id)
        await store.update_draft(
            draft_id, {"status": "failed", "error": error, "parse_usage_id": None}
        )
        if usage_id is not None:
            await store.mark_scan_failed(usage_id)
        analytics.capture(user_id, "scan_failed", {
            "pages": len(image_urls), "reason": error, "seconds": round(time.monotonic() - started, 1),
        })


@router.post("/drafts/{draft_id}/publish")
async def publish_draft(
    draft_id: str,
    background: BackgroundTasks,
    request: Request,
    user_id: str = Depends(get_current_user),
    store: OnboardingStore = Depends(get_onboarding_store),
    client: Client = Depends(get_supabase_client),
    accounts: AccountStore = Depends(get_accounts),
    menus: MenuStore = Depends(get_menus),
) -> dict[str, Any]:
    draft = await _load_draft(store, user_id, draft_id)
    if draft["status"] == "published":
        raise _err(409, "already_published", "This restaurant is already published.")
    if draft["status"] != "parsed" or not draft.get("parsed_menu"):
        raise _err(409, "not_ready", "Add some dishes to the menu first.")
    menu = DraftMenu.model_validate(_draft_menu(draft))
    source = _source_of(draft)
    # New restaurants start on the free plan: its limits apply to what can be published.
    limits = await PlanLimitsStore(client).overrides()
    max_items = effective_limit("free", "max_items", limits)
    max_categories = effective_limit("free", "max_categories", limits)
    if len(menu.categories) > max_categories or sum(len(c.items) for c in menu.categories) > max_items:
        raise _err(
            403, "plan_limit",
            f"The free plan allows up to {max_items} items in {max_categories} categories. Remove some and try again.",
        )
    if not draft.get("target_restaurant_id") and len(used_languages(menu.model_dump(), source)) > effective_limit(
        DEFAULT_PLAN_TIER, "max_languages", limits
    ):
        raise _err(
            403, "languages_limit",
            f"Your plan allows up to {effective_limit(DEFAULT_PLAN_TIER, 'max_languages', limits)} languages.",
        )
    # The SQL create function keys item photos by "<category index>-<item index>" over this list.
    item_images = {
        f"{ci}-{ii}": item.image_url
        for ci, cat in enumerate(menu.categories)
        for ii, item in enumerate(cat.items)
        if item.image_url
    }
    if draft.get("target_restaurant_id"):
        result = await _publish_added_menu(
            draft, menu, item_images, request, user_id, store, accounts, menus,
            client,
        )
        await _report_publish(store, user_id, draft_id, "menu_published", result, menu)
        return result
    spec = {
        "restaurant_name": draft["restaurant_name"],
        "restaurant_slug": draft["slug"],
        "default_locale": draft["default_locale"],
        "currency": draft["currency"],
        "categories": to_spec_categories(menu.model_dump(), source),
        "supported_locales": used_languages(menu.model_dump(), source),
        "banner_image_url": menu.banner_image_url,
        "item_images": item_images,
        "plan_tier": "free",
        "status": "trialing",
        "trial_days": q.TRIAL_DAYS,
        "noindex_days": q.NEW_RESTAURANT_NOINDEX_DAYS,
    }
    try:
        created = await store.create_restaurant(user_id, spec, enforce_limit=True)
    except SlugTaken:
        raise _err(409, "slug_taken", "This address was taken meanwhile; choose another.") from None
    except RestaurantLimitReached:
        raise _err(403, "restaurant_limit", "You reached the number of restaurants for your account.") from None
    except CreateFailed as exc:
        logger.error("Publish of draft %s failed: %s", draft_id, exc)
        raise _err(500, "publish_failed", "Publishing failed; nothing was saved. Try again.") from exc

    await store.ensure_languages(
        created["restaurant_id"], source, used_languages(menu.model_dump(), source)
    )
    await store.update_draft(
        draft_id, {"status": "published", "restaurant_id": created["restaurant_id"]}
    )
    slug = created["restaurant_slug"]
    background.add_task(notify_signup, client, user_id, draft["restaurant_name"], slug,
        (await store.profile_locale(user_id)) or draft["default_locale"])
    result = {
        "restaurant_slug": slug,
        "restaurant_id": created["restaurant_id"],
        "menu_path": f"/restaurants/{slug}/menus/main-menu",
        "admin_path": f"/restaurants/{slug}/admin",
        "items_imported": created.get("items_imported", 0),
    }
    await _report_publish(store, user_id, draft_id, "restaurant_published", result, menu)
    return result




async def _report_publish(
    store: OnboardingStore,
    user_id: str,
    draft_id: str,
    event: str,
    result: dict[str, Any],
    menu: DraftMenu,
) -> None:
    """Record how much the owner changed after the scan. Never fails a publish that succeeded."""
    try:
        original, metrics = await store.scan_snapshot(draft_id)
        props: dict[str, Any] = {"restaurant_id": str(result["restaurant_id"]), "scanned": bool(original)}
        if original:
            edits = edit_counts(original, menu.model_dump())
            await store.save_scan_snapshot(draft_id, original, {**metrics, "edits": edits})
            props.update({f"dishes_{key}": value for key, value in edits.items()})
        analytics.capture(user_id, event, props)
    except Exception:
        logger.warning("Publish of draft %s was not reported", draft_id, exc_info=True)


async def _publish_added_menu(
    draft: dict[str, Any],
    menu: DraftMenu,
    item_images: dict[str, str | None],
    request: Request,
    user_id: str,
    store: OnboardingStore,
    accounts: AccountStore,
    menus: MenuStore,
    client: Client,
) -> dict[str, Any]:
    """Publish a draft that adds a menu to an existing restaurant (one DB transaction)."""
    slug = str(draft["slug"])
    access, max_menus = await _add_menu_access(slug, request, user_id, accounts, menus, client)
    if str(access["restaurant_id"]) != str(draft["target_restaurant_id"]):
        raise _err(403, "wrong_restaurant", "This draft belongs to another restaurant.")
    locale = _source_of(draft)
    content = {
        "categories": to_spec_categories(menu.model_dump(), locale),
        "item_images": item_images,
    }
    try:
        created = await menus.create_with_content(
            access["restaurant_id"],
            {"names": {locale: draft.get("menu_name") or ""}, "kind": "parallel", "is_active": True},
            content,
            max_menus,
        )
    except MenuError as exc:
        if exc.code == "menu_limit":
            raise _err(403, "menu_limit", "This restaurant reached its number of menus.") from None
        if exc.code == "invalid_spec":
            raise _err(400, "invalid_menu_name", "The menu needs a name.") from None
        logger.error("Publish of add-menu draft %s failed: %s", draft["id"], exc)
        raise _err(500, "publish_failed", "Publishing failed; nothing was saved. Try again.") from exc
    await store.update_draft(
        draft["id"], {"status": "published", "restaurant_id": access["restaurant_id"]}
    )
    new_menu = created["menu"]
    return {
        "restaurant_slug": slug,
        "restaurant_id": access["restaurant_id"],
        "menu_slug": new_menu["slug"],
        "menu_path": f"/restaurants/{slug}/menus/{new_menu['slug']}",
        "admin_path": f"/restaurants/{slug}/admin?menu={new_menu['slug']}",
        "items_imported": created["items_imported"],
    }
