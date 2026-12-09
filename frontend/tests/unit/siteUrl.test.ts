import { describe, expect, it } from "vitest";
import { getSiteUrl, PRODUCTION_SITE_URL } from "../../lib/siteUrl";

const env = (e: Record<string, string>) => e as unknown as NodeJS.ProcessEnv;

describe("getSiteUrl", () => {
  it("defaults to production", () => {
    expect(getSiteUrl(env({}))).toBe(PRODUCTION_SITE_URL);
  });
  it("prefers NEXT_PUBLIC_SITE_URL and normalizes it", () => {
    expect(getSiteUrl(env({ NEXT_PUBLIC_SITE_URL: "dev.example.com/" }))).toBe("https://dev.example.com");
  });
  it("uses the Vercel preview URL on preview deployments", () => {
    expect(getSiteUrl(env({ VERCEL_ENV: "preview", VERCEL_URL: "app-abc.vercel.app" }))).toBe("https://app-abc.vercel.app");
  });
  it("ignores Vercel URL in production", () => {
    expect(getSiteUrl(env({ VERCEL_ENV: "production", VERCEL_URL: "app-abc.vercel.app" }))).toBe(PRODUCTION_SITE_URL);
  });
  it("ignores an invalid explicit value", () => {
    expect(getSiteUrl(env({ NEXT_PUBLIC_SITE_URL: "http://" }))).toBe(PRODUCTION_SITE_URL);
  });
});
