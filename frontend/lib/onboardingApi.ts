import { createClient } from "../utils/supabase/client";
import { API_BASE_URL } from "./apiBase";
import type { ParsedMenu } from "./superadminApi";

export type DraftStatus = "details" | "uploaded" | "parsing" | "parsed" | "failed" | "published";

export type Draft = {
  id: string;
  restaurant_name: string;
  slug: string;
  default_locale: "he" | "en";
  currency: string;
  status: DraftStatus;
  image_urls: string[];
  parsed_menu: ParsedMenu | null;
  error: string | null;
};

export type OnboardingStatus = {
  restaurants_owned: number;
  max_restaurants: number;
  can_create: boolean;
  parses_used: number;
  parse_limit: number;
  parse_limit_period: "day" | "total";
};

export type SlugCheck = { available: boolean; reason: string | null; suggestions: string[] };

export type PublishResult = {
  restaurant_slug: string;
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
  return (await res.json()) as T;
}

export const getStatus = () => call<OnboardingStatus>("/status");
export const checkSlug = (slug: string) =>
  call<SlugCheck>(`/slug-available/${encodeURIComponent(slug)}`);
export const getDraft = (id: string) => call<Draft>(`/drafts/${id}`);
export const createDraft = (body: {
  restaurant_name: string;
  slug: string;
  default_locale: string;
  currency: string;
  accept_terms: boolean;
}) => call<Draft>("/drafts", { method: "POST", body: JSON.stringify(body) });
export const patchDraft = (id: string, body: Partial<Pick<Draft, "restaurant_name" | "slug" | "default_locale" | "currency">> & { parsed_menu?: ParsedMenu }) =>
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
export const startParse = (id: string, turnstileToken: string | null) =>
  call<Draft>(`/drafts/${id}/parse`, {
    method: "POST",
    body: JSON.stringify({ turnstile_token: turnstileToken }),
  });
export const publishDraft = (id: string) =>
  call<PublishResult>(`/drafts/${id}/publish`, { method: "POST" });

/** Hebrew-friendly slug suggestion: Latin letters/digits only; Hebrew names fall back to "". */
export function slugFromName(name: string): string {
  return name
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+/, "")
    .slice(0, 40)
    .replace(/-+$/, "");
}

const MESSAGES: Record<string, string> = {
  slug_taken: "הכתובת הזו כבר תפוסה, נסו כתובת אחרת.",
  slug_invalid: "הכתובת צריכה להיות 3 עד 40 תווים: אותיות באנגלית קטנות, ספרות ומקפים.",
  slug_reserved: "הכתובת הזו שמורה למערכת, נסו כתובת אחרת.",
  terms_required: "יש לאשר את תנאי השימוש.",
  restaurant_limit: "הגעתם למספר המסעדות המותר בחשבון. לפתיחת מסעדה נוספת צרו קשר.",
  draft_limit: "יש לכם כבר כמה טיוטות פתוחות. סיימו אחת מהן קודם.",
  trial_parse_limit: "נוצלו שתי סריקות התפריט של תקופת הניסיון. אפשר להמשיך לערוך את התפריט ידנית.",
  daily_parse_limit: "הגעתם למכסת הסריקות היומית, נסו שוב מחר.",
  ip_parse_limit: "יותר מדי סריקות מהרשת הזו היום, נסו שוב מחר.",
  global_parse_limit: "המערכת עמוסה כרגע, נסו שוב מאוחר יותר.",
  captcha_failed: "האימות נכשל, נסו שוב.",
  too_many_images: "אפשר להעלות עד 7 תמונות.",
  file_too_large: "כל קובץ יכול להיות עד 10MB.",
  bad_file_type: "אפשר להעלות תמונות או קובץ PDF אחד.",
  mixed_files: "העלו קובץ PDF אחד או עד 7 תמונות, לא את שניהם.",
  media_limit: "הגעתם למכסת העלאות התמונות היום, נסו שוב מחר.",
  upload_failed: "העלאת התמונות נכשלה, נסו שוב.",
  publish_failed: "הפרסום נכשל ושום דבר לא נשמר. נסו שוב.",
  too_many_checks: "יותר מדי בדיקות, נסו שוב בעוד דקה.",
};

export function errorMessage(err: unknown): string {
  if (err instanceof OnboardingError) return MESSAGES[err.reason] ?? err.message;
  return err instanceof Error ? err.message : "משהו השתבש, נסו שוב.";
}
