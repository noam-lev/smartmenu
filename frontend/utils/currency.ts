const CURRENCY_SYMBOLS: Record<string, string> = {
  ILS: "\u20aa",
  USD: "$",
  EUR: "\u20ac",
  GBP: "\u00a3",
  HUF: "Ft",
};

export function formatCurrency(amount: number, currencyCode = "ILS"): string {
  const code = currencyCode.toUpperCase();
  const rounded = Math.round(amount * 100) / 100;
  const value = Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(2);
  const symbol = CURRENCY_SYMBOLS[code];
  if (symbol) return `${value} ${symbol}`;
  return `${value} ${code}`;
}