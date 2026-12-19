import { describe, expect, it } from "vitest";

import {
  cleanSchedule,
  coversWholeWeek,
  dayRuns,
  overlappingMenus,
  parseSchedule,
  resolveAt,
  scheduleContains,
  type ScheduledMenu,
} from "../../lib/menuSchedule";

const all = [0, 1, 2, 3, 4, 5, 6];
const sched = (days: number[], start: string, end: string) => ({
  version: 1 as const,
  windows: [{ days, start, end }],
});

describe("menu schedule", () => {
  it("contains times inside a window and excludes the end", () => {
    const s = sched([1], "12:00", "17:00");
    expect(scheduleContains(s, 1, 12 * 60)).toBe(true);
    expect(scheduleContains(s, 1, 17 * 60)).toBe(false);
    expect(scheduleContains(s, 2, 13 * 60)).toBe(false);
  });

  it("crosses midnight and belongs to the start day", () => {
    const s = sched([5], "22:00", "03:00");
    expect(scheduleContains(s, 5, 23 * 60)).toBe(true);
    expect(scheduleContains(s, 6, 60)).toBe(true);
    expect(scheduleContains(s, 5, 60)).toBe(false);
  });

  it("treats end == start as 24 hours", () => {
    const s = sched(all, "08:00", "08:00");
    expect(coversWholeWeek(s)).toBe(true);
  });

  it("resolves by lowest sort order, then default", () => {
    const base = { kind: "rotation" as const, is_active: true };
    const menus: ScheduledMenu[] = [
      { ...base, slug: "main", sort_order: 0, is_default: true, schedule: null },
      { ...base, slug: "lunch", sort_order: 2, is_default: false, schedule: sched(all, "12:00", "17:00") },
      { ...base, slug: "biz", sort_order: 1, is_default: false, schedule: sched(all, "13:00", "15:00") },
    ];
    expect(resolveAt(menus, 1, 14 * 60)?.slug).toBe("biz");
    expect(resolveAt(menus, 1, 12 * 60 + 30)?.slug).toBe("lunch");
    expect(resolveAt(menus, 1, 20 * 60)?.slug).toBe("main");
    expect(overlappingMenus(sched(all, "14:00", "16:00"), menus)).toEqual(["lunch", "biz"]);
  });

  it("parses, cleans and groups days", () => {
    expect(parseSchedule({ windows: [{ days: [1], start: "9:00", end: "10:00" }] })).toBeNull();
    expect(parseSchedule(null)).toBeNull();
    const cleaned = cleanSchedule({
      version: 1,
      windows: [
        { days: [], start: "08:00", end: "09:00" },
        { days: [3, 1, 1], start: "08:00", end: "09:00" },
      ],
    });
    expect(cleaned.windows).toEqual([{ days: [1, 3], start: "08:00", end: "09:00" }]);
    expect(dayRuns([0, 1, 2, 4])).toEqual([[0, 2], [4, 4]]);
  });
});
