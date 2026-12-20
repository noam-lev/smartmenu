import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { CURRENCY_CODES, isCurrencyCode, suggestCurrency } from "../../lib/currencies";

describe("currency list", () => {
  it("matches the backend list", () => {
    const src = readFileSync(resolve(__dirname, "../../../backend/core/currencies.py"), "utf8");
    const body = src.slice(src.indexOf("tuple("));
    const backend = [...body.matchAll(/\b[A-Z]{3}\b/g)].map((x) => x[0]);
    expect([...CURRENCY_CODES].sort()).toEqual([...new Set(backend)].sort());
    expect(CURRENCY_CODES.length).toBe(24);
  });

  it("validates codes", () => {
    expect(isCurrencyCode("USD")).toBe(true);
    expect(isCurrencyCode("XXX")).toBe(false);
  });

  it("suggests a currency from language and time zone", () => {
    expect(suggestCurrency(["en-GB"], "Europe/London")).toBe("GBP");
    expect(suggestCurrency(["he-IL"], "Asia/Jerusalem")).toBe("ILS");
    expect(suggestCurrency(["xx"], "Nowhere/Land")).toBe("USD");
  });
});

describe("currency outside the list", () => {
  it("is still offered and formatted for an existing restaurant", async () => {
    const { currencyOptions } = await import("../../lib/currencies");
    const { formatCurrency } = await import("../../utils/currency");
    expect(currencyOptions("HUF")[0]).toBe("HUF");
    expect(currencyOptions("usd")).not.toContain("usd");
    expect(formatCurrency(1500, "HUF", "en")).toContain("1,500");
  });
});
