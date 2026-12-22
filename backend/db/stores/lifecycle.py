"""Data access for the trial-end lifecycle job (free-plan restaurants only)."""

from __future__ import annotations

from typing import Any

from db.stores.base import Store


class LifecycleStore(Store):
    async def open_trials(self) -> list[dict[str, Any]]:
        """Free-plan subscriptions in trialing/grace/expired, each with its restaurant."""
        return await self._run(self._open_trials_sync)

    def _open_trials_sync(self) -> list[dict[str, Any]]:
        subs = (
            self._client.table("subscriptions")
            .select("id,restaurant_id,status,current_period_end,lifecycle_notice")
            .in_("status", ["trialing", "grace", "expired"])
            .eq("plan_tier", "free")
            .execute()
            .data
            or []
        )
        subs = [s for s in subs if s.get("current_period_end")]
        ids = [s["restaurant_id"] for s in subs]
        if not ids:
            return []
        rests = (
            self._client.table("restaurants").select("id,name,slug,settings").in_("id", ids).execute().data or []
        )
        by_id = {r["id"]: r for r in rests}
        return [{**s, "restaurant": by_id[s["restaurant_id"]]} for s in subs if s["restaurant_id"] in by_id]

    async def restaurant_summary(self, restaurant_id: str) -> dict[str, Any] | None:
        """name, slug and settings of one restaurant, or None."""
        return await self._run(self._restaurant_summary_sync, restaurant_id)

    def _restaurant_summary_sync(self, restaurant_id: str) -> dict[str, Any] | None:
        rows = (
            self._client.table("restaurants").select("id,name,slug,settings").eq("id", restaurant_id).limit(1).execute().data
            or []
        )
        return dict(rows[0]) if rows else None

    async def owner_ids(self, restaurant_id: str) -> list[str]:
        return await self._run(self._owner_ids_sync, restaurant_id)

    def _owner_ids_sync(self, restaurant_id: str) -> list[str]:
        rows = (
            self._client.table("restaurant_members")
            .select("user_id")
            .eq("restaurant_id", restaurant_id)
            .eq("role", "owner")
            .execute()
            .data
            or []
        )
        return [str(r["user_id"]) for r in rows]

    async def owner_emails(self, restaurant_id: str) -> list[str]:
        return await self._run(self._owner_emails_sync, restaurant_id)

    def _owner_emails_sync(self, restaurant_id: str) -> list[str]:
        emails: list[str] = []
        for uid in self._owner_ids_sync(restaurant_id):
            try:
                email = self._client.auth.admin.get_user_by_id(uid).user.email
            except Exception:
                continue
            if email:
                emails.append(email)
        return emails

    async def owner_locale(self, restaurant_id: str) -> str | None:
        return await self._run(self._owner_locale_sync, restaurant_id)

    def _owner_locale_sync(self, restaurant_id: str) -> str | None:
        for uid in self._owner_ids_sync(restaurant_id):
            try:
                rows = self._client.table("profiles").select("locale").eq("id", uid).limit(1).execute().data or []
            except Exception:
                continue
            if rows and rows[0].get("locale"):
                return str(rows[0]["locale"])
        return None

    async def update_subscription(self, subscription_id: str, fields: dict[str, Any]) -> None:
        await self._run(
            lambda: self._client.table("subscriptions").update(fields).eq("id", subscription_id).execute()
        )

    async def set_restaurant_active(self, restaurant_id: str, active: bool) -> None:
        await self._run(
            lambda: self._client.table("restaurants").update({"is_active": active}).eq("id", restaurant_id).execute()
        )

    async def delete_restaurant(self, restaurant_id: str) -> None:
        """Permanent delete. Child tables cascade on restaurant_id. Only the purge step calls this."""
        await self._run(lambda: self._client.table("restaurants").delete().eq("id", restaurant_id).execute())
