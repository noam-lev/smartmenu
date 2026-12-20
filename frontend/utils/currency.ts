let knownCodes: ReadonlySet<string> | null = null;
/** Any real ISO currency formats, even one outside the restaurant picker's short list. */
function isKnownCurrency(code: string): boolean {
  if (!knownCodes) {
    try {
      knownCodes = new Set(Intl.supportedValuesOf("currency"));
    } catch {
      knownCodes = new Set();
    }
  }
  return knownCodes.size === 0 ? /^[A-Z]{3}$/.test(code) : knownCodes.has(code);
}

/**
 * A price in the restaurant's currency, written the way the display language writes it
 * ("40 ₪" in Hebrew, "$40" in English, "40 €" in French; no decimals for whole amounts).
 * Unknown codes fall back to "40 CODE".
 */
export function formatCurrency(amount: number, currencyCode = "USD", locale = "en"): string {
  const code = currencyCode.toUpperCase();
  const rounded = Math.round(amount * 100) / 100;
  if (!isKnownCurrency(code)) {
    return `${Number.isInteger(rounded) ? rounded : rounded.toFixed(2)} ${code}`;
  }
  try {
    return new Intl.NumberFormat(locale, {
      style: "currency",
      currency: code,
      currencyDisplay: "narrowSymbol",
      minimumFractionDigits: Number.isInteger(rounded) ? 0 : undefined,
    })
      .format(rounded)
      .replace(/\u00a0/g, " ")
      .replace(/[\u200e\u200f]/g, "");
  } catch {
    return `${rounded} ${code}`;
  }
}
