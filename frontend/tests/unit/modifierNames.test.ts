import { describe, expect, it } from "vitest";
import { buildModifierNamePayload, readModifierNameFields } from "../../lib/modifierApi";

describe("modifier names", () => {
  it("builds the base name from the default language and drops blanks", () => {
    const out = buildModifierNamePayload({ fr: "Sauce", en: "Sauce EN", de: "  " }, ["fr", "en", "de"], "fr");
    expect(out.name).toBe("Sauce");
    expect(out.translations).toEqual({ fr: { name: "Sauce" }, en: { name: "Sauce EN" } });
  });

  it("falls back to the first filled language when the default is empty", () => {
    const out = buildModifierNamePayload({ en: "Extra" }, ["fr", "en"], "fr");
    expect(out.name).toBe("Extra");
  });

  it("ignores languages the restaurant no longer uses", () => {
    expect(buildModifierNamePayload({ he: "x" }, ["en"], "en")).toEqual({ name: "", translations: {} });
  });

  it("reads names per language, using the base name only for the default", () => {
    const names = readModifierNameFields(
      { name: "Sauce", translations: { en: { name: "Sauce EN" } } },
      ["fr", "en", "de"],
      "fr",
    );
    expect(names).toEqual({ fr: "Sauce", en: "Sauce EN", de: "" });
  });
});
