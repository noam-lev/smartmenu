"""Currencies a restaurant can price in: the active ISO 4217 codes (single source of truth).

The frontend mirrors this list in `frontend/lib/currencies.ts`; a test keeps them identical.
A currency is a setting of the restaurant, independent of the menu language.
"""

from __future__ import annotations

from typing import Final

CURRENCIES: Final[tuple[str, ...]] = tuple(
    """
    AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB BRL BSD BTN BWP BYN
    BZD CAD CDF CHF CLP CNY COP CRC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS
    GIP GMD GNF GTQ GYD HKD HNL HTG HUF IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW
    KWD KYD KZT LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR MWK MXN MYR MZN NAD
    NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD
    SHP SLE SOS SRD SSP STN SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD UYU UZS VES VND
    VUV WST XAF XCD XOF XPF YER ZAR ZMW ZWL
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
