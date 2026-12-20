import { describe, expect, it } from "vitest";
import { formatCurrency } from "../../utils/currency";

describe("formatCurrency", () => {
  it("formats with the currency's own symbol", () => {
    expect(formatCurrency(40, "USD", "en")).toBe("$40");
    expect(formatCurrency(40, "usd", "en")).toBe("$40");
    expect(formatCurrency(40, "EUR", "en")).toBe("€40");
  });

  it("puts the symbol where the locale expects it", () => {
    expect(formatCurrency(40, "ILS", "he")).toBe("40 ₪");
  });

  it("keeps fractions only when needed", () => {
    expect(formatCurrency(55.5, "USD", "en")).toBe("$55.50");
    expect(formatCurrency(55, "USD", "en")).toBe("$55");
  });

  it("falls back to the code for an unknown currency", () => {
    expect(formatCurrency(40, "ZZZ", "en")).toBe("40 ZZZ");
  });
});
