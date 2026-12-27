/** "Waiter mode": the diner menu, ordering on behalf of a table. */
import { FOLLOW_SCHEDULE_SLUG, menuPath } from "./menuPath";
import { parseTableNumber } from "./ordering";

export const isStaffRequest = (search: string) => new URLSearchParams(search).get("staff") === "1";

export const staffQuery = (table: number | null) => `?staff=1${table ? `&table=${table}` : ""}`;

export const staffMenuPath = (slug: string, table: number | null) =>
  menuPath(slug, FOLLOW_SCHEDULE_SLUG) + staffQuery(table);

/** Back to the waiter screen: on the table it came from, saying which order was just sent. */
export function waiterPath(slug: string, table: number | null, sent?: number): string {
  const query = new URLSearchParams();
  if (table) query.set("table", String(table));
  if (sent) query.set("sent", String(sent));
  const qs = query.toString();
  return `/restaurants/${encodeURIComponent(slug)}/waiter${qs ? `?${qs}` : ""}`;
}

export function readWaiterReturn(search: string): { table: number | null; sent: number | null } {
  const sent = Number(new URLSearchParams(search).get("sent"));
  return { table: parseTableNumber(search), sent: Number.isInteger(sent) && sent > 0 ? sent : null };
}
