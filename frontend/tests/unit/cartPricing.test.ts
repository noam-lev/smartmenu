import { describe, expect, it } from "vitest";
import { buildConfigKey, computeLineTotal, computeUnitPrice } from "../../lib/cart";

describe("cart pricing", () => {
  it("adds modifier deltas to the item price", () => {
    expect(computeUnitPrice(40, [{ priceDelta: 5 }, { priceDelta: 2.5 }])).toBe(47.5);
  });

  it("allows negative deltas and no modifiers", () => {
    expect(computeUnitPrice(40, [{ priceDelta: -3 }])).toBe(37);
    expect(computeUnitPrice(40, [])).toBe(40);
  });

  it("treats non-finite numbers as 0 instead of producing NaN", () => {
    expect(computeUnitPrice(Number.NaN, [{ priceDelta: 5 }])).toBe(5);
    expect(computeUnitPrice(10, [{ priceDelta: Number.NaN }])).toBe(10);
  });

  it("multiplies by quantity and ignores invalid quantities", () => {
    expect(computeLineTotal(12.5, 3)).toBe(37.5);
    expect(computeLineTotal(12.5, 0)).toBe(0);
    expect(computeLineTotal(12.5, -2)).toBe(0);
    expect(computeLineTotal(12.5, Number.NaN)).toBe(0);
  });

  it("merges identical configurations regardless of option order", () => {
    const a = buildConfigKey("item", "v1", [{ optionId: "b" }, { optionId: "a" }]);
    const b = buildConfigKey("item", "v1", [{ optionId: "a" }, { optionId: "b" }]);
    expect(a).toBe(b);
  });

  it("splits lines that differ by variant or options", () => {
    const base = buildConfigKey("item", "v1", [{ optionId: "a" }]);
    expect(buildConfigKey("item", "v2", [{ optionId: "a" }])).not.toBe(base);
    expect(buildConfigKey("item", "v1", [{ optionId: "b" }])).not.toBe(base);
  });
});
