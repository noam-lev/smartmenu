import type { PostHog } from "posthog-js";
import { isAnalyticsPath, POSTHOG_HOST, POSTHOG_KEY } from "./analytics";

let loading: Promise<PostHog> | null = null;

export function loadPostHog(): Promise<PostHog> {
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

/** A product event from the browser. Dropped without a key, on diner pages and before the banner is answered. */
export function track(event: string, properties?: Record<string, string | number | boolean>): void {
  if (!POSTHOG_KEY || typeof window === "undefined" || !isAnalyticsPath(window.location.pathname)) return;
  void loadPostHog()
    .then((client) => client.capture(event, properties))
    .catch(() => undefined);
}
