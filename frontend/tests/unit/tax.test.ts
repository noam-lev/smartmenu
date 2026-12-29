import { describe, expect, it } from "vitest";

import { addedTax } from "@/lib/tax";

describe("addedTax", () => {
  it("adds nothing unless the owner turned it on", () => {
    for (const settings of [undefined, null, {}, { mode: "none", rate: 18 }, { mode: "inclusive", rate: 18 }]) {
      expect(addedTax(100, settings, "ILS", "Tax")).toBeNull();
    }
  });

  it("adds the rate on top of the prices, rounded like the server", () => {
    expect(addedTax(42, { mode: "exclusive", rate: 18, label: "VAT" }, "ILS", "Tax")).toEqual({
      label: "VAT", rate: 18, amount: 7.56, total: 49.56,
    });
    expect(addedTax(10.25, { mode: "exclusive", rate: 10 }, "USD", "Tax")).toMatchObject({ label: "Tax", amount: 1.03, total: 11.28 });
    expect(addedTax(999, { mode: "exclusive", rate: 10 }, "JPY", "Tax")).toMatchObject({ amount: 100, total: 1099 });
  });
});
