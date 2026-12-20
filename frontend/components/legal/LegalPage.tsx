import Link from "next/link";
import CookieSettingsLink from "../consent/CookieSettingsLink";
import { LEGAL } from "../../lib/legal/config";
import type { Section } from "../../lib/legal/terms";

export default function LegalPage({
  lang,
  title,
  sections,
  basePath,
}: {
  lang: "he" | "en";
  title: string;
  sections: Section[];
  basePath: string;
}) {
  const he = lang === "he";
  return (
    <main dir={he ? "rtl" : "ltr"} className="mx-auto max-w-3xl px-5 py-10 text-zinc-800">
      <div className="mb-6 flex items-center justify-between text-sm">
        <Link href="/" className="text-zinc-500 hover:text-zinc-900">Tafrito</Link>
        <Link href={he ? `${basePath}?lang=en` : basePath} className="text-zinc-500 hover:text-zinc-900">
          {he ? "English" : "עברית"}
        </Link>
      </div>
      <h1 className="text-2xl font-semibold text-zinc-900">{title}</h1>
      <p className="mt-1 text-sm text-zinc-500">
        {he ? "עודכן לאחרונה" : "Last updated"}: {LEGAL.updated}
      </p>
      <div className="mt-8 space-y-7">
        {sections.map((s) => (
          <section key={s.h}>
            <h2 className="text-lg font-semibold text-zinc-900">{s.h}</h2>
            {s.p.map((t, i) => (
              <p key={i} className="mt-2 text-[15px] leading-7">{t}</p>
            ))}
          </section>
        ))}
      </div>
      <p className="mt-10 border-t border-zinc-200 pt-4 text-sm">
        <CookieSettingsLink lang={lang} className="text-zinc-500 underline hover:text-zinc-900" />
      </p>
    </main>
  );
}
