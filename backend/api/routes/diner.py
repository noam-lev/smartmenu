import logging
from typing import Any

from fastapi import APIRouter, Depends, Query

from supabase import Client

from api.dependencies import get_db, get_supabase_client
from core.exceptions import MenuNotFoundError
from core.menu_localize import resolve_effective_locale, slim_menu_payload
from db.repository import MenuRepository
from db.stores.onboarding import OnboardingStore
from models.schemas import MenuPayload


logger = logging.getLogger(__name__)

router = APIRouter(tags=["diner"])


@router.get("/menus/{restaurant_slug}", response_model=MenuPayload)
async def get_diner_menu(
    restaurant_slug: str,
    lang: str | None = Query(default=None, description="Display locale (en|he). Omit to use restaurant default."),
    menu: str | None = Query(
        default=None,
        description="Menu slug. Omit (or send an unknown one) to get the menu that is active right now.",
    ),
    db: MenuRepository = Depends(get_db),
) -> MenuPayload:
    try:
        payload = await db.get_fat_menu_by_slug(restaurant_slug, menu, scheduled=True)

        if payload is None:
            code = await db.diagnose_menu_not_found_reason(restaurant_slug)
            logger.warning(
                "Diner menu not found slug=%s code=%s",
                restaurant_slug,
                code,
            )
            raise MenuNotFoundError(code=code)

        effective_locale = resolve_effective_locale(
            lang,
            payload.restaurant.default_locale,
        )
        return slim_menu_payload(payload, effective_locale)
    except MenuNotFoundError:
        raise
    except Exception:
        logger.exception(
            "Diner menu fetch failed slug=%s",
            restaurant_slug,
        )
        raise


@router.get("/menus/{restaurant_slug}/indexing")
async def get_diner_indexing(
    restaurant_slug: str,
    client: Client = Depends(get_supabase_client),
) -> dict[str, Any]:
    """Whether search engines should skip this restaurant (new restaurants for 14 days), and the
    languages it works in (hreflang lists only those)."""
    return await OnboardingStore(client).indexing_info(restaurant_slug)


@router.get("/sitemap")
async def get_diner_sitemap(client: Client = Depends(get_supabase_client)) -> dict[str, list[dict[str, Any]]]:
    """Restaurants a search engine may index, with their languages (for sitemap.xml)."""
    return {"restaurants": await OnboardingStore(client).indexable_restaurants()}
