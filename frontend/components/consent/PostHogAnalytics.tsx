"use client";

import { usePathname } from "next/navigation";
import type { PostHog } from "posthog-js";
import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { isAnalyticsPath, POSTHOG_KEY } from "@/lib/analytics";
import { parseConsent, readConsentRaw, subscribeConsent } from "@/lib/consent";
import { loadPostHog } from "@/lib/posthogClient";
import { createClient } from "@/utils/supabase/client";

export default function PostHogAnalytics() {
  const pathname = usePathname() ?? "/";
  const raw = useSyncExternalStore(subscribeConsent, readConsentRaw, () => null);
  const consent = useMemo(() => parseConsent(raw)?.analytics ?? null, [raw]);
  const active = POSTHOG_KEY !== "" && isAnalyticsPath(pathname);
  const [client, setClient] = useState<PostHog | null>(null);

  useEffect(() => {
    if (active) void loadPostHog().then(setClient);
  }, [active]);

  useEffect(() => {
    if (!client || consent === null) return;
    const status = client.get_explicit_consent_status();
    if (consent && status !== "granted") client.opt_in_capturing();
    if (!consent && status !== "denied") client.opt_out_capturing();
  }, [client, consent]);

  // Tie a signed-in owner to the server-side events (same Supabase user id). Only with consent:
  // declining visitors stay anonymous.
  useEffect(() => {
    if (!client || consent !== true) return;
    const { data } = createClient().auth.onAuthStateChange((event, session) => {
      if (session?.user) client.identify(session.user.id);
      else if (event === "SIGNED_OUT") client.reset();
    });
    return () => data.subscription.unsubscribe();
  }, [client, consent]);

  return null;
}
