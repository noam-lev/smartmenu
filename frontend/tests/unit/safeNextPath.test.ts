import { describe, expect, it } from "vitest";
import { safeNextPath } from "../../lib/safeNextPath";

describe("safeNextPath", () => {
  it.each([
    ["/", "/"],
    ["/restaurants/pizza/admin", "/restaurants/pizza/admin"],
    ["/restaurants/pizza/admin?tab=menu&x=1", "/restaurants/pizza/admin?tab=menu&x=1"],
  ])("keeps same-origin path %s", (input, expected) => {
    expect(safeNextPath(input)).toBe(expected);
  });

  it.each([
    ["missing", null],
    ["undefined", undefined],
    ["empty", ""],
    ["absolute url", "https://evil.com"],
    ["no leading slash", "evil.com"],
    ["protocol-relative", "//evil.com"],
    ["backslash host", "/\\evil.com"],
    ["embedded backslash", "/a\\b"],
    ["tab trick", "/\t/evil.com"],
    ["newline trick", "/\n/evil.com"],
    ["javascript scheme", "javascript:alert(1)"],
  ])("falls back to / for %s", (_name, input) => {
    expect(safeNextPath(input)).toBe("/");
  });
});
