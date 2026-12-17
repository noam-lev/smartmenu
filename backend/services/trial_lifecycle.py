"""Daily trial-end job for free-plan restaurants.

trialing --(7 days left)--> reminder --(2 days left)--> reminder
         --(trial over)--> grace (admin read-only, menu still live) + "menu will be removed" email
grace    --(7 days later)--> expired: menu offline (restaurants.is_active = false), data kept.

Safe to run any number of times a day: each step is recorded in subscriptions.lifecycle_notice
and only the furthest applicable step is taken, so a missed day never sends stale reminders.
Permanent deletion is deliberately NOT done here.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

from core import features as q
from db.stores.lifecycle import LifecycleStore

logger = logging.getLogger(__name__)

_RANK = {None: 0, "": 0, "d23": 1, "d28": 2, "ended": 3, "offline": 4}
GRACE_DAYS = 7

Sender = Callable[[list[str], str, str], Awaitable[None]]


def decide(sub: dict[str, Any], now: datetime) -> str | None:
    """The next notice/transition due for this subscription, or None."""
    end = datetime.fromisoformat(str(sub["current_period_end"]).replace("Z", "+00:00"))
    rank = _RANK.get(sub.get("lifecycle_notice"), 0)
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


def compose(step: str, name: str, locale: str, site: str) -> tuple[str, str]:
    he = locale == "he"
    texts = {
        "d23": (
            (f"נשארו 7 ימים לתקופת הניסיון של {name}", f"תקופת הניסיון החינמית של {name} מסתיימת בעוד כשבוע. כדי שהתפריט ימשיך להיות באוויר, השיבו למייל הזה ונעביר אתכם לתוכנית בתשלום."),
            (f"7 days left in {name}'s trial", f"The free trial of {name} ends in about a week. To keep your menu live, just reply to this email and we'll move you to a paid plan."),
        ),
        "d28": (
            (f"נשארו יומיים לתקופת הניסיון של {name}", f"תקופת הניסיון של {name} מסתיימת בעוד יומיים. השיבו למייל הזה כדי להמשיך."),
            (f"2 days left in {name}'s trial", f"The trial of {name} ends in two days. Reply to this email to continue."),
        ),
        "ended": (
            (f"תקופת הניסיון של {name} הסתיימה: התפריט יוסר בעוד שבוע", f"תקופת הניסיון הסתיימה. התפריט של {name} עדיין באוויר במשך שבוע, אבל העריכה נעולה. השיבו למייל הזה כדי לעבור לתוכנית בתשלום, ואחרת התפריט יוסר מהאוויר בעוד 7 ימים. הנתונים שלכם יישמרו."),
            (f"{name}'s trial ended: the menu goes offline in a week", f"The trial has ended. The menu of {name} stays live for one week but editing is locked. Reply to this email to move to a paid plan, otherwise the menu goes offline in 7 days. Your data is kept."),
        ),
        "offline": (
            (f"התפריט של {name} הוסר מהאוויר", f"התפריט של {name} כבוי מאז שהסתיים שבוע החסד. הנתונים נשמרים, והשיבו למייל הזה כדי להחזיר אותו לאוויר."),
            (f"{name}'s menu is now offline", f"The menu of {name} was taken offline after the grace week. Your data is kept; reply to this email to bring it back."),
        ),
    }
    he_t, en_t = texts[step]
    subject, body = he_t if he else en_t
    return subject, f"{body}\n\n{site}"


async def run_lifecycle(
    store: LifecycleStore, send: Sender, now: datetime, site: str = "https://tafrito.com"
) -> dict[str, int]:
    counts = {"d23": 0, "d28": 0, "ended": 0, "offline": 0, "errors": 0}
    for sub in await store.open_trials():
        step = decide(sub, now)
        if step is None:
            continue
        try:
            fields: dict[str, Any] = {"lifecycle_notice": step}
            if step == "ended":
                fields["status"] = "grace"
            if step == "offline":
                fields["status"] = "expired"
                await store.set_restaurant_active(sub["restaurant_id"], False)
            await store.update_subscription(sub["id"], fields)
            rest = sub["restaurant"]
            locale = str((rest.get("settings") or {}).get("default_locale") or "en")
            locale = (await store.owner_locale(sub["restaurant_id"])) or locale
            subject, body = compose(step, rest["name"], locale, site)
            emails = await store.owner_emails(sub["restaurant_id"])
            counts[step] += 1
            if emails:
                try:
                    await send(emails, subject, body)
                except Exception:
                    # State is already recorded: a lost reminder is better than a duplicate.
                    logger.exception("Lifecycle email %s failed for %s", step, rest.get("slug"))
                    counts["errors"] += 1
        except Exception:
            logger.exception("Trial lifecycle step %s failed for subscription %s", step, sub.get("id"))
            counts["errors"] += 1
    return counts
