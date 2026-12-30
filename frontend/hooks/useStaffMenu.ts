"use client";

import { useEffect, useMemo, useState } from "react";

import { fetchStaffMenu } from "@/lib/menuApi";
import type { Locale, SlimMenuPayload } from "@/types/menu";

/**
 * Owners and waiters also see the hidden dishes on the menu page. For a signed-in team member
 * the public categories are swapped for the staff ones; everyone else gets `payload` as is.
 */
export function useStaffMenu(
  payload: SlimMenuPayload | null,
  slug: string,
  userId: string | null,
  lang: Locale | undefined,
  menuSlug?: string,
) {
  const [found, setFound] = useState<{ base: SlimMenuPayload; staff: SlimMenuPayload } | null>(null);

  useEffect(() => {
    if (!payload || !userId) return;
    let cancelled = false;
    void fetchStaffMenu(slug, lang, menuSlug)
      .then((staff) => {
        if (!cancelled && staff) setFound({ base: payload, staff });
      })
      .catch(() => {
        // The public menu stays on screen.
      });
    return () => {
      cancelled = true;
    };
    // `payload` changes exactly when the public menu was reloaded (language or menu switch).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [payload, slug, userId]);

  return useMemo(() => {
    if (!payload || !userId || !found || found.base !== payload) return payload;
    if (found.staff.menu.id !== payload.menu.id) return payload;
    return { ...payload, menu: { ...payload.menu, categories: found.staff.menu.categories } };
  }, [payload, userId, found]);
}
