import { createClient } from "../utils/supabase/client";
import { API_BASE_URL } from "./apiBase";
import { START_TEXT } from "./startI18n";
import type { StartLang } from "./startLang";
import type { Locale } from "../types/menu";

/** A translated name/description of one language. */
export type DraftText = { name: string; description?: string | null };

/** Something the scan was not sure about; the owner should look at the dish. */
export type ScanFlag =
  | "price_missing"
  | "price_unclear"
  | "price_outlier"
  | "name_unclear"
  | "single_read"
  | "duplicate";

/** The wizard's menu: the source language on `name`/`description`, other languages in `translations`. */
export type DraftSize = { name: string; price: number; translations: Partial<Record<Locale, DraftText>> };
export type DraftItem = {
  name: string;
  description: string | null;
  base_price: number;
  image_url?: string | null;
  translations: Partial<Record<Locale, DraftText>>;
  /** A dish in several sizes; `base_price` is then the cheapest one. */
  sizes?: DraftSize[];
  /** 1-based number of the menu photo the dish was read from. */
  page?: number | null;
  flags?: ScanFlag[];
};
export type DraftCategory = {
  name: string;
  translations: Partial<Record<Locale, DraftText>>;
  items: DraftItem[];
};
export type DraftMenu = {
  categories: DraftCategory[];
  banner_image_url?: string | null;
  /** Photo numbers the scan could not read at all, or only partly. */
  failed_pages?: number[];
  unclear_pages?: number[];
};

/** The source language first, then every language that has translated text. */
export function menuLanguages(menu: DraftMenu | null | undefined, source: Locale): Locale[] {
  const found: Locale[] = [];
  for (const cat of menu?.categories ?? []) {
    const groups = [cat.translations, ...cat.items.map((i) => i.translations)];
    for (const group of groups) {
      for (const [code, text] of Object.entries(group ?? {}) as [Locale, DraftText | undefined][]) {
        if (code !== source && !found.includes(code) && (text?.name?.trim() || text?.description?.trim())) {
          found.push(code);
        }
      }
    }
  }
  return [source, ...found];
}

export type DraftStatus = "details" | "uploaded" | "parsing" | "parsed" | "failed" | "published";

export type Draft = {
  id: string;
  restaurant_name: string;
  slug: string;
  default_locale: Locale;
  currency: string;
  status: DraftStatus;
  image_urls: string[];
  parse_started_at?: string | null;
  parsed_menu: DraftMenu | null;
  error: string | null;
  /** Set when the draft adds a menu to an existing restaurant instead of creating one. */
  target_restaurant_id?: string | null;
  menu_name?: string | null;
};

export type OnboardingStatus = {
  restaurants_owned: number;
  max_restaurants: number;
  can_create: boolean;
  parses_used: number;
  parse_limit: number;
  parse_limit_period: "day" | "month" | "total";
};

export type SlugCheck = { available: boolean; reason: string | null; suggestions: string[] };

export type PublishResult = {
  restaurant_slug: string;
  /** Only when a menu was added to an existing restaurant. */
  menu_slug?: string;
  menu_path: string;
  admin_path: string;
  items_imported: number;
};

/** Error from the onboarding API; `reason` is a stable code the UI maps to a message. */
export class OnboardingError extends Error {
  constructor(
    public reason: string,
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { data } = await createClient().auth.getSession();
  const token = data.session?.access_token;
  if (!token) throw new OnboardingError("auth_required", "Sign in first.", 401);
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  const res = await fetch(`${API_BASE_URL}/api/onboarding${path}`, { ...init, headers });
  if (!res.ok) {
    let reason = "unknown";
    let message = "Request failed";
    try {
      const body = (await res.json()) as { detail?: unknown };
      const d = body.detail;
      if (d && typeof d === "object" && "reason" in d) {
        const obj = d as { reason: string; message?: string };
        reason = obj.reason;
        message = obj.message ?? message;
      } else if (typeof d === "string") {
        message = d;
      }
    } catch {
      /* non-JSON error */
    }
    throw new OnboardingError(reason, message, res.status);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const getStatus = () => call<OnboardingStatus>("/status");
export const checkSlug = (slug: string) =>
  call<SlugCheck>(`/slug-available/${encodeURIComponent(slug)}`);
export type DraftSummary = {
  id: string;
  status: string;
  restaurant_name: string;
  menu_name: string | null;
  target_restaurant_id: string | null;
  updated_at: string | null;
};
export const listDrafts = () => call<{ drafts: DraftSummary[] }>("/drafts").then((r) => r.drafts);
export const getDraft = (id: string) => call<Draft>(`/drafts/${id}`);
export const createDraft = (body: {
  restaurant_name: string;
  slug: string;
  default_locale: string;
  currency: string;
  accept_terms: boolean;
  ui_lang?: string;
  utm?: Record<string, string>;
}) => call<Draft>("/drafts", { method: "POST", body: JSON.stringify(body) });
/** A draft that adds a menu to a restaurant the user already has (Pro and up). */
export const createAddMenuDraft = (restaurantSlug: string, menuName: string) =>
  call<Draft>("/drafts/add-menu", {
    method: "POST",
    body: JSON.stringify({ restaurant_slug: restaurantSlug, menu_name: menuName }),
  });
export const patchDraft = (id: string, body: Partial<Pick<Draft, "restaurant_name" | "slug" | "default_locale" | "currency">> & { parsed_menu?: DraftMenu }) =>
  call<Draft>(`/drafts/${id}`, { method: "PATCH", body: JSON.stringify(body) });
export function uploadDraftImages(id: string, files: File[]) {
  const form = new FormData();
  for (const f of files) form.append("files", f);
  return call<Draft>(`/drafts/${id}/images`, { method: "POST", body: form });
}
export async function uploadDraftMedia(id: string, file: File): Promise<string> {
  const form = new FormData();
  form.append("file", file);
  const res = await call<{ url: string }>(`/drafts/${id}/media`, { method: "POST", body: form });
  return res.url;
}
export const startParse = (id: string) =>
  call<Draft>(`/drafts/${id}/parse`, { method: "POST", body: JSON.stringify({}) });
/** Discard an unfinished draft. Only its owner can; published drafts are kept. */
export const deleteDraft = (id: string) => call<void>(`/drafts/${id}`, { method: "DELETE" });
export const translateDraft = (id: string, targetLocale: Locale) =>
  call<Draft>(`/drafts/${id}/translate`, { method: "POST", body: JSON.stringify({ target_locale: targetLocale }) });

export const publishDraft = (id: string) =>
  call<PublishResult>(`/drafts/${id}/publish`, { method: "POST" });

export { slugFromName } from "./slugify";

/** A user-facing message for an error, in the visitor's language. */
export function errorMessage(err: unknown, lang: StartLang = "en"): string {
  const t = START_TEXT[lang];
  if (err instanceof OnboardingError) return t.errors[err.reason] ?? err.message;
  return err instanceof Error ? err.message : t.somethingWrong;
}
