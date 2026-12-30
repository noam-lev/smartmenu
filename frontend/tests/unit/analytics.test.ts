import { describe, expect, it } from "vitest";
import { isAnalyticsPath, utmParams, withUtm } from "../../lib/analytics";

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

describe("campaign parameters", () => {
  it("carries only utm_* to the next page", () => {
    expect(utmParams("?utm_source=ig&utm_campaign=launch&code=secret")).toEqual({ utm_source: "ig", utm_campaign: "launch" });
    expect(withUtm("/start?lang=he", "?utm_source=ig")).toBe("/start?lang=he&utm_source=ig");
    expect(withUtm("/start", "")).toBe("/start");
  });
});
