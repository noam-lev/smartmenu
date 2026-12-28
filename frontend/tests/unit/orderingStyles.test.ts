import { describe, expect, it, vi } from "vitest";

import { preferencesForStyle, recallChoice, rememberChoice } from "../../lib/orderingStyles";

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

describe("recallChoice", () => {
  it("ignores a broken or unknown stored answer", () => {
    const stored = new Map<string, string>();
    vi.stubGlobal("localStorage", {
      getItem: (k: string) => stored.get(k) ?? null,
      setItem: (k: string, v: string) => void stored.set(k, v),
    });
    rememberChoice("d1", { style: "table", tables: "8" });
    expect(recallChoice("d1")).toEqual({ style: "table", tables: "8" });
    stored.set("tafrito_ordering_d1", "{");
    expect(recallChoice("d1")).toBeNull();
    stored.set("tafrito_ordering_d1", '{"style":"nope"}');
    expect(recallChoice("d1")).toBeNull();
    vi.unstubAllGlobals();
  });
});
