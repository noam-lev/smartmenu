import { afterEach, describe, expect, it, vi } from "vitest";
import robots from "../../app/robots";
import sitemap from "../../app/sitemap";
import { indexingAllowed, landingMetadata, pickLandingLocale } from "../../lib/landingSeo";

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("pickLandingLocale", () => {
  it("prefers a saved choice over the browser language", () => {
    expect(pickLandingLocale("en", "he-IL,he;q=0.9")).toBe("en");
    expect(pickLandingLocale("he", "en-US,en;q=0.9")).toBe("he");
  });
  it("uses the first Accept-Language entry, Hebrew only when it is first", () => {
    expect(pickLandingLocale(undefined, "he-IL,he;q=0.9,en;q=0.8")).toBe("he");
    expect(pickLandingLocale(undefined, "iw")).toBe("he");
    expect(pickLandingLocale(undefined, "en-US,en;q=0.9,he;q=0.8")).toBe("en");
  });
  it("defaults to English when nothing identifies the visitor (including crawlers)", () => {
    expect(pickLandingLocale(undefined, null)).toBe("en");
    expect(pickLandingLocale(undefined, "")).toBe("en");
    expect(pickLandingLocale(undefined, "fr-FR")).toBe("en");
  });
  it("ignores an invalid cookie value", () => {
    expect(pickLandingLocale("de", "he")).toBe("he");
    expect(pickLandingLocale("", null)).toBe("en");
  });
});

describe("indexingAllowed", () => {
  it("is off unless NEXT_PUBLIC_ALLOW_INDEXING is exactly 'true'", () => {
    vi.stubEnv("NEXT_PUBLIC_ALLOW_INDEXING", "");
    expect(indexingAllowed()).toBe(false);
    vi.stubEnv("NEXT_PUBLIC_ALLOW_INDEXING", "1");
    expect(indexingAllowed()).toBe(false);
    vi.stubEnv("NEXT_PUBLIC_ALLOW_INDEXING", "true");
    expect(indexingAllowed()).toBe(true);
  });
});

describe("landingMetadata", () => {
  it("emits per-language canonical, hreflang and x-default pointing at English", () => {
    vi.stubEnv("NEXT_PUBLIC_SITE_URL", "https://example.test");
    for (const locale of ["en", "he"] as const) {
      const m = landingMetadata(locale);
      expect(m.alternates?.canonical).toBe(`https://example.test/${locale}`);
      expect(m.alternates?.languages).toEqual({
        en: "https://example.test/en",
        he: "https://example.test/he",
        "x-default": "https://example.test/en",
      });
    }
  });
  it("uses the right language in title and og:locale", () => {
    expect(landingMetadata("en").openGraph).toMatchObject({ locale: "en_US" });
    expect(landingMetadata("he").openGraph).toMatchObject({ locale: "he_IL" });
    expect(String(landingMetadata("en").title)).toMatch(/[A-Za-z]/);
    expect(String(landingMetadata("he").title)).toMatch(/[\u05D0-\u05EA]/);
  });
  it("is noindex before launch and indexable once enabled", () => {
    vi.stubEnv("NEXT_PUBLIC_ALLOW_INDEXING", "");
    expect(landingMetadata("en").robots).toMatchObject({ index: false, follow: false });
    vi.stubEnv("NEXT_PUBLIC_ALLOW_INDEXING", "true");
    expect(landingMetadata("en").robots).toMatchObject({ index: true, follow: true });
  });
});

describe("robots and sitemap", () => {
  it("blocks everything before launch", () => {
    vi.stubEnv("NEXT_PUBLIC_ALLOW_INDEXING", "");
    expect(robots()).toEqual({ rules: { userAgent: "*", disallow: "/" } });
  });
  it("allows only the landing pages and legal pages after launch, and lists the sitemap", () => {
    vi.stubEnv("NEXT_PUBLIC_ALLOW_INDEXING", "true");
    vi.stubEnv("NEXT_PUBLIC_SITE_URL", "https://example.test");
    const r = robots();
    expect(r.sitemap).toBe("https://example.test/sitemap.xml");
    expect(r.rules).toMatchObject({ allow: ["/en", "/he", "/terms", "/privacy"], disallow: ["/"] });
  });
  it("lists both languages with reciprocal alternates", async () => {
    vi.stubEnv("NEXT_PUBLIC_SITE_URL", "https://example.test");
    const entries = await sitemap();
    const urls = entries.map((e) => e.url);
    expect(urls).toEqual(
      expect.arrayContaining(["https://example.test/en", "https://example.test/he"]),
    );
    const en = entries.find((e) => e.url.endsWith("/en"));
    expect(en?.alternates?.languages).toEqual({
      en: "https://example.test/en",
      he: "https://example.test/he",
    });
  });
});
