"""Currencies a restaurant can price in: a short closed list: the main currencies where our 15 languages are spoken, plus ILS (single source of truth).
To offer another currency, add its ISO 4217 code here and in the frontend list. A restaurant that already has a
currency outside the list keeps it and it still displays correctly; it just is not offered in the pickers.

The frontend mirrors this list in `frontend/lib/currencies.ts`; a test keeps them identical.
A currency is a setting of the restaurant, independent of the menu language.
"""

from __future__ import annotations

from typing import Final

CURRENCIES: Final[tuple[str, ...]] = tuple(
    """
    USD EUR GBP ILS CAD AUD NZD CHF MXN ARS COP CLP BRL
    RUB UAH TRY CNY HKD JPY KRW INR AED SAR EGP
    """.split()
)
SUPPORTED_CURRENCIES: Final[frozenset[str]] = frozenset(CURRENCIES)
DEFAULT_CURRENCY: Final[str] = "USD"


def normalize_currency(value: object) -> str | None:
    """The upper-cased code when it is a supported currency, else None."""
    if isinstance(value, str):
        code = value.strip().upper()
        if code in SUPPORTED_CURRENCIES:
            return code
    return None
