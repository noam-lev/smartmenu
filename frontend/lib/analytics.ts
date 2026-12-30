/**
 * Product analytics (PostHog) rules. The SDK loads only when NEXT_PUBLIC_POSTHOG_KEY is set
 * (production), and never on diner-facing menu pages: those are counted by us, not by PostHog.
 */
export const POSTHOG_KEY = process.env.NEXT_PUBLIC_POSTHOG_KEY ?? "";
export const POSTHOG_HOST = process.env.NEXT_PUBLIC_POSTHOG_HOST || "https://eu.i.posthog.com";

const APP_ROOTS = new Set(["", "en", "he", "start", "auth", "login", "privacy", "terms", "superadmin"]);

/** Marketing, signup and owner-admin pages. Everything else is a restaurant's public page. */
export function isAnalyticsPath(pathname: string): boolean {
  const [, first = "", , third = ""] = pathname.split("/");
  return APP_ROOTS.has(first) || (first === "restaurants" && third === "admin");
}

export const UTM_KEYS = ["utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"] as const;

/** The campaign parameters of a query string. They travel in links only; nothing is stored. */
export function utmParams(search: string): Record<string, string> {
  const params = new URLSearchParams(search);
  return Object.fromEntries(
    UTM_KEYS.flatMap((key) => {
      const value = params.get(key)?.slice(0, 100);
      return value ? [[key, value]] : [];
    }),
  );
}

/** `path` with the current page's campaign parameters added. */
export function withUtm(path: string, search: string): string {
  const utm = new URLSearchParams(utmParams(search)).toString();
  return utm ? `${path}${path.includes("?") ? "&" : "?"}${utm}` : path;
}
