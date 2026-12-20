import { describe, expect, it } from "vitest";
import { SUPERADMIN_DICTS, parseSuperadminLang, translate } from "../../lib/superadminI18n";

describe("superadmin i18n", () => {
  it("he and en define exactly the same keys", () => {
    expect(Object.keys(SUPERADMIN_DICTS.he).sort()).toEqual(Object.keys(SUPERADMIN_DICTS.en).sort());
  });

  it("he and en use the same {placeholders}", () => {
    const ph = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort();
    for (const key of Object.keys(SUPERADMIN_DICTS.en)) {
      expect(ph(SUPERADMIN_DICTS.he[key]), key).toEqual(ph(SUPERADMIN_DICTS.en[key]));
    }
  });

  it("interpolates and falls back to the key", () => {
    expect(translate("en", "list.total", { n: 3 })).toBe("3 restaurants total");
    expect(translate("he", "no.such.key")).toBe("no.such.key");
  });

  it("only accepts he or en", () => {
    expect(parseSuperadminLang("he")).toBe("he");
    expect(parseSuperadminLang("fr")).toBeNull();
    expect(parseSuperadminLang(null)).toBeNull();
  });
});
