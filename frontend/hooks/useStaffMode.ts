"use client";

import { useEffect, useState, useSyncExternalStore } from "react";

import { fetchStaffContext, type StaffContext } from "@/lib/ownerOrdersApi";
import { isStaffRequest } from "@/lib/staffMode";

const noSubscribe = () => () => {};

/** Whether this page was opened as waiter mode, and whether the server agrees. */
export function useStaffMode(slug: string, userId: string | null) {
  const requested = useSyncExternalStore(noSubscribe, () => isStaffRequest(window.location.search), () => false);
  const [result, setResult] = useState<{ context: StaffContext | null } | null>(null);

  useEffect(() => {
    if (!requested || !userId) return;
    fetchStaffContext(slug)
      .then((context) => setResult({ context }))
      .catch(() => setResult({ context: null }));
  }, [slug, userId, requested]);

  const context = userId && result?.context?.can_order ? result.context : null;
  return { requested, context, refused: requested && Boolean(userId && result) && !context };
}
