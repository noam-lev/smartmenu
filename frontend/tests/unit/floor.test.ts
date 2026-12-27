import { describe, expect, it } from "vitest";

import { bill, tableNumbers, tableState } from "@/lib/floor";
import type { Floor, RestaurantOrder } from "@/lib/ownerOrdersApi";

const order = (over: Partial<RestaurantOrder>): RestaurantOrder =>
  ({
    id: "o", status: "in_progress", total: 20, tax_mode: "none", tax_amount: 0, served_at: null,
    lines: [{ id: "l", quantity: 2, name_snapshot: "Hummus", variant_name: null, modifier_snapshot: null, notes: null, line_total: 20 }],
    ...over,
  }) as RestaurantOrder;

const floor = (orders: RestaurantOrder[], calls: Floor["calls"] = []): Floor => ({
  sessions: [{ id: "s", table_number: 2, opened_at: "", orders }],
  calls,
});

describe("floor", () => {
  it("shows the most urgent thing about a table", () => {
    expect(tableState(floor([order({})]), 1)).toBe("free");
    expect(tableState(floor([order({})]), 2)).toBe("open");
    expect(tableState(floor([order({ status: "completed" })]), 2)).toBe("ready");
    expect(tableState(floor([order({ status: "completed", served_at: "now" })]), 2)).toBe("open");
    expect(tableState(floor([order({ status: "completed" }), order({ status: "new" })]), 2)).toBe("new");
    expect(tableState(floor([], [{ id: "c", table_number: 2, kind: "bill", created_at: "" }]), 2)).toBe("call");
    expect(tableState(floor([order({ status: "cancelled" })]), 2)).toBe("free");
    expect(tableNumbers(floor([]), 1)).toEqual([1, 2]);
  });

  it("adds a visit's dishes together and leaves cancelled orders out", () => {
    const result = bill([order({}), order({}), order({ status: "cancelled" })]);
    expect(result.total).toBe(40);
    expect(result.rows).toEqual([expect.objectContaining({ name: "Hummus", quantity: 4, total: 40 })]);
  });
});
