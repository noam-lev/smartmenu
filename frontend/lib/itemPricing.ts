import type { Locale, MenuItem } from "../types/menu";
import { getLocalizedText } from "../utils/i18n";

/**
 * Price the diner sees/pays for an item.
 * Owners edit `base_price` only, so for items with zero or one variant
 * (a single "Regular" variant is just a mirror of the base price) the base
 * price is authoritative. With several variants (sizes) the chosen one is used, by default the first (cheapest).
 */
export function resolveVariantPrice(
  item: Pick<MenuItem, "base_price" | "variants">,
  variantId?: string,
): number {
  const variants = item.variants ?? [];
  if (variants.length > 1) {
    const chosen = variants.find((v) => v.id === variantId) ?? variants[0];
    return chosen.price ?? item.base_price;
  }
  return item.base_price;
}

/** The price on the menu card: with sizes at different prices it is the cheapest, marked "from". */
export function cardPrice(
  item: Pick<MenuItem, "base_price" | "variants">,
): { price: number; isFrom: boolean } {
  const prices = (item.variants ?? []).map((v) => v.price);
  if (prices.length > 1) {
    const min = Math.min(...prices);
    return { price: min, isFrom: Math.max(...prices) > min };
  }
  return { price: item.base_price, isFrom: false };
}

/** The chosen size's name for the cart, only for a dish that has sizes. */
export function sizeName(item: Pick<MenuItem, "variants">, variantId: string, locale: Locale): string | undefined {
  const variants = item.variants ?? [];
  const chosen = variants.length > 1 ? variants.find((v) => v.id === variantId) : undefined;
  return chosen ? getLocalizedText(chosen, "name", locale) : undefined;
}
