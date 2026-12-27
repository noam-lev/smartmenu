/** "Waiter mode": the diner menu, ordering on behalf of a table. */
import { FOLLOW_SCHEDULE_SLUG, menuPath } from "./menuPath";
import { parseTableNumber } from "./ordering";

export const isStaffRequest = (search: string) => new URLSearchParams(search).get("staff") === "1";

export const staffQuery = (table: number | null) => `?staff=1${table ? `&table=${table}` : ""}`;

export const staffMenuPath = (slug: string, table: number | null) =>
  menuPath(slug, FOLLOW_SCHEDULE_SLUG) + staffQuery(table);

/** Back to the waiter screen, on the table it came from. */
export const waiterPath = (slug: string, table: number | null) =>
  `/restaurants/${encodeURIComponent(slug)}/waiter${table ? `?table=${table}` : ""}`;
