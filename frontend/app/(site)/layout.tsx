import type { Metadata } from "next";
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

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return <RootShell lang="he">{children}</RootShell>;
}
