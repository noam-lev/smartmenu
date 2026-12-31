import type { TaxCountry } from "./ownerOrdersApi";
import { createClient as createSupabaseBrowserClient } from "../utils/supabase/client";

import { API_BASE_URL } from "./apiBase";

let supabaseClient: ReturnType<typeof createSupabaseBrowserClient> | null = null;

function getSupabaseClient() {
  if (!supabaseClient) {
    supabaseClient = createSupabaseBrowserClient();
  }
  return supabaseClient;
}

function readDetailFromBody(text: string): string {
  try {
    const parsed = JSON.parse(text) as { detail?: unknown };
    if (typeof parsed.detail === "string") {
      return parsed.detail;
    }
    if (parsed.detail !== undefined) {
      return JSON.stringify(parsed.detail);
    }
  } catch {
    /* ignore */
  }
  return text || "Request failed";
}

async function getAuthHeaders(
  includeJsonContentType = true,
): Promise<HeadersInit> {
  const supabase = getSupabaseClient();
  const {
    data: { session },
  } = await supabase.auth.getSession();
  const accessToken = session?.access_token;
  if (!accessToken) {
    throw new Error("Authentication required. Please log in.");
  }
  return {
    ...(includeJsonContentType ? { "Content-Type": "application/json" } : {}),
    Authorization: `Bearer ${accessToken}`,
  };
}

async function superadminApiFetch(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  const headers = await getAuthHeaders(false);
  const merged = new Headers(init.headers);
  for (const [k, v] of Object.entries(headers)) {
    merged.set(k, v);
  }
  return fetch(`${API_BASE_URL}${path}`, { ...init, headers: merged });
}

// ---------------------------------------------------------------------------
// Auth check
// ---------------------------------------------------------------------------

export async function pingSuperadmin(): Promise<"ok" | "mfa_required" | "no"> {
  try {
    const response = await superadminApiFetch("/api/superadmin/ping");
    if (response.ok) return "ok";
    return (await response.text()).includes("mfa_required") ? "mfa_required" : "no";
  } catch {
    return "no";
  }
}

// ---------------------------------------------------------------------------
// Menu parsing & import
// ---------------------------------------------------------------------------

export type ParsedItem = {
  name_he: string;
  name_en: string;
  description_he: string | null;
  description_en: string | null;
  base_price: number;
  /** Self-serve wizard only: an uploaded dish photo. */
  image_url?: string | null;
};

export type ParsedCategory = {
  name_he: string;
  name_en: string;
  items: ParsedItem[];
};

export type ParsedMenu = {
  categories: ParsedCategory[];
  /** Self-serve wizard only: an uploaded banner. */
  banner_image_url?: string | null;
};

export type RestaurantImportPayload = {
  restaurant_name: string;
  restaurant_slug: string;
  categories: ParsedCategory[];
};

export const MAX_MENU_PARSE_IMAGES = 7;

export async function parseMenuImage(file: File): Promise<ParsedMenu> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await superadminApiFetch("/api/superadmin/magic-parse", {
    method: "POST",
    body: formData,
  });

  const raw = await response.text();
  if (!response.ok) {
    throw new Error(readDetailFromBody(raw));
  }

  return JSON.parse(raw) as ParsedMenu;
}

export type ParseMenuBatchOptions = {
  /** Fires when the upload body has been sent (before server processing). */
  onUploadComplete?: () => void;
};

async function postMenuBatchFormData(
  formData: FormData,
  options?: ParseMenuBatchOptions,
): Promise<ParsedMenu> {
  const headers = await getAuthHeaders(false);
  const url = `${API_BASE_URL}/api/superadmin/magic-parse-batch`;

  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", url);

    for (const [key, value] of Object.entries(headers)) {
      xhr.setRequestHeader(key, value);
    }

    xhr.upload.addEventListener("load", () => {
      options?.onUploadComplete?.();
    });

    xhr.addEventListener("load", () => {
      const raw = xhr.responseText;
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(raw) as ParsedMenu);
        } catch {
          reject(new Error("Invalid response from server."));
        }
        return;
      }
      reject(new Error(readDetailFromBody(raw)));
    });

    xhr.addEventListener("error", () => {
      reject(new Error("Network error while parsing menu."));
    });

    xhr.addEventListener("abort", () => {
      reject(new Error("Menu parse request was cancelled."));
    });

    xhr.send(formData);
  });
}

