import type { DraftItem, ScanFlag } from "./onboardingApi";

const PRICE_FLAGS: ScanFlag[] = ["price_missing", "price_unclear", "price_outlier", "duplicate"];
const NAME_FLAGS: ScanFlag[] = ["name_unclear", "single_read", "duplicate"];

/** What to show on a dish: the scan's flags, plus a named dish that has no price yet. */
export function itemFlags(item: DraftItem): ScanFlag[] {
  const flags = item.flags ?? [];
  const unpriced = item.sizes?.length ? item.sizes.some((s) => !s.price) : !item.base_price;
  if (item.name.trim() && unpriced && !flags.includes("price_missing") && !flags.includes("price_unclear")) {
    return [...flags, "price_missing"];
  }
  return flags;
}

/** The owner typed a price or name, so the doubts about that field are settled. */
export function clearFlags(item: DraftItem, field: "price" | "name"): DraftItem {
  if (!item.flags?.length) return item;
  const settled = field === "price" ? PRICE_FLAGS : NAME_FLAGS;
  return { ...item, flags: item.flags.filter((f) => !settled.includes(f)) };
}
