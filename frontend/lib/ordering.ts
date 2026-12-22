/** What a diner may order, from the menu payload's `ordering` block. */

export type DinerChannel = "table" | "general" | "named";

export type OrderingInfo = {
  channels: DinerChannel[];
  waiter_call?: boolean;
};

/** `?table=` from a table QR code, or null. */
export function parseTableNumber(search: string): number | null {
  const raw = new URLSearchParams(search).get("table");
  if (!raw || !/^\d{1,4}$/.test(raw)) return null;
  const n = Number(raw);
  return n >= 1 ? n : null;
}

/** The channel an order from this page would use; null = view-only menu (no cart). */
export function dinerChannel(
  ordering: OrderingInfo | null | undefined,
  tableNumber: number | null,
): DinerChannel | null {
  const channels = ordering?.channels ?? [];
  if (tableNumber !== null && channels.includes("table")) return "table";
  // Without a table: a name identifies the diner better than an anonymous order.
  if (channels.includes("named")) return "named";
  if (channels.includes("general")) return "general";
  return null;
}
