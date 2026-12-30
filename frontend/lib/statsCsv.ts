import type { OwnerStats } from "./ownerStatsApi";

/** A spreadsheet would run a cell that starts like a formula, so it is quoted as text. */
function cell(value: string | number): string {
  const text = String(value);
  const safe = /^[=+\-@\t\r]/.test(text) ? `'${text}` : text;
  return `"${safe.replaceAll('"', '""')}"`;
}

export function statsCsv(
  stats: OwnerStats,
  head: { date: string; views: string; orders: string; dishes: string; opened: string; added: string },
): string {
  const rows: (string | number)[][] = [[head.date, head.views, head.orders]];
  for (const d of stats.daily ?? []) rows.push([d.day, d.views, d.orders ?? 0]);
  rows.push([], [head.dishes, head.opened, head.added]);
  for (const d of stats.dishes ?? []) rows.push([d.name, d.opened, d.added]);
  // The BOM lets Excel read Hebrew.
  return "\uFEFF" + rows.map((row) => row.map(cell).join(",")).join("\r\n");
}
