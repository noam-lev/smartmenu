import { Assistant, Geist_Mono } from "next/font/google";
import "../app/globals.css";
import ConsentAnalytics from "./consent/ConsentAnalytics";
import CookieConsent from "./consent/CookieConsent";
import PostHogAnalytics from "./consent/PostHogAnalytics";

const assistant = Assistant({
  variable: "--font-assistant",
  subsets: ["latin", "hebrew"],
  weight: ["400", "500", "600", "700"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

/** The <html>/<body> shell shared by every root layout; only `lang` and `dir` differ. */
export function RootShell({
  lang,
  dir,
  children,
}: Readonly<{ lang: string; dir?: "ltr" | "rtl"; children: React.ReactNode }>) {
  return (
    <html
      lang={lang}
      dir={dir}
      className={`${assistant.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-[100dvh] flex flex-col font-sans tracking-tight leading-snug">
        {children}
        <ConsentAnalytics />
        <PostHogAnalytics />
        <CookieConsent />
      </body>
    </html>
  );
}