export async function parseMenuImages(
  files: File[],
  options?: ParseMenuBatchOptions,
): Promise<ParsedMenu> {
  if (files.length === 0) {
    throw new Error("Upload one PDF or at least one image.");
  }
  if (files.length > MAX_MENU_PARSE_IMAGES) {
    throw new Error(
      `Maximum ${MAX_MENU_PARSE_IMAGES} images allowed per batch.`,
    );
  }

  const formData = new FormData();
  for (const file of files) {
    formData.append("files", file);
  }

  return postMenuBatchFormData(formData, options);
}

export async function importRestaurant(
  data: RestaurantImportPayload,
): Promise<{ success: boolean; message: string; restaurant_slug: string }> {
  const response = await superadminApiFetch(
    "/api/superadmin/restaurants/import",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    },
  );

  const raw = await response.text();
  if (!response.ok) {
    throw new Error(readDetailFromBody(raw));
  }

  return JSON.parse(raw) as {
    success: boolean;
    message: string;
    restaurant_slug: string;
  };
}

// ---------------------------------------------------------------------------
// Restaurant management types
// ---------------------------------------------------------------------------

export type RestaurantListItem = {
  id: string;
  name: string;
  slug: string;
  is_active: boolean;
  created_at: string;
  plan_tier: string;
  member_count: number;
  menu_count: number;
  active_menu_count: number;
};

export type RestaurantDetail = {
  id: string;
  name: string;
  slug: string;
  is_active: boolean;
  created_at: string;
  theme_color: string;
  currency: string;
  default_locale: string | null;
  translations: Record<string, Record<string, string>> | null;
  banner_image_url: string | null;
  social_links: Record<string, string> | null;
};

export type RestaurantMember = {
  user_id: string;
  role: string;
  email: string | null;
};

export type RestaurantSubscription = {
  plan_tier: string;
  status: string;
  /** "polar" when the plan is billed through Polar (then the manual form is locked). */
  payment_provider?: string | null;
  billing_interval?: string | null;
  current_period_end?: string | null;
  cancel_at_period_end?: boolean;
  past_due?: boolean;
};

export type RestaurantMenu = {
  id: string;
  name: string;
  is_active: boolean;
  item_count: number;
};

export type RestaurantDetailResponse = {
  restaurant: RestaurantDetail;
  members: RestaurantMember[];
  subscription: RestaurantSubscription;
  menus: RestaurantMenu[];
};

// ---------------------------------------------------------------------------
// Restaurant management API helpers
// ---------------------------------------------------------------------------

export async function fetchRestaurants(params: {
  search?: string;
  is_active?: boolean;
  offset?: number;
  limit?: number;
}): Promise<{ restaurants: RestaurantListItem[]; total: number }> {
  const qs = new URLSearchParams();
  if (params.search) qs.set("search", params.search);
  if (params.is_active !== undefined)
    qs.set("is_active", String(params.is_active));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  if (params.limit !== undefined) qs.set("limit", String(params.limit));

  const query = qs.toString();
  const response = await superadminApiFetch(
    `/api/superadmin/restaurants${query ? `?${query}` : ""}`,
  );
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as {
    restaurants: RestaurantListItem[];
    total: number;
  };
}

export async function fetchRestaurantDetail(
  slug: string,
): Promise<RestaurantDetailResponse> {
  const response = await superadminApiFetch(
    `/api/superadmin/restaurants/${slug}`,
  );
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as RestaurantDetailResponse;
}

