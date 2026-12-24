"use client";

import { usePathname } from "next/navigation";
import type { PostHog } from "posthog-js";
import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { isAnalyticsPath, POSTHOG_HOST, POSTHOG_KEY } from "@/lib/analytics";
import { parseConsent, readConsentRaw, subscribeConsent } from "@/lib/consent";
import { createClient } from "@/utils/supabase/client";

let loading: Promise<PostHog> | null = null;

function loadPostHog(): Promise<PostHog> {
  loading ??= import("posthog-js").then(({ default: posthog }) => {
    posthog.init(POSTHOG_KEY, {
      api_host: POSTHOG_HOST,
      // Nothing is stored or sent before the banner is answered; visitors who decline are
      // counted anonymously (server-side daily hash), with nothing kept on their device.
      cookieless_mode: "on_reject",
      person_profiles: "identified_only",
      advanced_disable_flags: true, // no feature flags yet: skip the request
      autocapture: false,
      capture_pageview: "history_change",
      capture_pageleave: true,
      capture_dead_clicks: false,
      capture_heatmaps: false,
      capture_performance: false,
      capture_exceptions: true,
      disable_session_recording: true,
      // A client-side navigation from an app page to a restaurant's menu stops the reporting.
      before_send: (event) => (isAnalyticsPath(window.location.pathname) ? event : null),
    });
    return posthog;
  });
  return loading;
}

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
