import type { MenuItem } from "../types/menu";

/**
 * Price the diner sees/pays for an item.
 * Owners edit `base_price` only, so for items with zero or one variant
 * (a single "Regular" variant is just a mirror of the base price) the base
 * price is authoritative. With several variants (sizes) the first one is used.
 */
export function resolveVariantPrice(
  item: Pick<MenuItem, "base_price" | "variants">,
): number {
  const variants = item.variants ?? [];
  if (variants.length > 1) {
    return variants[0].price ?? item.base_price;
  }
  return item.base_price;
}
