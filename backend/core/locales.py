"""The closed list of languages a restaurant can operate in (single source of truth).

The frontend mirrors this list in `frontend/lib/locales.ts`; a test keeps the codes in sync.
Order is the order shown in language pickers.
"""

from __future__ import annotations

from typing import Final

# code -> right-to-left?
LOCALES: Final[dict[str, bool]] = {
    "en": False,
    "he": True,
    "ar": True,
    "ru": False,
    "es": False,
    "fr": False,
    "de": False,
    "it": False,
    "pt": False,
    "tr": False,
    "zh": False,
    "ja": False,
    "ko": False,
    "hi": False,
    "uk": False,
}

SUPPORTED_LOCALES: Final[frozenset[str]] = frozenset(LOCALES)
FALLBACK_LOCALE: Final[str] = "en"


def is_supported_locale(value: object) -> bool:
    return isinstance(value, str) and value.strip().lower() in SUPPORTED_LOCALES


def clean_locale_list(raw: object) -> list[str]:
    """Lower-cased, de-duplicated, known codes only, in the given order."""
    out: list[str] = []
    if isinstance(raw, (list, tuple)):
        for entry in raw:
            if isinstance(entry, str):
                code = entry.strip().lower()
                if code in SUPPORTED_LOCALES and code not in out:
                    out.append(code)
    return out


class LanguageLimitError(ValueError):
    """A restaurant tried to operate in more languages than its plan allows."""

    def __init__(self, limit: int) -> None:
        super().__init__(f"This plan allows up to {limit} languages.")
        self.limit = limit


# Free and starter restaurants operate in up to two languages; pro and above, in all of them.
_LANGUAGE_LIMIT_BY_TIER: Final[dict[str, int]] = {"free": 2, "starter": 2}


def max_languages_for_tier(plan_tier: str) -> int:
    return _LANGUAGE_LIMIT_BY_TIER.get(plan_tier.strip().lower(), len(LOCALES))


def restaurant_languages(settings: object, fallback_default: str = FALLBACK_LOCALE) -> tuple[str, list[str]]:
    """(default language, all languages with the default first) from restaurants.settings."""
    data = settings if isinstance(settings, dict) else {}
    default = data.get("default_locale")
    default = default.strip().lower() if isinstance(default, str) else ""
    if default not in SUPPORTED_LOCALES:
        default = fallback_default
    others = [c for c in clean_locale_list(data.get("supported_locales")) if c != default]
    return default, [default, *others]