export async function patchRestaurant(
  slug: string,
  fields: {
    name?: string;
    slug?: string;
    is_active?: boolean;
    theme_color?: string;
    currency?: string;
    default_locale?: string;
  },
): Promise<{ success: boolean; slug: string }> {
  const response = await superadminApiFetch(
    `/api/superadmin/restaurants/${slug}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(fields),
    },
  );
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as { success: boolean; slug: string };
}

export async function addRestaurantMember(
  slug: string,
  email: string,
  role: string,
): Promise<{ success: boolean; member: RestaurantMember }> {
  const response = await superadminApiFetch(
    `/api/superadmin/restaurants/${slug}/members`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, role }),
    },
  );
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as { success: boolean; member: RestaurantMember };
}

export async function updateMemberRole(
  slug: string,
  userId: string,
  role: string,
): Promise<{ success: boolean; role: string }> {
  const response = await superadminApiFetch(
    `/api/superadmin/restaurants/${slug}/members/${userId}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role }),
    },
  );
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as { success: boolean; role: string };
}

export async function removeMember(
  slug: string,
  userId: string,
): Promise<{ success: boolean }> {
  const response = await superadminApiFetch(
    `/api/superadmin/restaurants/${slug}/members/${userId}`,
    { method: "DELETE" },
  );
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as { success: boolean };
}

export async function updateSubscription(
  slug: string,
  planTier: string,
  subscriptionStatus: string = "active",
): Promise<{ success: boolean; subscription: RestaurantSubscription }> {
  const response = await superadminApiFetch(
    `/api/superadmin/restaurants/${slug}/subscription`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        plan_tier: planTier,
        subscription_status: subscriptionStatus,
      }),
    },
  );
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as {
    success: boolean;
    subscription: RestaurantSubscription;
  };
}

export async function cancelPolarSubscription(slug: string, immediate: boolean): Promise<void> {
  const response = await superadminApiFetch(`/api/superadmin/restaurants/${slug}/subscription/cancel`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ immediate }),
  });
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
}

export type RefundPreview = {
  currency: string | null;
  paid_total: number;
  /** Paid before tax; Polar refunds in net cents and adds the matching tax itself. */
  paid_net: number;
  tax_amount: number;
  already_refunded: number;
  /** Net cents still refundable on the order. */
  refundable: number;
  period_start: string | null;
  period_end: string | null;
  /** Cents for the unused part of the paid period. */
  suggested_amount: number;
};

export async function getRefundPreview(slug: string): Promise<RefundPreview> {
  const response = await superadminApiFetch(`/api/superadmin/restaurants/${slug}/subscription/refund-preview`);
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as RefundPreview;
}

export async function cancelAndRefund(slug: string, amountCents: number): Promise<void> {
  const response = await superadminApiFetch(`/api/superadmin/restaurants/${slug}/subscription/cancel-and-refund`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ amount: amountCents }),
  });
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
}

export async function detachPolarSubscription(slug: string): Promise<void> {
  const response = await superadminApiFetch(`/api/superadmin/restaurants/${slug}/subscription/detach`, {
    method: "POST",
  });
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
}

// ---------------------------------------------------------------------------
// Onboarding wizard helpers
// ---------------------------------------------------------------------------

export async function checkSlugAvailability(
  slug: string,
): Promise<{ available: boolean }> {
  const response = await superadminApiFetch(
    `/api/superadmin/restaurants/check-slug/${encodeURIComponent(slug)}`,
  );
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as { available: boolean };
}

export async function superadminUploadImage(
  file: File,
): Promise<{ public_url: string }> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await superadminApiFetch("/api/superadmin/upload-image", {
    method: "POST",
    body: formData,
  });
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as { public_url: string };
}

export type OnboardPayload = {
  restaurant_name: string;
  restaurant_slug: string;
  categories: ParsedCategory[];
  currency: string;
  default_locale: string;
  banner_image_url: string | null;
  qr_logo_url: string | null;
  item_images: Record<string, string>;
  owner_email: string | null;
  plan_tier: string;
};

export type OnboardResult = {
  success: boolean;
  restaurant_slug: string;
  restaurant_name: string;
  categories_imported: number;
  items_imported: number;
  owner_linked: boolean;
};

export async function onboardRestaurant(
  data: OnboardPayload,
): Promise<OnboardResult> {
  const response = await superadminApiFetch(
    "/api/superadmin/restaurants/onboard",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    },
  );
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as OnboardResult;
}

// ---------------------------------------------------------------------------
// Plan limits (items / categories per plan)
// ---------------------------------------------------------------------------

