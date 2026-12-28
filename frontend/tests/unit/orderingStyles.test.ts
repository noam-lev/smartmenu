import { describe, expect, it } from "vitest";

import { preferencesForStyle } from "../../lib/orderingStyles";

describe("preferencesForStyle", () => {
  it("never makes a table mandatory for a counter", () => {
    const prefs = preferencesForStyle("counter", 8);
    expect(prefs.channels).toEqual({ table: false, named: true, waiter: false });
    expect(prefs.table_count).toBeNull();
    expect(prefs.tables).toBe(false);
    expect(prefs.waiter_call).toBe(false);
  });

  it("shows diners no cart when only waiters order", () => {
    const { channels } = preferencesForStyle("waiter", 10);
    expect(channels).toEqual({ table: false, named: false, waiter: true });
  });

  it("turns everything off for a view-only menu", () => {
    expect(Object.values(preferencesForStyle("menu", null).channels).some(Boolean)).toBe(false);
  });
});
