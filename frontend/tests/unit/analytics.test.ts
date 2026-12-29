import { describe, expect, it } from "vitest";
import { isAnalyticsPath } from "../../lib/analytics";

describe("analytics paths", () => {
  it("covers marketing, signup and owner admin pages", () => {
    for (const path of ["/", "/he", "/start", "/start/abc", "/login", "/superadmin/restaurants", "/restaurants/my-cafe/admin", "/restaurants/my-cafe/admin/billing"]) {
      expect(isAnalyticsPath(path), path).toBe(true);
    }
  });
  it("never covers a restaurant's public pages", () => {
    for (const path of ["/my-cafe", "/restaurants/my-cafe/menus/main-menu", "/restaurants/my-cafe/waiter", "/restaurants/admin/menus/main-menu"]) {
      expect(isAnalyticsPath(path), path).toBe(false);
    }
  });
});
