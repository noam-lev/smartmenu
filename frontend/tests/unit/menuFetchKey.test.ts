import { describe, expect, it } from "vitest";
import { effectiveMenuLang, needsMenuFetch } from "../../lib/menuFetchKey";

describe("needsMenuFetch", () => {
  it("fetches on first load and when the restaurant changes", () => {
    expect(needsMenuFetch({ slug: "a", requestedLang: undefined, loaded: null })).toBe(true);
    expect(
      needsMenuFetch({ slug: "b", requestedLang: "he", loaded: { slug: "a", lang: "he" } }),
    ).toBe(true);
  });

  it("does not refetch when the URL is canonicalized to the language already shown", () => {
    // first load without ?lang= returned the default (he); the URL then gains ?lang=he
    const loaded = { slug: "a", lang: effectiveMenuLang(undefined, "he") };
    expect(needsMenuFetch({ slug: "a", requestedLang: "he", loaded })).toBe(false);
    expect(needsMenuFetch({ slug: "a", requestedLang: undefined, loaded })).toBe(false);
  });

  it("refetches when the diner switches language", () => {
    expect(
      needsMenuFetch({ slug: "a", requestedLang: "en", loaded: { slug: "a", lang: "he" } }),
    ).toBe(true);
  });
});

describe("needsMenuFetch with menus", () => {
  it("refetches when the diner opens another menu of the same restaurant", () => {
    const loaded = { slug: "a", lang: "he" as const, menuSlug: "lunch" };
    expect(needsMenuFetch({ slug: "a", requestedLang: "he", menuSlug: "lunch", loaded })).toBe(false);
    expect(needsMenuFetch({ slug: "a", requestedLang: "he", menuSlug: "drinks", loaded })).toBe(true);
  });
});
