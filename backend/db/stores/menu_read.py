"""Public menu read (the diner-facing "fat menu") and slug lookups."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from supabase import Client

from core.features import DEFAULT_PLAN_TIER, plan_meets_feature
from core.menu_schedule import (
    MenuInfo,
    switchable_menus,
    default_menu,
    is_served_now,
    resolve_active_menu,
)
from core.menu_slug import FOLLOW_SCHEDULE_SLUG

from core.ordering import ordering_capabilities
from core.menu_lookup import (
    MENU_NOT_PUBLISHABLE,
    NO_ACTIVE_MENU,
    RESTAURANT_INACTIVE,
    RESTAURANT_NOT_FOUND,
)
from db.mappers import (
    _as_dict,
    _as_list,
    _build_menu_payload,
    _collect_menu_item_ids_from_restaurant,
    _first,
    _inject_modifier_groups_into_restaurant,
)
from db.menu_cache import MenuCache, MenuVersion, menu_cache
from db.stores.base import Store
from db.stores.modifiers import ModifierStore
from db.stores.platform_flags import PlatformFlagsStore
from models.schemas import MenuPayload, MenuSummary, OrderingInfo

_MENU_SELECT = """
                id,
                name,
                slug,
                settings,
                is_active,
                menus(
                    id,
                    name,
                    slug,
                    translations,
                    is_active,
                    updated_at,
                    categories(
                        id,
                        name,
                        header_color,
                        translations,
                        sort_order,
                        is_visible,
                        menu_items(
                            id,
                            name,
                            description,
                            base_price,
                            is_available,
                            is_visible,
                            sort_order,
                            image_url,
                            metadata,
                            translations,
                            item_variants(*),
                            upsell_rules!upsell_rules_trigger_item_id_fkey(
                                *,
                                translations,
                                offer_item:menu_items!upsell_rules_offer_item_id_fkey(*)
                            )
                        )
                    )
                )
                """


_SELECTION_SELECT = (
    "id,updated_at,settings,"
    "subscriptions(plan_tier,status,created_at),"
    "menus(id,slug,name,translations,kind,sort_order,is_default,is_active,schedule,updated_at)"
)


@dataclass(frozen=True)
class _Selection:
    """What the light per-request query tells us before any heavy menu read."""

    restaurant_updated_at: str
    timezone: str | None
    plan_tier: str
    menus: tuple[dict[str, Any], ...]  # raw rows, for names and stamps
    subscription_status: str = ""
    settings: dict[str, Any] = field(default_factory=dict)

    def infos(self) -> list[MenuInfo]:
        return [
            MenuInfo(
                id=str(m["id"]),
                slug=str(m.get("slug") or ""),
                kind=str(m.get("kind") or "rotation"),
                sort_order=int(m.get("sort_order") or 0),
                is_default=bool(m.get("is_default")),
                is_active=m.get("is_active") is True,
                schedule=m.get("schedule") if isinstance(m.get("schedule"), dict) else None,
            )
            for m in self.menus
        ]

    def row(self, menu_id: str) -> dict[str, Any]:
        return next(m for m in self.menus if str(m["id"]) == menu_id)


def _visible_item_count(payload: MenuPayload) -> int:
    return sum(item.is_visible for category in payload.menu.categories for item in category.items)


def _without_hidden(payload: MenuPayload, *, keep_dishes: bool) -> MenuPayload:
    """A copy without offers of hidden dishes and, unless keep_dishes, without the dishes.

    The input is the cached tree shared with the owner editors, so it is never changed."""
    categories = [
        category.model_copy(
            update={
                "items": [
                    item.model_copy(
                        update={"upsell_rules": [r for r in item.upsell_rules if not r.offer_hidden]}
                    )
                    for item in category.items
                    if keep_dishes or item.is_visible
                ]
            }
        )
        for category in payload.menu.categories
    ]
    return payload.model_copy(
        update={"menu": payload.menu.model_copy(update={"categories": categories})}
    )


class MenuReadStore(Store):
    def __init__(
        self,
        client: Client,
        modifiers: ModifierStore,
        cache: MenuCache | None = None,
    ) -> None:
        super().__init__(client)
        self._modifiers = modifiers
        self._cache = cache if cache is not None else menu_cache

    async def get_fat_menu_by_slug(
        self,
        slug: str,
        menu_slug: str | None = None,
        *,
        scheduled: bool = False,
        include_hidden: bool = False,
        now: datetime | None = None,
    ) -> MenuPayload | None:
        """The menu tree of a restaurant.

        scheduled=True (diner): the menu `menu_slug` names when it is visible, otherwise the
        menu the schedule picks right now; plus the parallel menus on offer. An unknown or
        hidden menu slug shows the scheduled menu instead of a 404.
        scheduled=False (owner editors): exactly `menu_slug` (hidden menus included), or the
        default menu; an unknown slug returns None. Never changes with the clock.

        Hidden dishes are always in the owner tree. The scheduled menu drops them unless
        include_hidden (waiters and owners looking at the menu page).
        """
        cache = self._cache
        if cache.needs_enablement_check():
            cache.set_enabled(await self._run(self._triggers_installed_sync))

        selection = await self._run(self._fetch_selection_sync, slug, scheduled)
        if selection is None:
            return None
        now_utc = now or datetime.now(timezone.utc)

        if not scheduled:
            infos = selection.infos()
            wanted = next((m for m in infos if m.slug == (menu_slug or "").strip().lower()), None) \
                if menu_slug else default_menu(infos)
            if wanted is None:
                return None
            return await self._menu_payload(slug, selection, wanted.id)

        infos = selection.infos()
        if not plan_meets_feature(selection.plan_tier, "multi_menu"):
            # Downgraded (or never upgraded): extra menus stay hidden; only the default shows.
            default = default_menu(infos)
            infos = [m for m in infos if default is not None and m.id == default.id]
        active = resolve_active_menu(infos, now_utc, selection.timezone)
        if active is None:
            return None

        explicit = None
        wanted = (menu_slug or "").strip().lower()
        if wanted and wanted != FOLLOW_SCHEDULE_SLUG:
            fallback_default = default_menu(infos)
            explicit = next((m for m in infos if m.slug == wanted and m.is_active), None)
            # The default menu's own address (printed QR codes) follows the schedule too;
            # otherwise a restaurant with hours would be stuck on its main menu.
            if explicit is not None and fallback_default is not None and explicit.id == fallback_default.id:
                explicit = None
        chosen = explicit or active
        payload = await self._menu_payload(slug, selection, chosen.id)
        if payload is None:
            return None
        if explicit is None and _visible_item_count(payload) == 0:
            # Policy: a scheduled menu with nothing to show falls back to the default.
            default = default_menu(infos)
            if default is not None and default.id != chosen.id:
                fallback = await self._menu_payload(slug, selection, default.id)
                if fallback is not None:
                    payload, chosen = fallback, default

        payload = _without_hidden(payload, keep_dishes=include_hidden)

        flags = await PlatformFlagsStore(self._client).flags()
        caps = ordering_capabilities(
            selection.plan_tier,
            selection.subscription_status,
            selection.settings,
            free_gets_pro=flags["free_gets_pro_ordering"],
        )
        return payload.model_copy(
            update={
                "ordering": OrderingInfo(
                    channels=list(caps.diner_channels), waiter_call=caps.waiter_call
                ),
                "parallel_menus": [
                    self._summary(selection, m.id)
                    for m in switchable_menus(infos, now_utc, selection.timezone)
                    if m.id not in (chosen.id, active.id)
                ],
                "scheduled_menu_slug": active.slug,
                "scheduled_menu": self._summary(
                    selection, (chosen if explicit is None else active).id
                ),
                "served_now": is_served_now(chosen, infos, now_utc, selection.timezone),
            }
        )

    @staticmethod
    def _summary(selection: _Selection, menu_id: str) -> MenuSummary:
        row = selection.row(menu_id)
        return MenuSummary(
            id=menu_id,
            slug=str(row.get("slug") or ""),
            name=str(row.get("name") or ""),
            kind=str(row.get("kind") or "rotation"),
            translations=row.get("translations") if isinstance(row.get("translations"), dict) else None,
        )

    async def _menu_payload(
        self, slug: str, selection: _Selection, menu_id: str
    ) -> MenuPayload | None:
        cache = self._cache
        key = f"{slug.lower()}:{menu_id}"
        version: MenuVersion | None = None
        if cache.enabled:
            # The stamps were read before the menu: an edit landing in between leaves a
            # newer stamp in the DB, so the next request refetches.
            version = (
                selection.restaurant_updated_at,
                f"{menu_id}@{selection.row(menu_id).get('updated_at')}",
            )
            cached = cache.get(key, version)
            if cached is not None:
                return cached

        payload = await self._fetch_fat_menu(slug, menu_id)
        if payload is not None and version is not None:
            cache.put(key, version, payload)
        return payload

    async def _fetch_fat_menu(self, slug: str, menu_id: str) -> MenuPayload | None:
        response_data = await self._run(self._fetch_restaurant_menu, slug, menu_id)
        restaurant = _first(response_data)

        if restaurant is None:
            return None

        item_ids = _collect_menu_item_ids_from_restaurant(restaurant)
        if item_ids:
            by_item_id = await self._run(self._modifiers.fetch_assignments_by_item_ids, item_ids)
            if by_item_id:
                _inject_modifier_groups_into_restaurant(restaurant, by_item_id)

        menu = _first(_as_list(restaurant.get("menus")))
        if menu is None:
            return None

        return _build_menu_payload(restaurant=restaurant, menu=menu)

    def _triggers_installed_sync(self) -> bool:
        try:
            response = self._client.rpc("menu_version_triggers_installed", {}).execute()
        except Exception:  # noqa: BLE001 - function missing until the migration runs
            return False
        return response.data is True

    def _fetch_selection_sync(self, slug: str, diner: bool) -> _Selection | None:
        query = (
            self._client.table("restaurants")
            .select(_SELECTION_SELECT)
            .eq("slug", slug.lower())
            .eq("is_active", True)
        )
        if diner:
            query = query.eq("menus.is_active", True)
        restaurant = _first(query.limit(1).execute().data or [])
        if restaurant is None:
            return None
        menus = tuple(m for m in _as_list(restaurant.get("menus")) if m.get("id"))
        if not menus or not restaurant.get("updated_at"):
            return None
        subs = sorted(
            _as_list(restaurant.get("subscriptions")),
            key=lambda r: str(r.get("created_at") or ""),
            reverse=True,
        )
        plan = str((subs[0] if subs else {}).get("plan_tier") or DEFAULT_PLAN_TIER).strip().lower()
        status = str((subs[0] if subs else {}).get("status") or "").strip().lower()
        settings = _as_dict(restaurant.get("settings"))
        tz = settings.get("timezone")
        return _Selection(
            restaurant_updated_at=str(restaurant["updated_at"]),
            timezone=str(tz) if isinstance(tz, str) and tz.strip() else None,
            plan_tier=plan,
            subscription_status=status,
            settings=settings,
            menus=menus,
        )

    async def orderable_menu_ids(self, slug: str, now: datetime | None = None) -> set[str]:
        """Menus a diner may order from at this moment (what the menu page offers as open)."""
        selection = await self._run(self._fetch_selection_sync, slug, True)
        if selection is None:
            return set()
        now_utc = now or datetime.now(timezone.utc)
        infos = selection.infos()
        if not plan_meets_feature(selection.plan_tier, "multi_menu"):
            default = default_menu(infos)
            infos = [m for m in infos if default is not None and m.id == default.id]
        active = resolve_active_menu(infos, now_utc, selection.timezone)
        if active is None:
            return set()
        return {active.id} | {m.id for m in switchable_menus(infos, now_utc, selection.timezone)}

    async def menu_ids(self, restaurant_id: str) -> set[str]:
        """Every menu of a restaurant, hidden and off-hours ones included (staff orders)."""
        def call() -> set[str]:
            rows = self._client.table("menus").select("id").eq("restaurant_id", restaurant_id).execute().data
            return {str(r["id"]) for r in rows or []}

        return await self._run(call)

    async def diagnose_not_found_reason(self, slug: str) -> str:
        return await self._run(self._diagnose_menu_not_found_reason_sync, slug)

    async def restaurant_id_by_slug(self, slug: str) -> str | None:
        return await self._run(self._fetch_restaurant_id_by_slug, slug)

    def _diagnose_menu_not_found_reason_sync(self, slug: str) -> str:
        normalized = slug.lower()
        response = (
            self._client.table("restaurants")
            .select("id,is_active")
            .eq("slug", normalized)
            .limit(1)
            .execute()
        )
        restaurant = _first(response.data or [])
        if restaurant is None:
            return RESTAURANT_NOT_FOUND

        if not bool(restaurant.get("is_active")):
            return RESTAURANT_INACTIVE

        restaurant_id = str(restaurant.get("id") or "")
        if not restaurant_id:
            return RESTAURANT_NOT_FOUND

        menu_response = (
            self._client.table("menus")
            .select("id")
            .eq("restaurant_id", restaurant_id)
            .eq("is_active", True)
            .limit(1)
            .execute()
        )
        if _first(menu_response.data or []) is None:
            return NO_ACTIVE_MENU

        return MENU_NOT_PUBLISHABLE

    def _fetch_restaurant_id_by_slug(self, slug: str) -> str | None:
        response = (
            self._client.table("restaurants")
            .select("id")
            .eq("slug", slug.lower())
            .limit(1)
            .execute()
        )
        row = _first(response.data or [])
        if row is None:
            return None
        rid = row.get("id")
        return str(rid) if rid else None

    def _execute_restaurant_menu_query(
        self,
        slug: str,
        select_graph: str,
        menu_id: str,
    ) -> list[dict[str, Any]]:
        response = (
            self._client.table("restaurants")
            .select(select_graph)
            .eq("slug", slug.lower())
            .eq("is_active", True)
            .eq("menus.id", menu_id)
            .eq("menus.categories.is_visible", True)
            .limit(1)
            .execute()
        )
        return response.data or []

    def _fetch_restaurant_menu(self, slug: str, menu_id: str) -> list[dict[str, Any]]:
        return self._execute_restaurant_menu_query(slug, _MENU_SELECT, menu_id)
