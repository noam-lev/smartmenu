"""Owner self-signup wizard: drafts -> upload -> background parse -> review -> publish.

Every route needs a signed-in user. Drafts are owned by their creator. Costly steps
(parse) are behind sign-in (Turnstile guards sign-up itself) and quotas counted in usage_events.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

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
from core.features import DEFAULT_PLAN_TIER, effective_limit, max_menus_for_tier, plan_meets_feature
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
from models.schemas import ParsedCategory, ParsedItem, ParsedMenu
from services.ai_service import fill_missing_language, parse_menu_images
from services.image_service import upload_image
from services.pdf_service import PdfConversionError, pdf_to_jpeg_pages
from services.signup_email import notify_signup

logger = logging.getLogger(__name__)
router = APIRouter()

_SUPPORTED_LOCALES = {"he", "en"}

_SUPPORTED_CURRENCIES = {"ILS", "USD", "EUR", "GBP", "HUF"}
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


def _norm_slug(value: Any) -> Any:
    return value.strip().lower() if isinstance(value, str) else value


class DraftCreate(BaseModel):
    restaurant_name: str = Field(min_length=1, max_length=80)
    slug: str
    default_locale: str = "he"
    currency: str = "ILS"
    accept_terms: bool
    ui_lang: str | None = None

    _slug = field_validator("slug", mode="before")(_norm_slug)


_IMAGE_URL_PREFIX = "https://res.cloudinary.com/"


def _check_image_url(value: str | None) -> str | None:
    """Menu images must be ones we uploaded (Cloudinary); anything else is dropped."""
    if value is None or value == "":
        return None
    if not value.startswith(_IMAGE_URL_PREFIX) or len(value) > 500:
        raise ValueError("image_url must be an uploaded image")
    return value


class DraftItem(ParsedItem):
    image_url: str | None = None
    _image = field_validator("image_url")(_check_image_url)


class DraftCategory(ParsedCategory):
    items: list[DraftItem] = Field(default_factory=list)  # type: ignore[assignment]


class DraftMenu(ParsedMenu):
    """The parsed menu as edited in the wizard: adds the owner's banner and item photos."""

    categories: list[DraftCategory] = Field(default_factory=list)  # type: ignore[assignment]
    banner_image_url: str | None = None
    _banner = field_validator("banner_image_url")(_check_image_url)


class DraftPatch(BaseModel):
    restaurant_name: str | None = Field(default=None, min_length=1, max_length=80)
    slug: str | None = None
    default_locale: str | None = None
    currency: str | None = None
    parsed_menu: DraftMenu | None = None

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
        await store.refund_usage(draft["parse_usage_id"])
    fields = {"status": "failed", "error": "parse_timeout", "parse_usage_id": None}
    await store.update_draft(draft["id"], fields)
    return {**draft, **fields}


async def _scan_limit(
    store: OnboardingStore, client: Client, user_id: str
) -> tuple[int, str]:
    """(scans allowed, "total" | "day") for this account: the limit of its highest paid plan."""
    tier = await store.paid_tier(user_id)
    limits = await PlanLimitsStore(client).overrides()
    return effective_limit(tier, "max_scans", limits), q.scan_period(tier)


async def _parse_quota_problem(
    store: OnboardingStore, user_id: str, ip: str, allowed: int, period: str
) -> str | None:
    day = timedelta(days=1)
    if await store.usage_count("parse", within=day) >= q.GLOBAL_PARSES_PER_DAY:
        return "global_parse_limit"
    if await store.usage_count("parse", ip=ip, within=day) >= q.PARSES_PER_IP_PER_DAY:
        return "ip_parse_limit"
    if period == "day":
        if await store.usage_count("parse", user_id=user_id, within=day) >= allowed:
            return "daily_parse_limit"
    elif await store.usage_count("parse", user_id=user_id) >= allowed:
        return "trial_parse_limit"
    return None


def _public_draft(draft: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in draft.items() if k not in ("user_id", "parse_usage_id")}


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
    allowed, period = await _scan_limit(store, client, user_id)
    used = await store.usage_count(
        "parse", user_id=user_id, within=timedelta(days=1) if period == "day" else None
    )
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
    if await store.open_draft_count(user_id) >= q.MAX_OPEN_DRAFTS:
        raise _err(403, "draft_limit", "Finish or delete an existing draft first.")
    await _require_free_slug(store, payload.slug)
    await store.accept_terms(user_id, payload.ui_lang if payload.ui_lang in ('he', 'en') else None)
    draft = await store.create_draft(
        user_id,
        {
            "restaurant_name": payload.restaurant_name.strip(),
            "slug": payload.slug,
            "default_locale": payload.default_locale,
            "currency": payload.currency,
        },
    )
    return _public_draft(draft)


