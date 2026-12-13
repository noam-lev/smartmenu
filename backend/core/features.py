"""SaaS plan tiers and feature-flag definitions."""

from typing import Final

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
    # Decision 14: these three are enterprise features.
    "custom_domain": "enterprise",
    "advanced_analytics": "enterprise",
    "multi_menu": "enterprise",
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
NEW_RESTAURANT_NOINDEX_DAYS: Final[int] = 14
# Menu parses (GPT-4o) per account before any paid plan, in total.
UNPAID_PARSES_TOTAL: Final[int] = 2
# After a paid plan: per account per day.
PAID_PARSES_PER_DAY: Final[int] = 5
PARSES_PER_IP_PER_DAY: Final[int] = 10
# Cost circuit breaker for the whole platform.
GLOBAL_PARSES_PER_DAY: Final[int] = 300
MAX_OPEN_DRAFTS: Final[int] = 3
SLUG_CHECKS_PER_MINUTE: Final[int] = 30
MAX_PARSE_PAGES: Final[int] = 7
MEDIA_UPLOADS_PER_DAY: Final[int] = 200
MAX_UPLOAD_BYTES: Final[int] = 10 * 1024 * 1024
STALE_PARSE_MINUTES: Final[int] = 5

# Per-restaurant limits by tier (enforcement beyond onboarding comes with billing).
PLAN_LIMITS: Final[dict[str, dict[str, int | None]]] = {
    "free": {"max_items": 300, "parses_per_month": None, "max_menus": 1},
    "starter": {"max_items": 300, "parses_per_month": 5, "max_menus": 1},
    "pro": {"max_items": 1000, "parses_per_month": 15, "max_menus": 1},
    "enterprise": {"max_items": None, "parses_per_month": 30, "max_menus": 10},
}


def max_menus_for_tier(plan_tier: str) -> int:
    """How many menus a restaurant on this tier may have (unknown tiers get the free limit)."""
    limits = PLAN_LIMITS.get(plan_tier.strip().lower(), PLAN_LIMITS[DEFAULT_PLAN_TIER])
    return int(limits["max_menus"] or 1)
