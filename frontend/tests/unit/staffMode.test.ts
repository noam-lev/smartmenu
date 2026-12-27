import { describe, expect, it } from "vitest";

import { isStaffRequest, readWaiterReturn, staffMenuPath, waiterPath } from "@/lib/staffMode";

describe("waiter mode links", () => {
  it("goes to the menu for a table and comes back to it", () => {
    expect(staffMenuPath("a", 4)).toBe("/restaurants/a/menus/current?staff=1&table=4");
    expect(isStaffRequest("?staff=1&table=4")).toBe(true);
    expect(isStaffRequest("?table=4")).toBe(false);
    expect(waiterPath("a", 4, 12)).toBe("/restaurants/a/waiter?table=4&sent=12");
    expect(readWaiterReturn("?table=4&sent=12")).toEqual({ table: 4, sent: 12 });
    expect(readWaiterReturn("?sent=x")).toEqual({ table: null, sent: null });
  });
});