async def _add_menu_access(
    restaurant_slug: str,
    request: Request,
    user_id: str,
    accounts: AccountStore,
    menus: MenuStore,
) -> tuple[dict[str, Any], int]:
    """Access context and menu limit for adding a menu: the user must have access to the
    restaurant, the plan must include several menus, and there must be room for one more."""
    access = await verify_restaurant_access(restaurant_slug, request, user_id, accounts)
    tier = "enterprise" if access.get("role") == "superadmin" else str(access.get("plan_tier") or DEFAULT_PLAN_TIER)
    if not plan_meets_feature(tier, "multi_menu"):
        raise _err(403, "forbidden_plan", "Several menus are available on the Enterprise plan.")
    max_menus = max_menus_for_tier(tier)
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
) -> dict[str, Any]:
    access, _ = await _add_menu_access(payload.restaurant_slug, request, user_id, accounts, menus)
    if await store.open_draft_count(user_id) >= q.MAX_OPEN_DRAFTS:
        raise _err(403, "draft_limit", "Finish or delete an existing draft first.")
    basics = await store.restaurant_basics(access["restaurant_id"]) or {}
    settings = basics.get("settings") if isinstance(basics.get("settings"), dict) else {}
    locale = settings.get("default_locale") if settings.get("default_locale") in _SUPPORTED_LOCALES else "he"
    currency = settings.get("currency") if settings.get("currency") in _SUPPORTED_CURRENCIES else "ILS"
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
        fields["parsed_menu"] = payload.parsed_menu.model_dump()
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


def _merge_translation(menu: DraftMenu, translated: ParsedMenu, target_locale: str) -> bool:
    """Copy only the target-language text onto the user's menu; their other fields and photos stay as they are."""
    if len(translated.categories) != len(menu.categories):
        return False
    for mine, theirs in zip(menu.categories, translated.categories, strict=True):
        if len(mine.items) != len(theirs.items):
            return False
    suffix = target_locale
    for mine, theirs in zip(menu.categories, translated.categories, strict=True):
        setattr(mine, f"name_{suffix}", getattr(theirs, f"name_{suffix}") or getattr(mine, f"name_{suffix}"))
        for mi, ti in zip(mine.items, theirs.items, strict=True):
            setattr(mi, f"name_{suffix}", getattr(ti, f"name_{suffix}") or getattr(mi, f"name_{suffix}"))
            setattr(mi, f"description_{suffix}", getattr(ti, f"description_{suffix}"))
    return True


@router.post("/drafts/{draft_id}/translate")
async def translate_draft(
    draft_id: str,
    user_id: str = Depends(get_current_user),
    store: OnboardingStore = Depends(get_onboarding_store),
) -> dict[str, Any]:
    """Add the second language to a reviewed menu. Not counted as a scan."""
    draft = await _load_draft(store, user_id, draft_id)
    if draft["status"] != "parsed" or not draft.get("parsed_menu"):
        raise _err(409, "not_ready", "Add some dishes to the menu first.")
    source = draft["default_locale"]
    target = "en" if source == "he" else "he"
    menu = DraftMenu.model_validate(draft["parsed_menu"])
    try:
        translated = await fill_missing_language(ParsedMenu.model_validate(menu.model_dump()), source)
    except Exception:
        logger.exception("Translation failed for draft %s", draft_id)
        raise _err(502, "translate_failed", "Translation failed, please try again.") from None
    if not _merge_translation(menu, translated, target):
        raise _err(502, "translate_failed", "Translation failed, please try again.")
    fields = {"parsed_menu": menu.model_dump()}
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
                jpegs = pdf_to_jpeg_pages(data, max_pages=q.MAX_PARSE_PAGES)
            except PdfConversionError as exc:
                raise _err(400, "bad_pdf", str(exc)) from exc
            pages.extend((j, "image/jpeg") for j in jpegs)
        else:
            pages.append((data, upload.content_type or "image/jpeg"))

    folder = f"smartmenu/drafts/{draft_id}"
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
    if await store.usage_count("media", user_id=user_id, within=timedelta(days=1)) >= q.MEDIA_UPLOADS_PER_DAY:
        raise _err(429, "media_limit", "You reached today's image upload limit.")
    try:
        url = await asyncio.to_thread(
            upload_image, data, folder=f"smartmenu/drafts/{draft_id}/media", content_type=content_type
        )
    except Exception as exc:
        logger.exception("Draft media upload failed for %s", draft_id)
        raise _err(502, "upload_failed", "Image upload failed, please try again.") from exc
    await store.record_usage("media", user_id, _client_ip(request))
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
    draft = await _load_draft(store, user_id, draft_id)
    if draft["status"] not in ("uploaded", "parsed", "failed") or not draft.get("image_urls"):
        raise _err(409, "not_ready", "Upload the menu photos first.")
    ip = _client_ip(request)
    allowed, period = await _scan_limit(store, client, user_id)
    problem = await _parse_quota_problem(store, user_id, ip, allowed, period)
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
    task = asyncio.create_task(_run_parse(store, draft_id, list(draft["image_urls"]), usage_id, draft.get("default_locale")))
    _PARSE_TASKS.add(task)
    task.add_done_callback(_PARSE_TASKS.discard)
    return _public_draft({**draft, **fields})


