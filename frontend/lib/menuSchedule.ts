/**
 * Menu schedules on the client (decision 16). Mirrors backend/core/menu_schedule.py:
 * windows are `{days: 0..6 (0 = Sunday), start, end}`; `end <= start` crosses midnight and
 * belongs to the start day; `end == start` means a full 24 hours.
 */

export type ScheduleWindow = { days: number[]; start: string; end: string };
export type Schedule = { version: 1; windows: ScheduleWindow[] };

export type ScheduledMenu = {
  slug: string;
  kind: "rotation" | "parallel";
  sort_order: number;
  is_default: boolean;
  is_active: boolean;
  schedule: unknown | null;
};

const TIME_RE = /^([01]\d|2[0-3]):([0-5]\d)$/;

export function isValidTime(value: string): boolean {
  return TIME_RE.test(value);
}

export function minutesOf(value: string): number {
  const match = TIME_RE.exec(value);
  return match ? Number(match[1]) * 60 + Number(match[2]) : 0;
}

/** Reads a schedule from API data; anything malformed counts as "no schedule". */
export function parseSchedule(raw: unknown): Schedule | null {
  if (!raw || typeof raw !== "object") return null;
  const windows = (raw as { windows?: unknown }).windows;
  if (!Array.isArray(windows)) return null;
  const out: ScheduleWindow[] = [];
  for (const w of windows) {
    if (!w || typeof w !== "object") return null;
    const { days, start, end } = w as Partial<ScheduleWindow>;
    if (!Array.isArray(days) || typeof start !== "string" || typeof end !== "string") return null;
    if (!isValidTime(start) || !isValidTime(end)) return null;
    out.push({ days: days.filter((d) => Number.isInteger(d) && d >= 0 && d <= 6), start, end });
  }
  return { version: 1, windows: out };
}

/** Normalised copy that is safe to send: sorted unique days, no day-less windows. */
export function cleanSchedule(schedule: Schedule): Schedule {
  return {
    version: 1,
    windows: schedule.windows
      .map((w) => ({
        days: [...new Set(w.days)].sort((a, b) => a - b),
        start: w.start,
        end: w.end,
      }))
      .filter((w) => w.days.length > 0),
  };
}

export function windowContains(w: ScheduleWindow, day: number, minute: number): boolean {
  const start = minutesOf(w.start);
  const end = minutesOf(w.end);
  if (end > start) {
    return w.days.includes(day) && minute >= start && minute < end;
  }
  const previous = (day + 6) % 7;
  return (
    (w.days.includes(day) && minute >= start) || (w.days.includes(previous) && minute < end)
  );
}

export function scheduleContains(schedule: Schedule, day: number, minute: number): boolean {
  return schedule.windows.some((w) => windowContains(w, day, minute));
}

/** Rotation menu that the customer gets at this moment (null = the default menu). */
export function resolveAt(menus: ScheduledMenu[], day: number, minute: number): ScheduledMenu | null {
  const candidates = menus
    .filter((m) => m.kind === "rotation" && m.is_active)
    .filter((m) => {
      const schedule = parseSchedule(m.schedule);
      return schedule !== null && scheduleContains(schedule, day, minute);
    })
    .sort((a, b) => a.sort_order - b.sort_order);
  if (candidates.length > 0) return candidates[0];
  return menus.find((m) => m.is_default) ?? null;
}

/** Slugs of other visible rotation menus whose hours overlap with this schedule. */
export function overlappingMenus(
  schedule: Schedule,
  others: ScheduledMenu[],
): string[] {
  const hits: string[] = [];
  for (const other of others) {
    if (other.kind !== "rotation" || !other.is_active) continue;
    const otherSchedule = parseSchedule(other.schedule);
    if (!otherSchedule) continue;
    let overlap = false;
    for (let day = 0; day < 7 && !overlap; day++) {
      for (let minute = 0; minute < 1440; minute += 15) {
        if (scheduleContains(schedule, day, minute) && scheduleContains(otherSchedule, day, minute)) {
          overlap = true;
          break;
        }
      }
    }
    if (overlap) hits.push(other.slug);
  }
  return hits;
}

/** True when the schedule covers every minute of the week. */
export function coversWholeWeek(schedule: Schedule): boolean {
  for (let day = 0; day < 7; day++) {
    for (let minute = 0; minute < 1440; minute += 15) {
      if (!scheduleContains(schedule, day, minute)) return false;
    }
  }
  return true;
}

/** Groups sorted days into runs, e.g. [0,1,2,3,4] -> [[0,4]], [0,2] -> [[0,0],[2,2]]. */
export function dayRuns(days: number[]): Array<[number, number]> {
  const sorted = [...new Set(days)].sort((a, b) => a - b);
  const runs: Array<[number, number]> = [];
  for (const day of sorted) {
    const last = runs[runs.length - 1];
    if (last && last[1] === day - 1) last[1] = day;
    else runs.push([day, day]);
  }
  return runs;
}

export const PRESET_WINDOWS: Array<{ id: "morning" | "noon" | "evening"; start: string; end: string }> = [
  { id: "morning", start: "07:00", end: "12:00" },
  { id: "noon", start: "12:00", end: "17:00" },
  { id: "evening", start: "17:00", end: "23:00" },
];
