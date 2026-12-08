import { describe, expect, it } from "vitest";
import { formatCurrency } from "../../utils/currency";

describe("formatCurrency", () => {
  it("uses the currency symbol for known codes and the code otherwise", () => {
    expect(formatCurrency(40, "ILS")).toBe("40 ₪");
    expect(formatCurrency(40, "usd")).toBe("40 $");
    expect(formatCurrency(40, "CHF")).toBe("40 CHF");
  });

  // KNOWN ISSUE: amounts are rounded to whole units, so a 55.5 price the owner
  // typed is shown to the diner as 56. `fails` flips to an error once fixed.
  it.fails("shows fractional prices exactly as the owner entered them", () => {
    expect(formatCurrency(55.5, "ILS")).toContain("55.5");
  });
});
