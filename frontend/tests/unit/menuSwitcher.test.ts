import { describe, expect, it } from "vitest";

import { buildMenuChips } from "../../components/diner/MenuSwitcher";
import { cartKey } from "../../lib/cart";

const summary = (slug: string, name: string) => ({ id: slug, slug, name, kind: "parallel" });

describe("menu chips", () => {
  it("lists the scheduled menu first, then the extras, without duplicates", () => {
    const chips = buildMenuChips({
      current: { slug: "lunch", name: "Lunch" },
      scheduled: { id: "lunch", slug: "lunch", name: "Lunch", kind: "rotation" },
      parallel: [summary("drinks", "Drinks"), summary("desserts", "Desserts")],
    });
    expect(chips.map((c) => c.slug)).toEqual(["lunch", "drinks", "desserts"]);
  });

  it("keeps the main menu reachable while viewing an extra menu", () => {
    const chips = buildMenuChips({
      current: { slug: "drinks", name: "Drinks" },
      scheduled: { id: "main", slug: "main", name: "Main", kind: "rotation" },
      parallel: [summary("desserts", "Desserts")],
    });
    expect(chips.map((c) => c.slug)).toEqual(["main", "drinks", "desserts"]);
  });

  it("a single menu gives a single chip (the switcher then renders nothing)", () => {
    expect(
      buildMenuChips({ current: { slug: "main", name: "Main" }, scheduled: null, parallel: [] }),
    ).toHaveLength(1);
  });
});

describe("cartKey", () => {
  it("keeps one cart per menu", () => {
    expect(cartKey("r", "m1")).not.toBe(cartKey("r", "m2"));
    expect(cartKey("r", "m1")).toBe(cartKey("r", "m1"));
  });
});

describe("main menu chip", () => {
  it("links to the schedule-following address, so it never pins an hour", () => {
    const chips = buildMenuChips({
      current: { slug: "drinks", name: "Drinks" },
      scheduled: { id: "m", slug: "breakfast", name: "Breakfast", kind: "rotation" },
      parallel: [],
    });
    expect(chips[0]).toMatchObject({ slug: "breakfast", hrefSlug: "current" });
  });
});
