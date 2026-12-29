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
