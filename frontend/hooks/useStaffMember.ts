"use client";

import { useEffect, useState } from "react";

import { fetchStaffContext, type StaffContext } from "@/lib/ownerOrdersApi";

/** What this signed-in user may do here as a waiter; null when they are not staff. */
export function useStaffMember(slug: string, userId: string | null): StaffContext | null {
  const [found, setFound] = useState<{ key: string; context: StaffContext } | null>(null);
  const key = userId ? `${userId}:${slug}` : "";

  useEffect(() => {
    if (!key) return;
    let cancelled = false;
    void fetchStaffContext(slug)
      .then((context) => {
        if (!cancelled) setFound({ key, context });
      })
      .catch(() => {
        // Not staff of this restaurant.
      });
    return () => {
      cancelled = true;
    };
  }, [key, slug]);

  return found && found.key === key ? found.context : null;
}
