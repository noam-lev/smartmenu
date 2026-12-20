/**
 * The currencies a restaurant can price in: active ISO 4217 codes. Mirrors
 * backend/core/currencies.py; tests/unit/currencies.test.ts keeps them identical.
 */
export const CURRENCY_CODES = [
  "AED", "AFN", "ALL", "AMD", "ANG", "AOA", "ARS", "AUD", "AWG", "AZN", "BAM", "BBD",
  "BDT", "BGN", "BHD", "BIF", "BMD", "BND", "BOB", "BRL", "BSD", "BTN", "BWP", "BYN",
  "BZD", "CAD", "CDF", "CHF", "CLP", "CNY", "COP", "CRC", "CUP", "CVE", "CZK", "DJF",
  "DKK", "DOP", "DZD", "EGP", "ERN", "ETB", "EUR", "FJD", "FKP", "GBP", "GEL", "GHS",
  "GIP", "GMD", "GNF", "GTQ", "GYD", "HKD", "HNL", "HTG", "HUF", "IDR", "ILS", "INR",
  "IQD", "IRR", "ISK", "JMD", "JOD", "JPY", "KES", "KGS", "KHR", "KMF", "KPW", "KRW",
  "KWD", "KYD", "KZT", "LAK", "LBP", "LKR", "LRD", "LSL", "LYD", "MAD", "MDL", "MGA",
  "MKD", "MMK", "MNT", "MOP", "MRU", "MUR", "MVR", "MWK", "MXN", "MYR", "MZN", "NAD",
  "NGN", "NIO", "NOK", "NPR", "NZD", "OMR", "PAB", "PEN", "PGK", "PHP", "PKR", "PLN",
  "PYG", "QAR", "RON", "RSD", "RUB", "RWF", "SAR", "SBD", "SCR", "SDG", "SEK", "SGD",
  "SHP", "SLE", "SOS", "SRD", "SSP", "STN", "SYP", "SZL", "THB", "TJS", "TMT", "TND",
  "TOP", "TRY", "TTD", "TWD", "TZS", "UAH", "UGX", "USD", "UYU", "UZS", "VES", "VND",
  "VUV", "WST", "XAF", "XCD", "XOF", "XPF", "YER", "ZAR", "ZMW", "ZWL",
] as const;

export type CurrencyCode = (typeof CURRENCY_CODES)[number];

const CODE_SET: ReadonlySet<string> = new Set(CURRENCY_CODES);

export function isCurrencyCode(value: unknown): value is CurrencyCode {
  return typeof value === "string" && CODE_SET.has(value);
}

/** "Israeli New Shekel (ILS)" in the visitor's language; the code alone where names are unavailable. */
export function currencyLabel(code: string, locale = "en"): string {
  try {
    const name = new Intl.DisplayNames([locale], { type: "currency" }).of(code);
    return name && name !== code ? `${name} (${code})` : code;
  } catch {
    return code;
  }
}

/** The narrow symbol of a currency ("$", "₪", "€"), or the code when it has none. */
export function currencySymbol(code: string, locale = "en"): string {
  try {
    const part = new Intl.NumberFormat(locale, { style: "currency", currency: code, currencyDisplay: "narrowSymbol" })
      .formatToParts(0)
      .find((p) => p.type === "currency");
    return part?.value ?? code;
  } catch {
    return code;
  }
}

/** Currency per country (region subtag of a browser language, or an IANA timezone's country). */
const REGION_CURRENCY: Record<string, CurrencyCode> = {
  IL: "ILS", US: "USD", CA: "CAD", GB: "GBP", AU: "AUD", NZ: "NZD", JP: "JPY", CN: "CNY", HK: "HKD",
  TW: "TWD", KR: "KRW", IN: "INR", SG: "SGD", MY: "MYR", TH: "THB", VN: "VND", ID: "IDR", PH: "PHP",
  PK: "PKR", BD: "BDT", LK: "LKR", NP: "NPR", AE: "AED", SA: "SAR", QA: "QAR", KW: "KWD", BH: "BHD",
  OM: "OMR", JO: "JOD", LB: "LBP", EG: "EGP", MA: "MAD", DZ: "DZD", TN: "TND", NG: "NGN", GH: "GHS",
  KE: "KES", ZA: "ZAR", TZ: "TZS", UG: "UGX", ET: "ETB", TR: "TRY", RU: "RUB", UA: "UAH", BY: "BYN",
  KZ: "KZT", GE: "GEL", AM: "AMD", AZ: "AZN", UZ: "UZS", PL: "PLN", CZ: "CZK", HU: "HUF", RO: "RON",
  BG: "BGN", RS: "RSD", CH: "CHF", NO: "NOK", SE: "SEK", DK: "DKK", IS: "ISK", MX: "MXN", BR: "BRL",
  AR: "ARS", CL: "CLP", CO: "COP", PE: "PEN", UY: "UYU", PY: "PYG", BO: "BOB", VE: "VES", CR: "CRC",
  GT: "GTQ", DO: "DOP", CU: "CUP", JM: "JMD", PA: "PAB",
  // Euro area
  AT: "EUR", BE: "EUR", CY: "EUR", DE: "EUR", EE: "EUR", ES: "EUR", FI: "EUR", FR: "EUR", GR: "EUR",
  HR: "EUR", IE: "EUR", IT: "EUR", LT: "EUR", LU: "EUR", LV: "EUR", MT: "EUR", NL: "EUR", PT: "EUR",
  SI: "EUR", SK: "EUR",
};

const TIMEZONE_REGION: Record<string, string> = {
  "Asia/Jerusalem": "IL", "Asia/Tel_Aviv": "IL", "Asia/Dubai": "AE", "Asia/Riyadh": "SA", "Asia/Tokyo": "JP",
  "Asia/Seoul": "KR", "Asia/Shanghai": "CN", "Asia/Kolkata": "IN", "Asia/Bangkok": "TH", "Asia/Singapore": "SG",
  "Europe/London": "GB", "Europe/Paris": "FR", "Europe/Berlin": "DE", "Europe/Madrid": "ES", "Europe/Rome": "IT",
  "Europe/Amsterdam": "NL", "Europe/Moscow": "RU", "Europe/Istanbul": "TR", "Europe/Warsaw": "PL",
  "Europe/Athens": "GR", "Europe/Lisbon": "PT", "Africa/Cairo": "EG", "Africa/Johannesburg": "ZA",
  "America/New_York": "US", "America/Chicago": "US", "America/Denver": "US", "America/Los_Angeles": "US",
  "America/Toronto": "CA", "America/Mexico_City": "MX", "America/Sao_Paulo": "BR",
  "America/Argentina/Buenos_Aires": "AR", "Australia/Sydney": "AU", "Pacific/Auckland": "NZ",
};

/**
 * A suggested default currency from the browser's languages (region subtag, "he-IL" -> ILS) and
 * timezone. Only a suggestion: the owner can always change it. Falls back to USD.
 */
export function suggestCurrency(
  languages: readonly string[] = [],
  timeZone?: string,
): CurrencyCode {
  for (const tag of languages) {
    const region = tag.split("-").find((part, i) => i > 0 && /^[A-Za-z]{2}$/.test(part))?.toUpperCase();
    if (region && REGION_CURRENCY[region]) return REGION_CURRENCY[region];
  }
  const tzRegion = timeZone ? TIMEZONE_REGION[timeZone] : undefined;
  if (tzRegion && REGION_CURRENCY[tzRegion]) return REGION_CURRENCY[tzRegion];
  return "USD";
}
