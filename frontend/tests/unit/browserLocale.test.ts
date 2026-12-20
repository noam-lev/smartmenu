import { describe, expect, it } from "vitest";
import { parseAcceptLanguage, parseBrowserLocales, pickSupportedBrowserLocale } from "../../lib/browserLocale";
import { dinerAlternates } from "../../lib/hreflang";
import { resolveTenantLocale } from "../../lib/tenantLocale";

describe("browser language", () => {
  it("keeps the supported ones in order", () => {
    expect(parseBrowserLocales(["pt-BR", "xx", "iw-IL", "pt"])).toEqual(["pt", "he"]);
  });

  it("reads Accept-Language by weight", () => {
    expect(parseAcceptLanguage("de;q=0.5, fr-CH, en;q=0.8, *;q=0.1")).toEqual(["fr", "en", "de"]);
    expect(parseAcceptLanguage(null)).toEqual([]);
  });

  it("picks the first language the restaurant supports", () => {
    expect(pickSupportedBrowserLocale(["fr", "en"], ["en", "he"])).toBe("en");
    expect(pickSupportedBrowserLocale(["fr"], ["en", "he"])).toBeNull();
    expect(pickSupportedBrowserLocale(["fr"], null)).toBeNull();
  });
});

describe("tenant locale with the browser language", () => {
  const base = { urlLang: null, storedLang: null, serverDefaultLocale: "he", supportedLocales: ["he", "en"] } as Parameters<typeof resolveTenantLocale>[0];
  it("uses the browser language when supported, after an explicit choice", () => {
    expect(resolveTenantLocale({ ...base, supportedLocales: ["he", "en"], browserLocales: ["en"] })).toBe("en");
    expect(resolveTenantLocale({ ...base, browserLocales: ["fr"] })).toBe("he");
    expect(resolveTenantLocale({ ...base, storedLang: "he", browserLocales: ["en"] })).toBe("he");
    expect(resolveTenantLocale({ ...base, urlLang: "he", browserLocales: ["en"] })).toBe("he");
  });
});

describe("dinerAlternates", () => {
  const site = "https://x.test";
  it("lists only the restaurant's languages plus x-default", () => {
    const a = dinerAlternates(site, "/restaurants/a/menus/m", ["he", "en", "xx"], "he", "en");
    expect(a.canonical).toBe("https://x.test/restaurants/a/menus/m?lang=en");
    expect(Object.keys(a.languages ?? {})).toEqual(["he", "en", "x-default"]);
    expect(a.languages?.["x-default"]).toContain("lang=he");
  });
  it("only a canonical for one language, nothing for none", () => {
    expect(dinerAlternates(site, "/p", ["en"], "en", null)).toEqual({ canonical: "https://x.test/p?lang=en" });
    expect(dinerAlternates(site, "/p", [], null, null)).toEqual({});
  });
});
