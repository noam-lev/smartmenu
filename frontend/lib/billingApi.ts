import { API_BASE_URL } from "./apiBase";
import { getOwnerAuthHeaders } from "./menuApi";

export type BillingPlan = "starter" | "pro" | "enterprise";
export type BillingInterval = "month" | "year";

export const BILLING_PLANS: readonly BillingPlan[] = ["starter", "pro", "enterprise"];

/** What GET /api/owner/{slug}/billing returns. */
export type BillingSummary = {
  plan_tier: string | null;
  status: string | null;
  billing_interval: BillingInterval | null;
  current_period_end: string | null;
  cancel_at_period_end: boolean;
  past_due: boolean;
  managed_by_provider: boolean;
  billing_enabled: boolean;
  /** Set while a card trial runs: the date of the first charge. */
  card_trial_end?: string | null;
  /** Set while this restaurant may still add a card for the longer trial. */
  card_trial_offer?: { days: number; first_charge_at: string } | null;
  /** A downgrade already scheduled for the start of the next period. */
  pending_change?: { plan: BillingPlan; interval: BillingInterval; applies_at: string } | null;
};

export class BillingError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "BillingError";
  }
}

function billingUrl(slug: string, tail = ""): string {
  return `${API_BASE_URL}/api/owner/${encodeURIComponent(slug)}/billing${tail}`;
}

async function request<T>(url: string, init: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (response.ok) return (await response.json()) as T;
  let message = `Request failed (${response.status})`;
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") message = body.detail;
  } catch {
    // keep the generic message
  }
  throw new BillingError(response.status, message);
}

export async function getBilling(slug: string): Promise<BillingSummary> {
  return request<BillingSummary>(billingUrl(slug), { headers: await getOwnerAuthHeaders(false) });
}

export async function startCheckout(
  slug: string,
  plan: BillingPlan,
  interval: BillingInterval,
  options: { trial?: boolean; code?: string | null } = {},
): Promise<string> {
  const data = await request<{ url: string }>(billingUrl(slug, "/checkout"), {
    method: "POST",
    headers: await getOwnerAuthHeaders(true),
    body: JSON.stringify({ plan, interval, trial: options.trial ?? false, code: options.code || null }),
  });
  return data.url;
}

export type PlanChangeResult = { result: "upgraded" | "scheduled"; applies_at?: string | null };

/** Upgrade (charged now, prorated) or downgrade (starts next period) an active paid subscription. */
export async function changePlan(slug: string, plan: BillingPlan, interval: BillingInterval): Promise<PlanChangeResult> {
  return request<PlanChangeResult>(billingUrl(slug, "/change-plan"), {
    method: "POST",
    headers: await getOwnerAuthHeaders(true),
    body: JSON.stringify({ plan, interval }),
  });
}

/** What a coupon code gives; `offers` are "plan:interval" pairs it applies to. */
export type Coupon = {
  valid: boolean;
  offers?: string[];
  basis_points?: number | null;
  amounts?: Record<string, number>;
  duration?: "once" | "forever" | "repeating";
  duration_in_months?: number | null;
};

export async function checkCoupon(slug: string, code: string): Promise<Coupon> {
  return request<Coupon>(billingUrl(slug, "/coupon"), {
    method: "POST",
    headers: await getOwnerAuthHeaders(true),
    body: JSON.stringify({ code }),
  });
}

/** The price after the coupon, or null when it does not change this offer. */
export function couponPrice(
  coupon: Coupon | null,
  plan: BillingPlan,
  interval: BillingInterval,
  currency: string,
  cents: number,
): number | null {
  if (!coupon?.valid || !coupon.offers?.includes(`${plan}:${interval}`)) return null;
  if (coupon.basis_points) return cents - Math.floor((cents * coupon.basis_points) / 10_000);
  const off = coupon.amounts?.[currency];
  return off ? Math.max(0, cents - off) : null;
}

