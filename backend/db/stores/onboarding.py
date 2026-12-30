"""Restaurant creation (the one path, shared by self-serve and superadmin), onboarding drafts
and usage counters for quotas. Tables are service-role only (RLS on, no policies)."""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any

from postgrest.exceptions import APIError

from core.features import tier_level
from core.locales import restaurant_languages
from db.mappers import _first
from db.stores.base import Store

logger = logging.getLogger(__name__)

SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SLUG_MIN, SLUG_MAX = 3, 40

# Shadowed by frontend routes, or would look official.
RESERVED_SLUGS = frozenset(
    {
        "restaurants", "login", "auth", "superadmin", "admin", "api", "menus", "_next",
        "start", "signup", "dashboard", "pricing", "terms", "privacy", "help", "support",
        "about", "blog", "www", "app", "static", "tafrito", "official", "en", "he", "sitemap", "robots", "llms",
        "drafts", "onboarding",  # shared image folders (services/image_service.py)
    }
)

DRAFT_FIELDS = (
    "id", "user_id", "restaurant_name", "slug", "default_locale", "currency", "status",
    "image_urls", "parsed_menu", "error", "parse_started_at", "parse_usage_id", "restaurant_id",
    "target_restaurant_id", "menu_name", "created_at", "updated_at",
)


class SlugTaken(Exception):
    pass


class RestaurantLimitReached(Exception):
    pass


class CreateFailed(Exception):
    pass


def slug_problem(slug: str) -> str | None:
    """None if the slug is well-formed and not reserved, else a short reason code."""
    if not (SLUG_MIN <= len(slug) <= SLUG_MAX) or not SLUG_RE.match(slug):
        return "invalid"
    if slug in RESERVED_SLUGS:
        return "reserved"
    return None


def _now() -> datetime:
    return datetime.now(UTC)


def _in_noindex_window(until: Any) -> bool:
    if not until:
        return False
    return datetime.fromisoformat(str(until).replace("Z", "+00:00")) > datetime.now(UTC)


