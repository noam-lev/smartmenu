"""SaaS plan tiers and feature-flag definitions."""

from typing import Final

from core.locales import LOCALES

TIER_HIERARCHY: Final[dict[str, int]] = {
    "free": 0,
    "starter": 1,
    "pro": 2,
    "enterprise": 3,
}

DEFAULT_PLAN_TIER: Final[str] = "free"
DEFAULT_SUBSCRIPTION_STATUS: Final[str] = "none"

# Map feature names to the minimum tier required.
FEATURE_FLAGS: Final[dict[str, str]] = {
    # Decision 14: custom domain and advanced analytics are enterprise features.
    "custom_domain": "enterprise",
    "advanced_analytics": "enterprise",
    # Several menus: Pro and up (decision 16 originally said enterprise only; changed 2026-12-20).
    "multi_menu": "pro",
    # Diner cart, orders screen and waiter call (free trials too, see platform flags).
    "ordering": "pro",
    # Diners paying online (not built yet).
    "online_payment": "enterprise",
}


def tier_level(plan_tier: str) -> int:
    return TIER_HIERARCHY.get(plan_tier.strip().lower(), 0)


def required_tier_for_feature(feature_name: str) -> str:
    try:
        return FEATURE_FLAGS[feature_name]
    except KeyError as exc:
        raise KeyError(f"Unknown feature flag: {feature_name}") from exc


def plan_meets_feature(plan_tier: str, feature_name: str) -> bool:
    required = required_tier_for_feature(feature_name)
    return tier_level(plan_tier) >= tier_level(required)


# --- self-signup quotas (stage 6) ----------------------------------------------------
TRIAL_DAYS: Final[int] = 30
# With a card added during the free trial, the first charge is this many days after the restaurant was created.
CARD_TRIAL_DAYS: Final[int] = 60
NEW_RESTAURANT_NOINDEX_DAYS: Final[int] = 14
# Menu scans per account (PLAN_LIMITS, superadmin-editable). On the free tier "max_scans" is a
# lifetime total. On paid tiers it is per day, and "max_scans_month" also caps any 30 days.
SCAN_MONTH_DAYS: Final[int] = 30
PARSES_PER_IP_PER_DAY: Final[int] = 10
# A failed or empty scan is not charged to the plan, but it still cost model calls, so it counts
# toward the IP and platform caps above and toward this per-account one (IPs can be rotated).
FAILED_SCANS_PER_ACCOUNT_PER_DAY: Final[int] = 10
# Cost circuit breaker for the whole platform.
GLOBAL_PARSES_PER_DAY: Final[int] = 300
MAX_OPEN_DRAFTS: Final[int] = 3
SLUG_CHECKS_PER_MINUTE: Final[int] = 30
MAX_PARSE_PAGES: Final[int] = 7
MEDIA_UPLOADS_PER_DAY: Final[int] = 200
# Banner, logo and dish photos of a live restaurant.
RESTAURANT_UPLOADS_PER_DAY: Final[int] = 300
MAX_UPLOAD_BYTES: Final[int] = 10 * 1024 * 1024
STALE_PARSE_MINUTES: Final[int] = 10

# Per-restaurant limits by tier (enforcement beyond onboarding comes with billing).
# "max_waiters": 0 = the plan has no waiters. Enterprise is sold as unlimited; its number is
# only a cap against using the invite mail for spam.
PLAN_LIMITS: Final[dict[str, dict[str, int | None]]] = {
    "free": {"max_scans": 2, "max_scans_month": 2, "max_items": 150, "max_categories": 25, "max_menus": 1, "max_languages": 2, "max_translations": 200, "max_waiters": 5},
    "starter": {"max_scans": 5, "max_scans_month": 20, "max_items": 300, "max_categories": 40, "max_menus": 1, "max_languages": 2, "max_translations": 200, "max_waiters": 0},
    "pro": {"max_scans": 10, "max_scans_month": 40, "max_items": 1000, "max_categories": 80, "max_menus": 3, "max_languages": len(LOCALES), "max_translations": 500, "max_waiters": 10},
    "enterprise": {"max_scans": 20, "max_scans_month": 100, "max_items": 3000, "max_categories": 200, "max_menus": 10, "max_languages": len(LOCALES), "max_translations": 2000, "max_waiters": 100},
}

# Automatic (AI) translation of a live restaurant's menu is a Pro-and-up feature. The sign-up wizard
# translates before the account has any plan, so it is limited by the daily cap only.
AUTO_TRANSLATE_MIN_TIER: Final[str] = "pro"
# "max_translations" counts translated names/descriptions (one dish or category into one language = 1)
# per restaurant (per account in the wizard) in a rolling 24 hours.


def can_auto_translate(plan_tier: str) -> bool:
    return tier_level(plan_tier) >= tier_level(AUTO_TRANSLATE_MIN_TIER)


def scan_period(plan_tier: str) -> str:
    """"total" (lifetime) on the free tier, "day" on paid tiers."""
    return "total" if tier_level(plan_tier) == 0 else "day"


# --- limits the superadmin can change at runtime ---------------------------------------
# Stored as overrides of PLAN_LIMITS in platform_settings (key "plan_limits"); the code values
# above are the defaults when nothing is stored. Only limits that are actually enforced.
EDITABLE_LIMITS: Final[tuple[str, ...]] = ("max_items", "max_categories", "max_scans", "max_scans_month", "max_translations", "max_waiters", "max_menus", "max_languages")
MAX_LIMIT_VALUE: Final[int] = 100_000


def limit_is_editable(plan_tier: str, key: str) -> bool:
    """A menu count means nothing on a plan without the several-menus feature."""
    return key != "max_menus" or plan_meets_feature(plan_tier, "multi_menu")


def clean_limit_overrides(raw: object) -> dict[str, dict[str, int]]:
    """Keep only known tiers, editable keys and sane positive integers (drops the rest)."""
    out: dict[str, dict[str, int]] = {}
    if not isinstance(raw, dict):
        return out
    for tier, limits in raw.items():
        if tier not in PLAN_LIMITS or not isinstance(limits, dict):
            continue
        for key in EDITABLE_LIMITS:
            if not limit_is_editable(tier, key):
                continue
            value = limits.get(key)
            if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= MAX_LIMIT_VALUE:
                out.setdefault(tier, {})[key] = value
    return out


def effective_limit(plan_tier: str, key: str, overrides: dict[str, dict[str, int]]) -> int:
    tier = plan_tier.strip().lower()
    if tier not in PLAN_LIMITS:
        tier = DEFAULT_PLAN_TIER
    value = overrides.get(tier, {}).get(key)
    if value is None:
        value = PLAN_LIMITS[tier][key]
    return int(value)  # type: ignore[arg-type]
