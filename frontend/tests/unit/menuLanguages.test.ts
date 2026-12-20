import { describe, expect, it } from "vitest";
import { menuLanguages, type DraftMenu } from "../../lib/onboardingApi";

const item = (translations: DraftMenu["categories"][number]["items"][number]["translations"]) => ({
  name: "Soupe",
  description: null,
  base_price: 9,
  translations,
});

describe("menuLanguages", () => {
  it("is just the source language for a single-language menu", () => {
    expect(menuLanguages({ categories: [{ name: "Entrées", translations: {}, items: [item({})] }] }, "fr")).toEqual(["fr"]);
    expect(menuLanguages(null, "en")).toEqual(["en"]);
  });

  it("adds each language that has translated text, once", () => {
    const menu: DraftMenu = {
      categories: [
        {
          name: "Entrées",
          translations: { en: { name: "Starters" } },
          items: [item({ en: { name: "Soup" }, de: { name: "Suppe" } }), item({ de: { name: "" } })],
        },
      ],
    };
    expect(menuLanguages(menu, "fr")).toEqual(["fr", "en", "de"]);
  });

  it("ignores empty translations and the source itself", () => {
    const menu: DraftMenu = {
      categories: [{ name: "A", translations: { fr: { name: "A" }, es: { name: "  " } }, items: [] }],
    };
    expect(menuLanguages(menu, "fr")).toEqual(["fr"]);
  });
});
