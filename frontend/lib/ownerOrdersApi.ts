/** Restaurant side of the orders API (owner token). */
import { buildApiUrl } from "./apiBase";
import { getOwnerAuthHeaders } from "./menuApi";
import type { OrderStatusValue } from "./ordersApi";

export type OrderSource = "table" | "general" | "named" | "waiter";

export type OrderLine = {
  id: string;
  quantity: number;
  name_snapshot: string;
  variant_name: string | null;
  modifier_snapshot: { name?: string; group?: string }[] | null;
  notes: string | null;
  line_total: number;
};

export type RestaurantOrder = {
  id: string;
  display_number: number;
  source: OrderSource;
  table_number: number | null;
  guest_label: string | null;
  customer_phone: string | null;
  notes: string | null;
  status: OrderStatusValue;
  subtotal: number;
  tax_mode: string | null;
  tax_rate: number | null;
  tax_label: string | null;
  tax_amount: number | null;
  total: number;
  currency: string;
  created_at: string;
  served_at?: string | null;
  lines: OrderLine[];
};

export type ServiceCall = { id: string; table_number: number; kind: "waiter" | "bill"; created_at: string };

export type OrdersSnapshot = {
  calls?: ServiceCall[];
  orders: RestaurantOrder[];
  busy: boolean;
  server_time: string;
};

export type OrderingPreferences = {
  channels: { table: boolean; named: boolean; waiter: boolean };
  /** The restaurant works with tables. */
  tables: boolean;
  waiter_call: boolean;
  auto_accept: boolean;
  table_count: number | null;
  table_reject_from: number;
};

export type TaxPreferences = { mode: "none" | "inclusive" | "exclusive"; rate: number; label: string };

export type TaxCountry = { code: string; mode: "inclusive" | "exclusive"; rate: number | null; label: string };

export type OrderingSettingsView = {
  allowed: boolean;
  ordering: OrderingPreferences;
  tax: TaxPreferences;
  country: string;
  tax_countries: TaxCountry[];
};

export class OwnerApiError extends Error {
  constructor(public status: number, message: string, public code?: string) {
    super(message);
  }
}

async function call<T>(slug: string, path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(buildApiUrl(`/api/owner/${encodeURIComponent(slug)}${path}`), {
    ...init,
    cache: "no-store",
    headers: await getOwnerAuthHeaders(Boolean(init.body)),
  });
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    const message = typeof detail === "string" ? detail : detail?.message;
    throw new OwnerApiError(response.status, message ?? `Request failed (${response.status})`, detail?.code);
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export const fetchOrders = (slug: string, scope: "active" | "history" = "active") =>
  call<OrdersSnapshot>(slug, `/orders?scope=${scope}`);

export const setOrderStatus = (slug: string, id: string, status: Exclude<OrderStatusValue, "new">) =>
  call<unknown>(slug, `/orders/${id}`, { method: "PATCH", body: JSON.stringify({ status }) });

export const markCallHandled = (slug: string, id: string) =>
  call<void>(slug, `/service-calls/${id}`, { method: "PATCH" });

export const blockOrderSender = (slug: string, id: string, deleteOrders = false) =>
  call<unknown>(slug, `/orders/${id}/block${deleteOrders ? "?delete_orders=true" : ""}`, { method: "POST" });

export type OrderBlock = {
  id: string;
  created_at: string;
  order: Pick<RestaurantOrder, "display_number" | "guest_label" | "customer_phone" | "table_number"> | null;
};

export const fetchBlocks = (slug: string) => call<{ blocks: OrderBlock[] }>(slug, "/order-blocks");

export const unblockSender = (slug: string, id: string) =>
  call<void>(slug, `/order-blocks/${id}`, { method: "DELETE" });

export const unblockAllSenders = (slug: string) =>
  call<void>(slug, "/order-blocks", { method: "DELETE" });

export const fetchOrderingSettings = (slug: string) =>
  call<OrderingSettingsView>(slug, "/ordering-settings");

export const saveOrderingSettings = (
  slug: string,
  body: { ordering: OrderingPreferences; tax: TaxPreferences; country: string },
) => call<OrderingSettingsView>(slug, "/ordering-settings", { method: "PUT", body: JSON.stringify(body) });

export const resendStaffInvite = (slug: string, userId: string) =>
  call<{ sent: boolean }>(slug, `/staff/${userId}/invite`, { method: "POST" });

export type StaffMember = { user_id: string; email: string | null };

export type StaffContext = { can_order: boolean; table_count: number | null; tables: boolean; role: string };

/** limit: null = no limit to show; 0 = the plan has no waiters. */
export type Team = { staff: StaffMember[]; owners: StaffMember[]; limit: number | null };

export const fetchTeam = (slug: string) =>
  call<Team>(slug, "/staff");

export const addStaff = (slug: string, email: string) =>
  call<{ user_id: string; email: string; invite_sent: boolean }>(slug, "/staff", { method: "POST", body: JSON.stringify({ email }) });

export const removeStaff = (slug: string, userId: string) =>
  call<void>(slug, `/staff/${userId}`, { method: "DELETE" });

export const fetchStaffContext = (slug: string) => call<StaffContext>(slug, "/staff-context");

export const createStaffOrder = (
  slug: string,
  body: {
    lines: import("./ordersApi").OrderRequestLine[];
    idempotency_key: string;
    table_number?: number;
    name?: string;
    notes?: string;
  },
) => call<{ display_number: number; total: number }>(slug, "/staff-orders", { method: "POST", body: JSON.stringify(body) });

export type Printer = {
  id: string;
  kind: string;
  name: string;
  paper_width: number;
  last_seen_at: string | null;
};

export const fetchPrinters = (slug: string) =>
  call<{ printers: Printer[]; kinds: { kind: string; label: string }[] }>(slug, "/printers");

export const addPrinter = (slug: string, body: { kind: string; name: string; paper_width: 384 | 576 }) =>
  call<{ id: string; path: string }>(slug, "/printers", { method: "POST", body: JSON.stringify(body) });

export const testPrinter = (slug: string, id: string) =>
  call<unknown>(slug, `/printers/${id}/test`, { method: "POST" });

export const removePrinter = (slug: string, id: string) =>
  call<void>(slug, `/printers/${id}`, { method: "DELETE" });

/** One visit at a table: from its first order until staff close it. */
export type TableSession = { id: string; table_number: number; opened_at: string; orders: RestaurantOrder[] };

export type Floor = {
  sessions: TableSession[];
  calls: ServiceCall[];
  /** New orders without a table, waiting to be accepted. */
  unseated?: string[];
};

export const fetchFloor = (slug: string) => call<Floor>(slug, "/floor");

export const markServed = (slug: string, id: string) => call<unknown>(slug, `/orders/${id}/served`, { method: "POST" });

export const closeTable = (slug: string, table: number, force = false) =>
  call<{ total: number }>(slug, `/tables/${table}/close${force ? "?force=true" : ""}`, { method: "POST" });
