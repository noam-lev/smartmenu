/** Canonical production origin. Used only when nothing else identifies the deployment. */
export const PRODUCTION_SITE_URL = "https://tafrito.com";

function normalizeOrigin(raw: string | undefined | null): string | null {
  const value = raw?.trim();
  if (!value) return null;
  const withProtocol = /^https?:\/\//i.test(value) ? value : `https://${value}`;
  try {
    return new URL(withProtocol).origin;
  } catch {
    return null;
  }
}

/**
 * Public origin of this deployment, for server-rendered absolute URLs
 * (metadataBase, Open Graph, canonical links).
 *
 * Order: NEXT_PUBLIC_SITE_URL (explicit) → Vercel preview URL (VERCEL_ENV=preview)
 * → production default. Production is unchanged unless the env var is set.
 */
export function getSiteUrl(env: NodeJS.ProcessEnv = process.env): string {
  const explicit = normalizeOrigin(env.NEXT_PUBLIC_SITE_URL);
  if (explicit) return explicit;
  if (env.VERCEL_ENV === "preview") {
    const preview = normalizeOrigin(env.VERCEL_BRANCH_URL) ?? normalizeOrigin(env.VERCEL_URL);
    if (preview) return preview;
  }
  return PRODUCTION_SITE_URL;
}

/**
 * Origin for browser-side links (OAuth redirectTo, QR codes): the page's own
 * origin wins, so any domain serving the app links back to itself.
 */
export function getClientOrigin(): string {
  if (typeof window !== "undefined") return window.location.origin;
  return getSiteUrl();
}
