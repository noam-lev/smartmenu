"use client";

import { useCallback, useEffect, useRef } from "react";
import { createDinerBeacon, dinerSource, dinerTable, type DinerEventType } from "@/lib/dinerBeacon";
import { isStaffRequest } from "@/lib/staffMode";

type Ids = { item_id?: string; category_id?: string };

/**
 * Counts a diner's visit to one menu. `enabled` is false for signed-in people (owners and
 * staff looking at their own menu). Returns a function that records one more action.
 */
export function useDinerBeacon(slug: string, menuId: string | undefined, locale: string, enabled: boolean) {
  const beacon = useRef<ReturnType<typeof createDinerBeacon> | null>(null);
  const seenCategories = useRef(new Set<string>());
  const viewedLocale = useRef(locale);

  useEffect(() => {
    if (!enabled || !menuId || isStaffRequest(window.location.search)) return;
    const created = createDinerBeacon(slug, menuId, dinerSource(window.location.search), dinerTable(window.location.search));
    beacon.current = created;
    seenCategories.current = new Set();
    created.add({ type: "menu_viewed", locale: viewedLocale.current });
    return () => {
      created.close();
      beacon.current = null;
    };
  }, [slug, menuId, enabled]);

  useEffect(() => {
    if (viewedLocale.current === locale) return;
    viewedLocale.current = locale;
    beacon.current?.add({ type: "language_changed", locale });
  }, [locale]);

  return useCallback((type: DinerEventType, ids: Ids = {}) => {
    if (type === "category_viewed") {
      if (!ids.category_id || seenCategories.current.has(ids.category_id)) return;
      if (!beacon.current) return;
      seenCategories.current.add(ids.category_id);
    }
    beacon.current?.add({ type, locale: viewedLocale.current, ...ids });
  }, []);
}
