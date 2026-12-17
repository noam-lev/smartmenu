import type { Metadata } from "next";
import { headers } from "next/headers";
import { RootShell } from "../../components/RootShell";
import { getSiteUrl } from "@/lib/siteUrl";
import { resolveWizardLang } from "@/lib/resolveLang";

export const metadata: Metadata = {
  metadataBase: new URL(getSiteUrl()),
  title: "Create your digital menu | Tafrito",
  icons: {
    icon: [{ url: "/icon.svg", type: "image/svg+xml" }],
    apple: [{ url: "/apple-icon.png", type: "image/png", sizes: "180x180" }],
  },
  robots: { index: false, follow: false },
};

/** <html lang/dir> from the server; the middleware sets x-tf-lang from ?lang=, the tf_lang cookie and Accept-Language. */
export default async function WizardLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const h = await headers();
  const lang = resolveWizardLang(h.get("x-tf-lang"), null, null);
  return (
    <RootShell lang={lang} dir={lang === "he" ? "rtl" : "ltr"}>
      {children}
    </RootShell>
  );
}