def _fill_base_language(categories: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Single-language menus may leave the Hebrew fields empty; the base row needs them filled."""
    for cat in categories:
        if not (cat.get("name_he") or "").strip():
            cat["name_he"] = cat.get("name_en") or ""
        for item in cat.get("items", []):
            if not (item.get("name_he") or "").strip():
                item["name_he"] = item.get("name_en") or ""
            if not item.get("description_he") and item.get("description_en"):
                item["description_he"] = item["description_en"]
    return categories


async def _run_parse(
    store: OnboardingStore, draft_id: str, image_urls: list[str], usage_id: Any,
    target_locale: str | None = None,
) -> None:
    try:
        menu = await parse_menu_images(image_urls, target_locale)
        await store.update_draft(
            draft_id, {"status": "parsed", "parsed_menu": menu.model_dump(), "parse_usage_id": None}
        )
    except Exception:
        logger.exception("Menu parse failed for draft %s", draft_id)
        await store.update_draft(
            draft_id, {"status": "failed", "error": "parse_failed", "parse_usage_id": None}
        )
        if usage_id is not None:
            await store.refund_usage(usage_id)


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
    menu = DraftMenu.model_validate(draft["parsed_menu"])
    # New restaurants start on the free plan: its limits apply to what can be published.
    limits = await PlanLimitsStore(client).overrides()
    max_items = effective_limit("free", "max_items", limits)
    max_categories = effective_limit("free", "max_categories", limits)
    if len(menu.categories) > max_categories or sum(len(c.items) for c in menu.categories) > max_items:
        raise _err(
            403, "plan_limit",
            f"The free plan allows up to {max_items} items in {max_categories} categories. Remove some and try again.",
        )
    # The SQL create function keys item photos by "<category index>-<item index>" over this list.
    item_images = {
        f"{ci}-{ii}": item.image_url
        for ci, cat in enumerate(menu.categories)
        for ii, item in enumerate(cat.items)
        if item.image_url
    }
    if draft.get("target_restaurant_id"):
        return await _publish_added_menu(
            draft, menu, item_images, request, user_id, store, accounts, menus
        )
    spec = {
        "restaurant_name": draft["restaurant_name"],
        "restaurant_slug": draft["slug"],
        "default_locale": draft["default_locale"],
        "currency": draft["currency"],
        "categories": _fill_base_language([c.model_dump() for c in menu.categories]),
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

    await store.update_draft(
        draft_id, {"status": "published", "restaurant_id": created["restaurant_id"]}
    )
    slug = created["restaurant_slug"]
    background.add_task(notify_signup, client, user_id, draft["restaurant_name"], slug,
        (await store.profile_locale(user_id)) or draft["default_locale"])
    return {
        "restaurant_slug": slug,
        "restaurant_id": created["restaurant_id"],
        "menu_path": f"/restaurants/{slug}/menus/main-menu",
        "admin_path": f"/{slug}/admin",
        "items_imported": created.get("items_imported", 0),
    }




async def _publish_added_menu(
    draft: dict[str, Any],
    menu: DraftMenu,
    item_images: dict[str, str | None],
    request: Request,
    user_id: str,
    store: OnboardingStore,
    accounts: AccountStore,
    menus: MenuStore,
) -> dict[str, Any]:
    """Publish a draft that adds a menu to an existing restaurant (one DB transaction)."""
    slug = str(draft["slug"])
    access, max_menus = await _add_menu_access(slug, request, user_id, accounts, menus)
    if str(access["restaurant_id"]) != str(draft["target_restaurant_id"]):
        raise _err(403, "wrong_restaurant", "This draft belongs to another restaurant.")
    locale = draft.get("default_locale") if draft.get("default_locale") in _SUPPORTED_LOCALES else "he"
    content = {
        "categories": _fill_base_language([c.model_dump() for c in menu.categories]),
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
        "admin_path": f"/{slug}/admin?menu={new_menu['slug']}",
        "items_imported": created["items_imported"],
    }
