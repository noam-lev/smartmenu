import { describe, expect, it } from "vitest";
import { DEFAULT_MENU_SLUG, legacyMenuRedirect, menuPath } from "../../lib/menuPath";

describe("menuPath", () => {
  it("puts the menu under /restaurants/<restaurant>/menus/<menu>", () => {
    expect(menuPath("smoke-test-1")).toBe(`/restaurants/smoke-test-1/menus/${DEFAULT_MENU_SLUG}`);
    expect(menuPath("a b", "x")).toBe("/restaurants/a%20b/menus/x");
  });

  it("keeps table and lang when redirecting an old link", () => {
    expect(legacyMenuRedirect("r", {})).toBe("/restaurants/r/menus/main-menu");
    expect(legacyMenuRedirect("r", { table: "7", lang: "he", tag: ["a", "b"], x: undefined })).toBe(
      "/restaurants/r/menus/main-menu?table=7&lang=he&tag=a&tag=b",
    );
  });
});
