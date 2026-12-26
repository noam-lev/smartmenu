"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { useTenantLocale } from "../../../context/TenantLocaleContext";
import { getBilling } from "../../../lib/billingApi";
import { billingMessages } from "../../../lib/billingI18n";

/** Shown to the owner on every admin page while the last subscription payment has failed. */
export default function PastDueBanner() {
  const params = useParams<{ restaurant_slug: string }>();
  const pathname = usePathname();
  const { locale, isRtl } = useTenantLocale();
  const slug = params?.restaurant_slug;
  const [pastDue, setPastDue] = useState(false);

  useEffect(() => {
    if (!slug) return;
    let cancelled = false;
    getBilling(slug)
      .then((summary) => {
        if (!cancelled) setPastDue(Boolean(summary.past_due));
      })
      .catch(() => {
        // Not the owner, or billing unavailable: no banner.
      });
    return () => {
      cancelled = true;
    };
  }, [slug]);

  if (!pastDue || !slug || pathname?.endsWith("/billing")) return null;
  const t = billingMessages(locale);
  return (
    <div
      role="alert"
      dir={isRtl ? "rtl" : "ltr"}
      className="flex flex-wrap items-center justify-center gap-3 bg-red-50 px-4 py-2 text-sm text-red-700"
    >
      <span>{t.pastDueBanner}</span>
      <Link href={`/restaurants/${slug}/admin/billing`} className="font-semibold underline">
        {t.pastDueAction}
      </Link>
    </div>
  );
}
