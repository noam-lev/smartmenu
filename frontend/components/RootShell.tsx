import "../app/fonts/fonts.css";
import "../app/globals.css";
import ConsentAnalytics from "./consent/ConsentAnalytics";
import CouponCapture from "./CouponCapture";
import CookieConsent from "./consent/CookieConsent";
import PostHogAnalytics from "./consent/PostHogAnalytics";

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
      className="h-full antialiased"
    >
      <body className="min-h-[100dvh] flex flex-col font-sans tracking-tight leading-snug">
        {children}
        <CouponCapture />
        <ConsentAnalytics />
        <PostHogAnalytics />
        <CookieConsent />
      </body>
    </html>
  );
}
