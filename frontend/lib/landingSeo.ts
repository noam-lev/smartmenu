import type { Metadata } from "next";
import type { LandingLocale } from "@/components/marketing/landingDictionary";
import { getSiteUrl } from "@/lib/siteUrl";

export const LANDING_LOCALES: readonly LandingLocale[] = ["en", "he"];
export const LANG_COOKIE = "tf_lang";

const META: Record<LandingLocale, { title: string; description: string; ogLocale: string }> = {
  en: {
    title: "Tafrito — Turn a photo of your menu into a smart digital menu",
    description:
      "Snap your printed menu and get a branded mobile menu with QR codes and smart upsells in minutes. Start free for 30 days.",
    ogLocale: "en_US",
  },
  he: {
    title: "Tafrito — תפריט דיגיטלי חכם למסעדות",
    description:
      "מצלמים את התפריט המודפס ומקבלים תוך דקות תפריט דיגיטלי ממותג עם QR והצעות מכירה חכמות. 30 יום חינם.",
    ogLocale: "he_IL",
  },
};

/** Search-engine indexing is off until launch; set NEXT_PUBLIC_ALLOW_INDEXING=true to open it. */
export function indexingAllowed(): boolean {
  return process.env.NEXT_PUBLIC_ALLOW_INDEXING === "true";
}

export function landingMetadata(locale: LandingLocale): Metadata {
  const m = META[locale];
  const site = getSiteUrl();
  return {
    metadataBase: new URL(site),
    title: m.title,
    description: m.description,
    alternates: {
      canonical: `${site}/${locale}`,
      languages: { en: `${site}/en`, he: `${site}/he`, "x-default": `${site}/en` },
    },
    robots: indexingAllowed() ? { index: true, follow: true } : { index: false, follow: false },
    openGraph: {
      title: m.title,
      description: m.description,
      url: `${site}/${locale}`,
      siteName: "Tafrito",
      images: [{ url: "/og-image.png", width: 1200, height: 630 }],
      locale: m.ogLocale,
      alternateLocale: locale === "en" ? ["he_IL"] : ["en_US"],
      type: "website",
    },
    twitter: { card: "summary_large_image", title: m.title, description: m.description, images: ["/og-image.png"] },
  };
}

/** Pick a landing locale from the saved choice, else Accept-Language, else English. */
export function pickLandingLocale(cookieValue: string | undefined, acceptLanguage: string | null): LandingLocale {
  if (cookieValue === "he" || cookieValue === "en") return cookieValue;
  const first = (acceptLanguage ?? "").split(",")[0]?.trim().toLowerCase() ?? "";
  return first.startsWith("he") || first.startsWith("iw") ? "he" : "en";
}
