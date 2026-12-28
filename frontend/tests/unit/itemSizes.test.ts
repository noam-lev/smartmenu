import { describe, expect, it } from "vitest";
import { cardPrice, resolveVariantPrice, sizeName } from "../../lib/itemPricing";
import { itemFlags } from "../../lib/scanFlags";

const item = {
  base_price: 10,
  variants: [
    { id: "s", name: "Small", price: 10 },
    { id: "l", name: "Large", price: 18, translations: { he: { name: "גדול" } } },
  ],
};

describe("dish sizes", () => {
  it("shows 'from' the cheapest and bills the chosen size", () => {
    expect(cardPrice(item)).toEqual({ price: 10, isFrom: true });
    expect(cardPrice({ base_price: 12, variants: [] })).toEqual({ price: 12, isFrom: false });
    expect(resolveVariantPrice(item)).toBe(10);
    expect(resolveVariantPrice(item, "l")).toBe(18);
    expect(sizeName(item, "l", "he")).toBe("גדול");
  });

  it("flags a scanned size that has no price", () => {
    const size = (price: number) => ({ name: "x", price, translations: {} });
    const draft = { name: "Bureka", description: null, base_price: 10, translations: {} };
    expect(itemFlags({ ...draft, sizes: [size(10), size(0)] })).toEqual(["price_missing"]);
    expect(itemFlags({ ...draft, sizes: [size(10), size(18)] })).toEqual([]);
  });
});
