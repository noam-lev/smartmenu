import type { Metadata } from "next";
import { headers } from "next/headers";
import { isLocaleCode, isRtlCode } from "@/lib/locales";
import { RootShell } from "../../components/RootShell";
import { getSiteUrl } from "@/lib/siteUrl";

export const metadata: Metadata = {
  metadataBase: new URL(getSiteUrl()),
  title: "Tafrito — תפריט דיגיטלי חכם למסעדות",
  description:
    "הפוך את התפריט שלך לכלי מכירה עוצמתי. חוויית הזמנה מודרנית, מעוצבת ומהירה.",
  icons: {
    icon: [{ url: "/icon.svg", type: "image/svg+xml" }],
    apple: [{ url: "/apple-icon.png", type: "image/png", sizes: "180x180" }],
  },
  robots: { index: false, follow: false },
  openGraph: {
    title: "Tafrito — תפריט דיגיטלי חכם למסעדות",
    description:
      "הפוך את התפריט שלך לכלי מכירה עוצמתי. חוויית הזמנה מודרנית, מעוצבת ומהירה.",
    url: getSiteUrl(),
    siteName: "Tafrito",
    images: [{ url: "/og-image.png", width: 1200, height: 630 }],
    locale: "he_IL",
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: "Tafrito — תפריט דיגיטלי חכם למסעדות",
    description:
      "הפוך את התפריט שלך לכלי מכירה עוצמתי. חוויית הזמנה מודרנית, מעוצבת ומהירה.",
    images: ["/og-image.png"],
  },
};

/**
 * <html lang/dir> follows an explicit ?lang= (set into x-tf-lang by the middleware). Without
 * one, the restaurant's own default language is only known after its data loads, and the
 * client sets lang/dir then; the server shell keeps Hebrew, the language of the app UI pages.
 */
export default async function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const requested = (await headers()).get("x-tf-site-lang");
  const lang = isLocaleCode(requested) ? requested : "he";
  return (
    <RootShell lang={lang} dir={isRtlCode(lang) ? "rtl" : "ltr"}>
      {children}
    </RootShell>
  );
}