export type PlanLimitTier = {
  /** Limits that mean nothing on this plan (menus without the several-menus feature). */
  locked?: string[];
  tier: string;
  defaults: Record<string, number>;
  values: Record<string, number>;
};

export type PlanLimitsResponse = { keys: string[]; tiers: PlanLimitTier[] };

export async function fetchPlanLimits(): Promise<PlanLimitsResponse> {
  const response = await superadminApiFetch("/api/superadmin/plan-limits");
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as PlanLimitsResponse;
}

export async function savePlanLimits(
  overrides: Record<string, Record<string, number>>,
): Promise<PlanLimitsResponse> {
  const response = await superadminApiFetch("/api/superadmin/plan-limits", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(overrides),
  });
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as PlanLimitsResponse;
}

export type FeatureFlags = { free_gets_pro_ordering: boolean };

export async function fetchFeatureFlags(): Promise<FeatureFlags> {
  const response = await superadminApiFetch("/api/superadmin/feature-flags");
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as FeatureFlags;
}

export async function saveFeatureFlags(flags: FeatureFlags): Promise<FeatureFlags> {
  const response = await superadminApiFetch("/api/superadmin/feature-flags", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(flags),
  });
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as FeatureFlags;
}

export async function fetchTaxCountries(): Promise<TaxCountry[]> {
  const response = await superadminApiFetch("/api/superadmin/tax-countries");
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return (JSON.parse(raw) as { countries: TaxCountry[] }).countries;
}

export async function saveTaxCountries(countries: TaxCountry[]): Promise<TaxCountry[]> {
  const response = await superadminApiFetch("/api/superadmin/tax-countries", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ countries }),
  });
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return (JSON.parse(raw) as { countries: TaxCountry[] }).countries;
}

export type PlatformStats = {
  restaurants: { total: number; new_30d: number };
  active_7d: number;
  active_30d: number;
  trials: number;
  trials_ending: { name: string; slug: string; ends_at: string }[];
  plans: { plan: string; provider: string; interval: string | null; count: number }[];
  canceling: number;
  past_due: number;
  canceled_30d: number;
  scans: { plan: string; ok: number; failed: number }[];
  top: { name: string; slug: string; plan: string; views: number; orders: number }[];
};

export async function fetchPlatformStats(): Promise<PlatformStats> {
  const response = await superadminApiFetch("/api/superadmin/stats");
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as PlatformStats;
}

// ---------------------------------------------------------------------------
// Discount codes (stored in Polar)
// ---------------------------------------------------------------------------

export type SuperadminCoupon = {
  id: string;
  name: string;
  code: string | null;
  type: "percentage" | "fixed";
  basis_points: number | null;
  amounts: Record<string, number> | null;
  duration: "once" | "forever" | "repeating";
  duration_in_months: number | null;
  starts_at: string | null;
  ends_at: string | null;
  max_redemptions: number | null;
  max_redemptions_per_customer: number | null;
  redemptions_count: number | null;
  /** "tier:interval"; empty = every plan. */
  products: string[];
  usable: boolean;
};

export type NewCoupon = {
  name: string;
  code: string;
  type: "percentage" | "fixed";
  percent?: number;
  amounts?: Record<string, number>;
  duration: "once" | "forever" | "repeating";
  duration_in_months?: number;
  starts_at?: string;
  ends_at?: string;
  max_redemptions?: number;
  max_redemptions_per_customer?: number;
  products: string[];
};

export async function fetchCoupons(): Promise<{ coupons: SuperadminCoupon[]; plans: string[] }> {
  const response = await superadminApiFetch("/api/superadmin/coupons");
  const raw = await response.text();
  if (!response.ok) throw new Error(readDetailFromBody(raw));
  return JSON.parse(raw) as { coupons: SuperadminCoupon[]; plans: string[] };
}

export async function createCoupon(coupon: NewCoupon): Promise<void> {
  const response = await superadminApiFetch("/api/superadmin/coupons", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(coupon),
  });
  if (!response.ok) throw new Error(readDetailFromBody(await response.text()));
}

export async function deleteCoupon(id: string): Promise<void> {
  const response = await superadminApiFetch(`/api/superadmin/coupons/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
  if (!response.ok) throw new Error(readDetailFromBody(await response.text()));
}
