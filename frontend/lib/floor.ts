/** What the waiter's table map and bill are built from. */
import type { Floor, RestaurantOrder, TableSession } from "./ownerOrdersApi";

export type TableState = "call" | "new" | "ready" | "open" | "free";

export const isReady = (o: RestaurantOrder) => o.status === "completed" && !o.served_at;

export const liveOrders = (session: TableSession | undefined) =>
  session?.orders.filter((o) => o.status !== "cancelled") ?? [];

/** The most urgent thing about a table. */
export function tableState(floor: Floor, table: number): TableState {
  if (floor.calls.some((c) => c.table_number === table)) return "call";
  const orders = liveOrders(floor.sessions.find((s) => s.table_number === table));
  if (orders.some((o) => o.status === "new")) return "new";
  if (orders.some(isReady)) return "ready";
  return orders.length ? "open" : "free";
}

/** Every table of the restaurant, plus any that has orders or calls beyond that count. */
export function tableNumbers(floor: Floor, count: number | null): number[] {
  const numbers = new Set<number>(Array.from({ length: count ?? 0 }, (_, i) => i + 1));
  floor.sessions.forEach((s) => numbers.add(s.table_number));
  floor.calls.forEach((c) => numbers.add(c.table_number));
  return [...numbers].sort((a, b) => a - b);
}

export type BillRow = { key: string; name: string; extras: string; quantity: number; total: number };

/** All the dishes of a visit, identical ones added together. */
export function bill(orders: RestaurantOrder[]) {
  const rows = new Map<string, BillRow>();
  let total = 0;
  let tax = 0;
  for (const order of orders) {
    if (order.status === "cancelled") continue;
    total += Number(order.total);
    if (order.tax_mode === "exclusive") tax += Number(order.tax_amount ?? 0);
    for (const line of order.lines) {
      const name = line.variant_name ? `${line.name_snapshot} (${line.variant_name})` : line.name_snapshot;
      const extras = (line.modifier_snapshot ?? []).map((m) => m.name).join(", ");
      const unit = Number(line.line_total) / line.quantity;
      const key = `${name}|${extras}|${unit}`;
      const row = rows.get(key) ?? { key, name, extras, quantity: 0, total: 0 };
      row.quantity += line.quantity;
      row.total += Number(line.line_total);
      rows.set(key, row);
    }
  }
  const round = (n: number) => Math.round(n * 100) / 100;
  return { rows: [...rows.values()], total: round(total), tax: round(tax) };
}