class OnboardingStore(Store):
    # -- restaurant creation ---------------------------------------------------------

    async def create_restaurant(
        self, owner_id: str | None, spec: dict[str, Any], *, enforce_limit: bool
    ) -> dict[str, Any]:
        """Create restaurant + menu + categories + items + variants + membership + subscription
        in one DB transaction (`create_restaurant_for_owner`). Raises SlugTaken,
        RestaurantLimitReached or CreateFailed; on any error nothing is saved."""
        return await self._run(self._create_sync, owner_id, spec, enforce_limit)

    def _create_sync(
        self, owner_id: str | None, spec: dict[str, Any], enforce_limit: bool
    ) -> dict[str, Any]:
        try:
            resp = self._client.rpc(
                "create_restaurant_for_owner",
                {"p_owner_id": owner_id, "p_spec": spec, "p_enforce_limit": enforce_limit},
            ).execute()
        except APIError as exc:
            message = str(getattr(exc, "message", "") or exc)
            if "slug_taken" in message:
                raise SlugTaken(spec.get("restaurant_slug")) from exc
            if "restaurant_limit" in message:
                raise RestaurantLimitReached() from exc
            raise CreateFailed(message) from exc
        data = resp.data
        if isinstance(data, list):
            data = _first(data)
        if not isinstance(data, dict) or not data.get("restaurant_id"):
            raise CreateFailed("create_restaurant_for_owner returned no restaurant")
        return data

    async def ensure_languages(self, restaurant_id: str, default: str, languages: list[str]) -> None:
        """Make settings.default_locale / supported_locales match what the restaurant was created
        with (the SQL create function only knows he/en); the default is always included."""
        await self._run(self._ensure_languages_sync, restaurant_id, default, languages)

    def _ensure_languages_sync(self, restaurant_id: str, default: str, languages: list[str]) -> None:
        from core.locales import restaurant_languages

        resp = self._client.table("restaurants").select("settings").eq("id", restaurant_id).limit(1).execute()
        row = _first(resp.data or [])
        if row is None:
            return
        settings = dict(row.get("settings") or {})
        settings["default_locale"] = default
        settings["supported_locales"] = restaurant_languages(
            {"default_locale": default, "supported_locales": languages}
        )[1]
        self._client.table("restaurants").update({"settings": settings}).eq("id", restaurant_id).execute()

    async def restaurant_basics(self, restaurant_id: str) -> dict[str, Any] | None:
        """name, slug and settings of a restaurant (for drafts that add a menu to it)."""
        return await self._run(self._basics_sync, restaurant_id)

    def _basics_sync(self, restaurant_id: str) -> dict[str, Any] | None:
        resp = (
            self._client.table("restaurants")
            .select("id,name,slug,settings")
            .eq("id", restaurant_id)
            .limit(1)
            .execute()
        )
        return _first(resp.data or [])

    async def slug_available(self, slug: str) -> bool:
        if slug_problem(slug):
            return False
        return await self._run(self._slug_free_sync, slug)

    def _slug_free_sync(self, slug: str) -> bool:
        resp = self._client.table("restaurants").select("id").eq("slug", slug).limit(1).execute()
        return not resp.data

    async def is_noindex(self, slug: str) -> bool:
        """True while a new restaurant is inside its noindex window (see noindex_until)."""
        return await self._run(self._is_noindex_sync, slug)

    def _is_noindex_sync(self, slug: str) -> bool:
        resp = (
            self._client.table("restaurants")
            .select("noindex_until")
            .eq("slug", slug.lower())
            .limit(1)
            .execute()
        )
        row = _first(resp.data or [])
        return _in_noindex_window(row.get("noindex_until") if row else None)

    async def indexing_info(self, slug: str) -> dict[str, Any]:
        """noindex flag plus the restaurant's languages (for hreflang). Unknown slug: indexable, no languages."""
        return await self._run(self._indexing_info_sync, slug)

    def _indexing_info_sync(self, slug: str) -> dict[str, Any]:
        resp = (
            self._client.table("restaurants")
            .select("noindex_until,settings")
            .eq("slug", slug.lower())
            .limit(1)
            .execute()
        )
        row = _first(resp.data or [])
        if not row:
            return {"noindex": False, "default_locale": None, "locales": []}
        default, locales = restaurant_languages(row.get("settings"))
        return {"noindex": _in_noindex_window(row.get("noindex_until")), "default_locale": default, "locales": locales}

    async def indexable_restaurants(self, limit: int = 5000) -> list[dict[str, Any]]:
        """Active restaurants outside their noindex window, with their languages (for the sitemap)."""
        return await self._run(self._indexable_sync, limit)

    def _indexable_sync(self, limit: int) -> list[dict[str, Any]]:
        resp = (
            self._client.table("restaurants")
            .select("slug,settings,noindex_until,is_active")
            .eq("is_active", True)
            .limit(limit)
            .execute()
        )
        out: list[dict[str, Any]] = []
        for row in resp.data or []:
            if not row.get("slug") or _in_noindex_window(row.get("noindex_until")):
                continue
            default, locales = restaurant_languages(row.get("settings"))
            out.append({"slug": row["slug"], "default_locale": default, "locales": locales})
        return out

    async def owned_restaurant_count(self, user_id: str) -> tuple[int, int]:
        """(restaurants the user owns, the user's max_restaurants)."""
        return await self._run(self._owned_sync, user_id)

    def _owned_sync(self, user_id: str) -> tuple[int, int]:
        owned = (
            self._client.table("restaurant_members")
            .select("restaurant_id")
            .eq("user_id", user_id)
            .eq("role", "owner")
            .execute()
        )
        prof = (
            self._client.table("profiles")
            .select("max_restaurants")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
        row = _first(prof.data or []) or {}
        return len(owned.data or []), int(row.get("max_restaurants") or 2)

    async def accept_terms(self, user_id: str, locale: str | None = None) -> bool:
        """Records the acceptance. True the first time this account accepts."""
        return await self._run(self._accept_terms_sync, user_id, locale)

    def _accept_terms_sync(self, user_id: str, locale: str | None = None) -> bool:
        before = self._client.table("profiles").select("terms_accepted_at").eq("id", user_id).limit(1).execute()
        row = _first(before.data or [])
        first_time = row is not None and not row.get("terms_accepted_at")
        fields: dict[str, Any] = {"terms_accepted_at": _now().isoformat(), "signup_source": "self_serve"}
        if locale:
            fields["locale"] = locale
        self._client.table("profiles").update(fields).eq("id", user_id).execute()
        return first_time

    async def profile_locale(self, user_id: str) -> str | None:
        return await self._run(self._profile_locale_sync, user_id)

    def _profile_locale_sync(self, user_id: str) -> str | None:
        try:
            resp = self._client.table("profiles").select("locale").eq("id", user_id).limit(1).execute()
        except Exception:
            return None
        row = _first(resp.data or []) or {}
        return row.get("locale") or None

    # -- drafts ----------------------------------------------------------------------

    async def create_draft(self, user_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        return await self._run(self._create_draft_sync, user_id, fields)

    def _create_draft_sync(self, user_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        resp = (
            self._client.table("onboarding_drafts")
            .insert({**fields, "user_id": user_id, "status": "details"})
            .execute()
        )
        row = _first(resp.data or [])
        if not row:
            raise CreateFailed("could not create draft")
        return row

    async def get_draft(self, user_id: str, draft_id: str) -> dict[str, Any] | None:
        return await self._run(self._get_draft_sync, user_id, draft_id)

    def _get_draft_sync(self, user_id: str, draft_id: str) -> dict[str, Any] | None:
        resp = (
            self._client.table("onboarding_drafts")
            .select(",".join(DRAFT_FIELDS))
            .eq("id", draft_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        return _first(resp.data or [])

    async def list_open_drafts(self, user_id: str) -> list[dict[str, Any]]:
        return await self._run(self._list_open_sync, user_id)

    def _list_open_sync(self, user_id: str) -> list[dict[str, Any]]:
        resp = (
            self._client.table("onboarding_drafts")
            .select("id,status,restaurant_name,menu_name,target_restaurant_id,updated_at")
            .eq("user_id", user_id)
            .execute()
        )
        keep = ("id", "status", "restaurant_name", "menu_name", "target_restaurant_id", "updated_at")
        rows = [{k: r.get(k) for k in keep} for r in resp.data or [] if r.get("status") != "published"]
        return sorted(rows, key=lambda r: str(r.get("updated_at") or ""), reverse=True)

    async def delete_draft(self, user_id: str, draft_id: str) -> bool:
        """Delete one of the user's own unpublished drafts. False if there was nothing to delete."""
        return await self._run(self._delete_draft_sync, user_id, draft_id)

    def _delete_draft_sync(self, user_id: str, draft_id: str) -> bool:
        resp = (
            self._client.table("onboarding_drafts")
            .delete()
            .eq("id", draft_id)
            .eq("user_id", user_id)
            .neq("status", "published")
            .execute()
        )
        return bool(resp.data)

    async def open_draft_count(self, user_id: str) -> int:
        return await self._run(self._open_drafts_sync, user_id)

    def _open_drafts_sync(self, user_id: str) -> int:
        resp = (
            self._client.table("onboarding_drafts")
            .select("id,status")
            .eq("user_id", user_id)
            .execute()
        )
        return sum(1 for r in resp.data or [] if r.get("status") != "published")

    async def update_draft(self, draft_id: str, fields: dict[str, Any]) -> None:
        await self._run(self._update_draft_sync, draft_id, fields)

    def _update_draft_sync(self, draft_id: str, fields: dict[str, Any]) -> None:
        self._client.table("onboarding_drafts").update(
            {**fields, "updated_at": _now().isoformat()}
        ).eq("id", draft_id).execute()

    # -- scan quality (analytics) ----------------------------------------------------
    # Best effort, and apart from DRAFT_FIELDS: a database that has not run the scan_quality
    # migration yet must not fail a scan or a publish, and the client never sees these columns.

    async def save_scan_snapshot(self, draft_id: str, original: dict[str, Any], metrics: dict[str, Any]) -> None:
        try:
            await self.update_draft(draft_id, {"scan_original": original, "scan_metrics": metrics})
        except Exception:
            logger.warning("Scan snapshot of draft %s was not saved", draft_id, exc_info=True)

    async def scan_snapshot(self, draft_id: str) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        try:
            return await self._run(self._scan_snapshot_sync, draft_id)
        except Exception:
            logger.warning("Scan snapshot of draft %s could not be read", draft_id, exc_info=True)
            return None, {}

    def _scan_snapshot_sync(self, draft_id: str) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        resp = (
            self._client.table("onboarding_drafts")
            .select("scan_original,scan_metrics")
            .eq("id", draft_id)
            .limit(1)
            .execute()
        )
        row = _first(resp.data or []) or {}
        return row.get("scan_original"), dict(row.get("scan_metrics") or {})

    # -- usage / quotas --------------------------------------------------------------

    async def record_usage(self, kind: str, user_id: str | None, ip: str | None) -> Any:
        """Insert a usage event; returns its id (to refund it later)."""
        return await self._run(self._record_sync, kind, user_id, ip)

    def _record_sync(self, kind: str, user_id: str | None, ip: str | None) -> Any:
        resp = self._client.table("usage_events").insert(
            {"kind": kind, "user_id": user_id, "ip": ip}
        ).execute()
        row = _first(resp.data or []) or {}
        return row.get("id")

    async def usage_count(
        self,
        kind: str,
        *,
        user_id: str | None = None,
        ip: str | None = None,
        within: timedelta | None = None,
    ) -> int:
        return await self._run(self._count_sync, kind, user_id, ip, within)

    def _count_sync(
        self, kind: str, user_id: str | None, ip: str | None, within: timedelta | None
    ) -> int:
        q = self._client.table("usage_events").select("id", count="exact").eq("kind", kind)
        if user_id is not None:
            q = q.eq("user_id", user_id)
        if ip is not None:
            q = q.eq("ip", ip)
        if within is not None:
            q = q.gte("created_at", (_now() - within).isoformat())
        resp = q.execute()
        count = getattr(resp, "count", None)
        return int(count) if count is not None else len(resp.data or [])

    async def mark_scan_failed(self, event_id: Any) -> None:
        """A failed scan leaves the plan quota but stays on record for the abuse caps."""
        await self._run(self._mark_failed_sync, event_id)

    def _mark_failed_sync(self, event_id: Any) -> None:
        self._client.table("usage_events").update({"kind": "parse_failed"}).eq("id", event_id).execute()

    async def paid_tier(self, user_id: str) -> str:
        """Highest tier among the user's owned restaurants with an active paid subscription, else "free"."""
        return await self._run(self._paid_tier_sync, user_id)

    def _paid_tier_sync(self, user_id: str) -> str:
        owned = (
            self._client.table("restaurant_members")
            .select("restaurant_id")
            .eq("user_id", user_id)
            .eq("role", "owner")
            .execute()
        )
        ids = [r["restaurant_id"] for r in owned.data or [] if r.get("restaurant_id")]
        if not ids:
            return "free"
        subs = (
            self._client.table("subscriptions")
            .select("plan_tier,status")
            .in_("restaurant_id", ids)
            .execute()
        )
        tiers = [
            str(r.get("plan_tier") or "free").strip().lower()
            for r in subs.data or []
            if r.get("status") == "active"
        ]
        return max(tiers, key=tier_level, default="free")
