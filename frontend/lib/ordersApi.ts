/** Diner side of the orders API. */
import { buildApiUrl } from "./apiBase";
import type { CartLine } from "./cart";
import type { DinerChannel } from "./ordering";

export type OrderStatusValue = "new" | "in_progress" | "completed" | "cancelled";

export type PlacedOrder = {
  order_token: string;
  display_number: number;
  status: OrderStatusValue;
  total: number;
};

export type OrderStatusInfo = {
  display_number: number;
  status: OrderStatusValue;
  total: number;
  currency: string;
};

export type OrderRequestLine = {
  item_id: string;
  quantity: number;
  variant_id?: string;
  option_ids: string[];
  upsell?: boolean;
};

export type DinerOrderRequest = {
  channel: DinerChannel;
  lines: OrderRequestLine[];
  idempotency_key: string;
  device_id: string;
  menu_id?: string;
  table_number?: number;
  name?: string;
  phone?: string;
  notes?: string;
  turnstile_token?: string;
};

export class OrderRequestError extends Error {
  constructor(public code: string, message: string) {
    super(message);
  }
}

export function toRequestLines(lines: CartLine[]): OrderRequestLine[] {
  return lines.map((line) => ({
    item_id: line.menuItemId,
    quantity: line.quantity,
    ...(line.variantId ? { variant_id: line.variantId } : {}),
    option_ids: line.selections.map((s) => s.optionId),
    ...(line.upsell ? { upsell: true } : {}),
  }));
}

export async function placeOrder(slug: string, body: DinerOrderRequest): Promise<PlacedOrder> {
  let response: Response;
  try {
    response = await fetch(buildApiUrl(`/api/diner/orders/${encodeURIComponent(slug)}`), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new OrderRequestError("network", "Network error");
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    throw new OrderRequestError(
      typeof detail?.code === "string" ? detail.code : "failed",
      typeof detail?.message === "string" ? detail.message : response.statusText,
    );
  }
  return (await response.json()) as PlacedOrder;
}

export async function callStaff(slug: string, tableNumber: number, kind: "waiter" | "bill"): Promise<void> {
  const response = await fetch(buildApiUrl(`/api/diner/service-calls/${encodeURIComponent(slug)}`), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ table_number: tableNumber, kind }),
  });
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    throw new OrderRequestError(detail?.code ?? "failed", detail?.message ?? response.statusText);
  }
}

/** Null when the order cannot be read right now; "gone" when the server does not know it. */
export async function fetchOrderStatus(token: string): Promise<OrderStatusInfo | "gone" | null> {
  try {
    const response = await fetch(buildApiUrl(`/api/diner/order-status/${encodeURIComponent(token)}`), {
      cache: "no-store",
    });
    if (response.status === 404 || response.status === 422) return "gone";
    return response.ok ? ((await response.json()) as OrderStatusInfo) : null;
  } catch {
    return null;
  }
}

// -- kept on the diner's phone ------------------------------------------------------

const DEVICE_KEY = "tafrito-device-id";
const orderKey = (slug: string) => `tafrito-order:${slug}`;

export function newUuid(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  // randomUUID needs a secure context; local network testing is plain http.
  return "10000000-1000-4000-8000-100000000000".replace(/[018]/g, (c) =>
    (Number(c) ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (Number(c) / 4)))).toString(16),
  );
}

export function deviceId(): string {
  try {
    const existing = localStorage.getItem(DEVICE_KEY);
    if (existing) return existing;
    const id = newUuid();
    localStorage.setItem(DEVICE_KEY, id);
    return id;
  } catch {
    return newUuid();
  }
}

export function rememberOrder(slug: string, token: string | null): void {
  try {
    if (token) localStorage.setItem(orderKey(slug), token);
    else localStorage.removeItem(orderKey(slug));
  } catch {
    // private mode: the status banner just does not survive a reload
  }
}

export function rememberedOrder(slug: string): string | null {
  try {
    return localStorage.getItem(orderKey(slug));
  } catch {
    return null;
  }
}
