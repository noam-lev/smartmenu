import { describe, expect, it } from "vitest";
import { clearFlags, itemFlags } from "../../lib/scanFlags";
import type { DraftItem } from "../../lib/onboardingApi";

const item = (over: Partial<DraftItem>): DraftItem => ({
  name: "Hummus",
  description: null,
  base_price: 30,
  translations: {},
  ...over,
});

describe("scan flags", () => {
  it("marks a named dish without a price", () => {
    expect(itemFlags(item({ base_price: 0 }))).toEqual(["price_missing"]);
    expect(itemFlags(item({ base_price: 0, name: "" }))).toEqual([]);
    expect(itemFlags(item({ base_price: 0, flags: ["price_unclear"] }))).toEqual(["price_unclear"]);
  });

  it("clears only the doubts about the edited field", () => {
    const doubtful = item({ flags: ["price_unclear", "name_unclear"] });
    expect(clearFlags(doubtful, "price").flags).toEqual(["name_unclear"]);
    expect(clearFlags(doubtful, "name").flags).toEqual(["price_unclear"]);
  });
});
