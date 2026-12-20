"use client";

import { Analytics } from "@vercel/analytics/next";
import { SpeedInsights } from "@vercel/speed-insights/next";
import { useMemo, useSyncExternalStore } from "react";
import { parseConsent, readConsentRaw, subscribeConsent } from "@/lib/consent";

/** Mounts Vercel Analytics / Speed Insights only after the visitor opted in to statistics. */
export default function ConsentAnalytics() {
  const raw = useSyncExternalStore(subscribeConsent, readConsentRaw, () => null);
  const allowed = useMemo(() => parseConsent(raw)?.analytics === true, [raw]);
  if (!allowed) return null;
  return (
    <>
      <Analytics />
      <SpeedInsights />
    </>
  );
}