/** End the card trial and charge the chosen plan right away. */
export async function payNow(slug: string, plan: BillingPlan, interval: BillingInterval): Promise<void> {
  await request(billingUrl(slug, "/pay-now"), {
    method: "POST",
    headers: await getOwnerAuthHeaders(true),
    body: JSON.stringify({ plan, interval }),
  });
}

/** Which way a switch goes: tier first, then yearly above monthly (mirrors the backend). */
export function planDirection(
  current: { plan: string | null; interval: BillingInterval | null },
  target: { plan: BillingPlan; interval: BillingInterval },
): "current" | "upgrade" | "downgrade" {
  const rank = (plan: string | null, interval: BillingInterval | null) =>
    BILLING_PLANS.indexOf(plan as BillingPlan) * 2 + (interval === "year" ? 1 : 0);
  const delta = rank(target.plan, target.interval) - rank(current.plan, current.interval);
  return delta === 0 ? "current" : delta > 0 ? "upgrade" : "downgrade";
}

export async function openPortal(slug: string): Promise<string> {
  const data = await request<{ url: string }>(billingUrl(slug, "/portal"), {
    method: "POST",
    headers: await getOwnerAuthHeaders(false),
  });
  return data.url;
}

/** Plan and interval the landing page / sign-up remembered (?plan=pro&interval=year). */
export function parsePlanChoice(
  plan: string | null | undefined,
  interval: string | null | undefined,
): { plan: BillingPlan | null; interval: BillingInterval } {
  const p = (BILLING_PLANS as readonly string[]).includes(plan ?? "") ? (plan as BillingPlan) : null;
  return { plan: p, interval: interval === "year" ? "year" : "month" };
}

export type BillingState =
  | "unavailable" // billing not set up on the server
  | "trial" // free plan, trial running
  | "trial_ended" // free plan, read-only / offline
  | "card_trial" // card added, first charge later
  | "card_trial_canceling" // card trial that will not be charged
  | "paid" // active paid plan managed by the payment provider
  | "paid_canceling" // paid until the period end, then back to free
  | "past_due" // a renewal payment failed
  | "manual"; // plan set by hand (not billed through the provider)

export function billingState(s: BillingSummary): BillingState {
  if (s.managed_by_provider) {
    if (s.past_due) return "past_due";
    if (s.card_trial_end) return s.cancel_at_period_end ? "card_trial_canceling" : "card_trial";
    if (s.plan_tier && s.plan_tier !== "free" && s.status === "active") {
      return s.cancel_at_period_end ? "paid_canceling" : "paid";
    }
  } else if (s.plan_tier && s.plan_tier !== "free" && s.status === "active") {
    return "manual";
  }
  if (!s.billing_enabled) return "unavailable";
  return s.status === "grace" || s.status === "expired" ? "trial_ended" : "trial";
}

/** {plan: {interval: {currency: cents}}} as Polar will charge them. */
export type PlanPrices = Partial<Record<BillingPlan, Partial<Record<BillingInterval, Record<string, number>>>>>;

export async function getPrices(slug: string): Promise<PlanPrices> {
  const data = await request<{ plans: PlanPrices }>(billingUrl(slug, "/prices"), {
    headers: await getOwnerAuthHeaders(false),
  });
  return data.plans;
}

/**
 * The currency to show: Polar charges Israel in shekels and everyone else in dollars, so mirror that
 * (when a price in that currency exists), else fall back to any currency the product has.
 */
export function pickCurrency(options: Record<string, number> | undefined, timeZone: string | undefined): string | null {
  if (!options) return null;
  const wanted = timeZone === "Asia/Jerusalem" || timeZone === "Asia/Tel_Aviv" ? "ils" : "usd";
  if (wanted in options) return wanted;
  return Object.keys(options)[0] ?? null;
}

export function formatPrice(cents: number, currency: string, locale: string): string {
  return new Intl.NumberFormat(locale === "he" ? "he-IL" : "en-US", {
    style: "currency",
    currency: currency.toUpperCase(),
    maximumFractionDigits: cents % 100 === 0 ? 0 : 2,
  }).format(cents / 100);
}
