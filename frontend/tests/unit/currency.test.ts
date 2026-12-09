import { describe, expect, it } from "vitest";
import { formatCurrency } from "../../utils/currency";

describe("formatCurrency", () => {
  it("uses the currency symbol for known codes and the code otherwise", () => {
    expect(formatCurrency(40, "ILS")).toBe("40 ₪");
    expect(formatCurrency(40, "usd")).toBe("40 $");
    expect(formatCurrency(40, "CHF")).toBe("40 CHF");
  });

  it("shows fractional prices with two decimals and whole prices cleanly", () => {
    expect(formatCurrency(55.5, "ILS")).toBe("55.50 ₪");
    expect(formatCurrency(55.555, "USD")).toBe("55.56 $");
    expect(formatCurrency(55, "ILS")).toBe("55 ₪");
  });
});
