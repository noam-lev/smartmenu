import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { LOCALE_CODES, LOCALE_INFO, isLocaleCode, isRtlCode } from "../../lib/locales";
import { getUiMessage, isRtlLocale } from "../../utils/i18n";

describe("locale list", () => {
  it("matches the backend list", () => {
    const py = readFileSync(join(__dirname, "../../../backend/core/locales.py"), "utf8");
    const block = py.slice(py.indexOf("LOCALES: Final"), py.indexOf("}", py.indexOf("LOCALES: Final")));
    const codes = [...block.matchAll(/"([a-z]{2})":/g)].map((m) => m[1]);
    expect(codes).toEqual([...LOCALE_CODES]);
    for (const c of codes) {
      expect(block).toMatch(new RegExp(`"${c}": ${LOCALE_INFO[c as keyof typeof LOCALE_INFO].rtl ? "True" : "False"}`));
    }
  });

  it("validates codes and direction", () => {
    expect(isLocaleCode("fr")).toBe(true);
    expect(isLocaleCode("xx")).toBe(false);
    expect(isRtlCode("ar")).toBe(true);
    expect(isRtlLocale("en")).toBe(false);
  });

  it("shows the English UI for languages without a dictionary", () => {
    expect(getUiMessage("close", "fr")).toBe(getUiMessage("close", "en"));
  });
});
