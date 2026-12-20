import { describe, expect, it } from "vitest";
import { countMissing, findMissingTexts } from "../../lib/missingTranslations";
import type { MenuCategory } from "../../types/menu";

const item = (id: string, name: string, translations: MenuCategory["items"][number]["translations"] = {}) =>
  ({ id, name, description: "", base_price: 1, is_available: true, image_url: null, variants: [], upsell_rules: [], translations }) as MenuCategory["items"][number];

describe("findMissingTexts", () => {
  const cats: MenuCategory[] = [
    { id: "c1", name: "Mains", sort_order: 0, translations: { en: { name: "Mains" } }, items: [
      item("i1", "Schnitzel", { en: { name: "Schnitzel", description: "Crispy" }, fr: { name: "Escalope" } }),
      item("i2", "Soup", { en: { name: "Soup" } }),
    ] },
    { id: "c2", name: "Drinks", sort_order: 1, translations: { en: { name: "Drinks" }, fr: { name: "Boissons" } }, items: [] },
  ];

  it("lists only what has no name in the target language", () => {
    const m = findMissingTexts(cats, "en", "fr");
    expect(m.categories.map((c) => c.id)).toEqual(["c1"]);
    expect(m.items.map((i) => i.id)).toEqual(["i2"]);
    expect(countMissing(m)).toBe(2);
  });

  it("skips entries with no source text", () => {
    expect(countMissing(findMissingTexts([{ id: "x", name: "", sort_order: 0, items: [] }], "en", "fr"))).toBe(0);
  });
});
