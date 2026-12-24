/** The wizard's "how do guests order?" answers, as ordering settings. */
import type { OrderingPreferences } from "./ownerOrdersApi";

export type OrderingStyle = "table" | "counter" | "waiter" | "menu";

export const ORDERING_STYLES: readonly OrderingStyle[] = ["table", "counter", "waiter", "menu"];

export function preferencesForStyle(style: OrderingStyle, tableCount: number | null): OrderingPreferences {
  const hasTables = style === "table" || style === "waiter";
  return {
    channels: {
      table: style === "table",
      named: style === "counter",
      waiter: style === "table" || style === "waiter",
    },
    tables: hasTables,
    waiter_call: hasTables,
    auto_accept: false,
    table_reject_from: 4,
    table_count: hasTables ? tableCount : null,
  };
}
