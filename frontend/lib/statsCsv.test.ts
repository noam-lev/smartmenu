import { describe, expect, it } from "vitest";

import { statsCsv } from "./statsCsv";

const head = { date: "Date", views: "Views", orders: "Orders", dishes: "Dish", opened: "Opened", added: "Added" };

describe("statsCsv", () => {
  it("quotes names and keeps a spreadsheet from running them", () => {
    const csv = statsCsv(
      { level: "studio", days: 7, views: 1, daily: [{ day: "2026-12-30", views: 1, orders: 0 }],
        dishes: [{ name: '=1+1 "x", y', opened: 2, added: 0 }] },
      head,
    );
    expect(csv.startsWith("\uFEFF")).toBe(true);
    expect(csv).toContain('"2026-12-30","1","0"');
    expect(csv).toContain(`"'=1+1 ""x"", y","2","0"`);
  });
});
