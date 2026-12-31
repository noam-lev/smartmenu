"""Accounts and access: profiles, restaurant membership, subscriptions."""

from __future__ import annotations

from typing import Any

from db.mappers import _first
from db.stores.base import Store

# Statuses whose plan_tier counts. Self-signup trials are "trialing"; "inactive" (and anything else)
# falls back to the free tier. Matching only "active" made a superadmin's plan change invisible
# whenever the row still said "trialing" (the plan showed as free and paid features stayed locked).
_TIER_STATUSES = ("active", "trialing", "grace", "expired")


class AccountStore(Store):
    async def restaurant_id_by_slug(self, slug: str) -> str | None:
        return await self._run(self._restaurant_id_by_slug_sync, slug)

    async def profile_role(self, user_id: str) -> str:
        """Lower-cased profile role, or '' when the user has no profile."""
        return await self._run(self._profile_role_sync, user_id)

    async def membership(self, restaurant_id: str, user_id: str) -> dict[str, Any] | None:
        return await self._run(self._membership_sync, restaurant_id, user_id)

    async def active_subscription(self, restaurant_id: str) -> dict[str, Any] | None:
        """The restaurant's newest subscription row that grants its tier (plan_tier, status), if any."""
        return await self._run(self._active_subscription_sync, restaurant_id)

    async def billing_summary(self, restaurant_id: str) -> dict[str, Any]:
        """The newest subscription row with its billing columns ({} when none)."""
        return await self._run(self._billing_summary_sync, restaurant_id)

    def _billing_summary_sync(self, restaurant_id: str) -> dict[str, Any]:
        resp = (
            self._client.table("subscriptions")
            .select(
                "plan_tier,status,current_period_end,billing_interval,cancel_at_period_end,past_due,"
                "payment_provider,external_customer_id,external_subscription_id,billed_tier,card_trial_end"
            )
            .eq("restaurant_id", restaurant_id)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        return dict(_first(resp.data or []) or {})

    async def card_trial_inputs(self, restaurant_id: str, user_id: str) -> tuple[str | None, bool]:
        """(when the restaurant was created, whether any restaurant of this user was ever billed by Polar)."""
        return await self._run(self._card_trial_inputs_sync, restaurant_id, user_id)

    def _card_trial_inputs_sync(self, restaurant_id: str, user_id: str) -> tuple[str | None, bool]:
        table = self._client.table
        row = _first(table("restaurants").select("created_at").eq("id", restaurant_id).limit(1).execute().data or [])
        owned = [
            m["restaurant_id"]
            for m in table("restaurant_members").select("restaurant_id").eq("user_id", user_id).eq("role", "owner")
            .execute().data or []
        ]
        billed = bool(
            owned
            and table("subscriptions").select("id").in_("restaurant_id", owned).eq("payment_provider", "polar")
            .limit(1).execute().data
        )
        return (row or {}).get("created_at"), billed

    async def subscription_status(self, restaurant_id: str) -> tuple[str, str]:
        """(status, plan_tier) of the restaurant's newest subscription row ('', '' when none)."""
        return await self._run(self._subscription_status_sync, restaurant_id)

    def _subscription_status_sync(self, restaurant_id: str) -> tuple[str, str]:
        resp = (
            self._client.table("subscriptions")
            .select("status,plan_tier")
            .eq("restaurant_id", restaurant_id)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        row = _first(resp.data or [])
        return (
            str((row or {}).get("status") or "").strip().lower(),
            str((row or {}).get("plan_tier") or "").strip().lower(),
        )

    async def default_locale(self, restaurant_id: str) -> str:
        """The restaurant's default locale (settings.default_locale), 'en' when unset."""
        return await self._run(self._restaurant_default_locale, restaurant_id)

    def _restaurant_id_by_slug_sync(self, slug: str) -> str | None:
        response = (
            self._client.table("restaurants")
            .select("id")
            .eq("slug", slug.lower())
            .limit(1)
            .execute()
        )
        row = _first(response.data or [])
        rid = str((row or {}).get("id") or "")
        return rid or None

    def _profile_role_sync(self, user_id: str) -> str:
        response = (
            self._client.table("profiles")
            .select("role")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
        row = _first(response.data or [])
        return str((row or {}).get("role") or "").strip().lower()

    def _membership_sync(self, restaurant_id: str, user_id: str) -> dict[str, Any] | None:
        response = (
            self._client.table("restaurant_members")
            .select("id,role")
            .eq("restaurant_id", restaurant_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        return _first(response.data or [])

    def _active_subscription_sync(self, restaurant_id: str) -> dict[str, Any] | None:
        response = (
            self._client.table("subscriptions")
            .select("plan_tier, status")
            .eq("restaurant_id", restaurant_id)
            .in_("status", list(_TIER_STATUSES))
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        return _first(response.data or [])
