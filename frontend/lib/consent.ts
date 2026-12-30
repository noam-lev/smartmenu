/**
 * Cookie / storage consent. Strictly necessary storage (sign-in, language, cart, bot check) needs no
 * consent and is always on. Everything else is a category here and must not load before an explicit
 * opt-in. Today the only optional category is `analytics` (PostHog, Vercel Web Analytics + Speed Insights).
 * PostHog still counts visitors who declined, anonymously and with nothing stored on their device.
 * The choice itself is kept in localStorage (it is itself strictly necessary) and expires after a year.
 */
export const CONSENT_KEY = "tafrito_consent";
export const CONSENT_EVENT = "tf-consent-change";
export const OPEN_SETTINGS_EVENT = "tf-open-cookie-settings";
const MAX_AGE_MS = 365 * 24 * 60 * 60 * 1000;

export type ConsentChoice = { v: 1; analytics: boolean; ts: number };

export function parseConsent(raw: string | null | undefined, now: number = Date.now()): ConsentChoice | null {
  if (!raw) return null;
  try {
    const p = JSON.parse(raw) as Partial<ConsentChoice>;
    if (p?.v !== 1 || typeof p.analytics !== "boolean" || typeof p.ts !== "number") return null;
    if (now - p.ts > MAX_AGE_MS || p.ts > now + 60_000) return null;
    return { v: 1, analytics: p.analytics, ts: p.ts };
  } catch {
    return null;
  }
}

export function readConsentRaw(): string | null {
  try {
    return window.localStorage.getItem(CONSENT_KEY);
  } catch {
    return null;
  }
}

export function saveConsent(analytics: boolean): void {
  const choice: ConsentChoice = { v: 1, analytics, ts: Date.now() };
  try {
    window.localStorage.setItem(CONSENT_KEY, JSON.stringify(choice));
  } catch {
    /* storage blocked: the choice only lasts for this page view */
  }
  window.dispatchEvent(new Event(CONSENT_EVENT));
}

export function subscribeConsent(cb: () => void): () => void {
  window.addEventListener(CONSENT_EVENT, cb);
  window.addEventListener("storage", cb);
  return () => {
    window.removeEventListener(CONSENT_EVENT, cb);
    window.removeEventListener("storage", cb);
  };
}

export function openCookieSettings(): void {
  window.dispatchEvent(new Event(OPEN_SETTINGS_EVENT));
}
