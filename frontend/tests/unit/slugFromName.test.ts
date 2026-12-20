import { describe, expect, it } from "vitest";
import { slugFromName } from "../../lib/slugify";

describe("slugFromName", () => {
  it("lowercases and dashes Latin names", () => {
    expect(slugFromName("Abu Gosh Hummus!")).toBe("abu-gosh-hummus");
  });
  it("transliterates Hebrew, Cyrillic, Arabic and Greek names", () => {
    expect(slugFromName("חומוס אבו גוש")).toMatch(/^[a-z0-9-]{4,}$/);
    expect(slugFromName("Пельмени")).toMatch(/^pel-?meni$/);
    expect(slugFromName("مطعم")).toMatch(/^[a-z]+$/);
    expect(slugFromName("Ελιά")).toBe("elia");
  });
  it("returns empty when nothing can be transliterated", () => {
    expect(slugFromName("寿司")).toBe("");
  });
  it("caps at 40 characters without a trailing dash", () => {
    const s = slugFromName("a".repeat(39) + " b");
    expect(s.length).toBeLessThanOrEqual(40);
    expect(s.endsWith("-")).toBe(false);
  });
});
