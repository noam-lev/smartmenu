"""Daily trial-end job for free-plan restaurants.

DORMANT BY DEFAULT: the endpoint that runs this does nothing unless LIFECYCLE_ENABLED=true, and
permanent deletion additionally needs LIFECYCLE_PURGE_ENABLED=true. Turn them on only once
subscription billing exists, so an owner can actually pay to keep the menu.

trialing --(7 days left)--> reminder --(2 days left)--> reminder
         --(trial over)--> grace (admin read-only, menu still live) + "menu goes offline in a week" email
grace    --(7 days later)--> expired: menu offline (restaurants.is_active = false), data kept (soft delete)
expired  --(83 days later)--> "deleted in 7 days" warning (purge enabled only)
         --(7 days later)--> hard delete of the restaurant and its data (purge enabled only)

Safe to run any number of times a day: each step is recorded in subscriptions.lifecycle_notice
and only the furthest applicable step is taken, so a missed day never sends stale reminders.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

from core import features as q
from db.stores.lifecycle import LifecycleStore
from services.email import Email, build_email, resolve_locale

logger = logging.getLogger(__name__)

_RANK = {None: 0, "": 0, "d23": 1, "d28": 2, "ended": 3, "offline": 4, "purge_warn": 5}
GRACE_DAYS = 7
RETENTION_DAYS = 90  # offline menus are kept this long after going offline, then hard-deleted
PURGE_WARNING_DAYS = 7

Sender = Callable[[list[str], Email], Awaitable[None]]


def decide(sub: dict[str, Any], now: datetime) -> str | None:
    """The next notice/transition due for this subscription, or None."""
    end = datetime.fromisoformat(str(sub["current_period_end"]).replace("Z", "+00:00"))
    rank = _RANK.get(sub.get("lifecycle_notice"), 0)
    if sub["status"] == "expired":
        # Only menus this job took offline; an admin-expired subscription is left alone.
        offline_at = end + timedelta(days=GRACE_DAYS)
        if rank >= 4 and now >= offline_at + timedelta(days=RETENTION_DAYS):
            return "purge"
        warn_at = offline_at + timedelta(days=RETENTION_DAYS - PURGE_WARNING_DAYS)
        return "purge_warn" if rank == 4 and now >= warn_at else None
    if sub["status"] == "grace":
        return "offline" if now >= end + timedelta(days=GRACE_DAYS) and rank < 4 else None
    if now >= end:
        return "ended" if rank < 3 else None
    left = end - now
    if left <= timedelta(days=2) and rank < 2:
        return "d28"
    if left <= timedelta(days=q.TRIAL_DAYS - 23) and rank < 1:
        return "d23"
    return None


_TEMPLATE = {
    "d23": "trial_d23",
    "d28": "trial_d28",
    "ended": "trial_ended",
    "offline": "trial_offline",
    "purge_warn": "purge_warning",
}


_BILLING_STEPS = frozenset({"d23", "d28", "ended"})


def compose(
    step: str, name: str, locale: str, site: str, reply_to: str | None = None, slug: str | None = None
) -> Email:
    """The email for a lifecycle step, in the owner's language.

    While the owner can still pay (trial reminders and "ended") the button opens the billing page;
    afterwards, and without a slug, it opens a reply to us.
    """
    if step in _BILLING_STEPS:
        cta_url = f"{site.rstrip('/')}/restaurants/{slug}/admin/billing" if slug else None
    else:
        cta_url = f"mailto:{reply_to}" if reply_to else None
    return build_email(_TEMPLATE[step], locale, name=name, site=site, cta_url=cta_url)


async def run_lifecycle(
    store: LifecycleStore,
    send: Sender,
    now: datetime,
    site: str = "https://tafrito.com",
    reply_to: str | None = None,
    purge_enabled: bool = False,
) -> dict[str, int]:
    counts = {"d23": 0, "d28": 0, "ended": 0, "offline": 0, "purge_warn": 0, "purge": 0, "errors": 0}
    for sub in await store.open_trials():
        step = decide(sub, now)
        if step is None or (step in ("purge_warn", "purge") and not purge_enabled):
            continue
        try:
            rest = sub["restaurant"]
            if step == "purge":
                await store.delete_restaurant(sub["restaurant_id"])  # cascades to menu, members, subscription
                counts[step] += 1
                logger.info("Hard-deleted restaurant %s after the retention period", rest.get("slug"))
                continue
            fields: dict[str, Any] = {"lifecycle_notice": step}
            if step == "ended":
                fields["status"] = "grace"
            if step == "offline":
                fields["status"] = "expired"
                await store.set_restaurant_active(sub["restaurant_id"], False)
            await store.update_subscription(sub["id"], fields)
            locale = resolve_locale(
                await store.owner_locale(sub["restaurant_id"]), (rest.get("settings") or {}).get("default_locale")
            )
            mail = compose(step, rest["name"], locale, site, reply_to, rest.get("slug"))
            emails = await store.owner_emails(sub["restaurant_id"])
            counts[step] += 1
            if emails:
                try:
                    await send(emails, mail)
                except Exception:
                    # State is already recorded: a lost reminder is better than a duplicate.
                    logger.exception("Lifecycle email %s failed for %s", step, rest.get("slug"))
                    counts["errors"] += 1
        except Exception:
            logger.exception("Trial lifecycle step %s failed for subscription %s", step, sub.get("id"))
            counts["errors"] += 1
    return counts
