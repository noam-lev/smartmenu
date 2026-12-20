import { describe, expect, it } from "vitest";
import { parseConsent } from "../../lib/consent";
import { CONSENT_STRINGS } from "../../lib/consentI18n";
import { LOCALE_CODES } from "../../lib/locales";

describe("consent", () => {
  const now = 1_700_000_000_000;
  it("parses a valid choice", () => {
    expect(parseConsent(JSON.stringify({ v: 1, analytics: true, ts: now - 1000 }), now)?.analytics).toBe(true);
  });
  it("treats missing, malformed, wrong-version and expired choices as undecided", () => {
    expect(parseConsent(null, now)).toBeNull();
    expect(parseConsent("nope", now)).toBeNull();
    expect(parseConsent(JSON.stringify({ v: 2, analytics: true, ts: now }), now)).toBeNull();
    expect(parseConsent(JSON.stringify({ v: 1, analytics: true, ts: now - 366 * 86400000 }), now)).toBeNull();
  });
  it("has complete strings for every supported locale", () => {
    for (const code of LOCALE_CODES) {
      const s = CONSENT_STRINGS[code];
      expect(s, code).toBeTruthy();
      for (const [k, v] of Object.entries(s)) expect(v.trim().length, `${code}.${k}`).toBeGreaterThan(0);
    }
  });
});
