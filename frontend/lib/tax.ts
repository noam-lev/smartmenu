/** Tax the owner chose to add on top of the menu prices. Off unless they turned it on. */

export type AddedTax = { label: string; rate: number; amount: number; total: number };

const ZERO_DECIMAL = new Set(["JPY", "KRW", "CLP"]);

export function addedTax(subtotal: number, settings: unknown, currency: string, fallbackLabel: string): AddedTax | null {
  const tax = settings as { mode?: unknown; rate?: unknown; label?: unknown } | null | undefined;
  if (tax?.mode !== "exclusive" || typeof tax.rate !== "number" || !(tax.rate > 0)) return null;
  const unit = ZERO_DECIMAL.has(currency) ? 1 : 100;
  // Half-up like the server, which computes the amount that is stored.
  const amount = Math.round((subtotal * tax.rate * unit) / 100 + 1e-7) / unit;
  return {
    label: typeof tax.label === "string" && tax.label ? tax.label : fallbackLabel,
    rate: tax.rate,
    amount,
    total: Math.round((subtotal + amount) * unit) / unit,
  };
}
