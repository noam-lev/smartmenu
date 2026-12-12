import { describe, expect, it } from "vitest";
import { slugFromName } from "../../lib/onboardingApi";

describe("slugFromName", () => {
  it("lowercases and dashes Latin names", () => {
    expect(slugFromName("Abu Gosh Hummus!")).toBe("abu-gosh-hummus");
  });
  it("returns empty for Hebrew-only names so the owner types one", () => {
    expect(slugFromName("חומוס אבו גוש")).toBe("");
  });
  it("caps at 40 characters without a trailing dash", () => {
    const s = slugFromName("a".repeat(39) + " b");
    expect(s.length).toBeLessThanOrEqual(40);
    expect(s.endsWith("-")).toBe(false);
  });
});
