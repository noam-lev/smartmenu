"use client";

import { useEffect, useRef, useState } from "react";
import { useTenantLocale } from "../context/TenantLocaleContext";
import { fetchDinerMenu } from "../lib/menuApi";
import { getMenuLoadErrorMessage } from "../lib/menuFetchError";
import { effectiveMenuLang, needsMenuFetch } from "../lib/menuFetchKey";
import {
  parseLangFromSearchParams,
  readLocaleHint,
} from "../lib/tenantLocale";
import { useSearchParams } from "next/navigation";
import type { Locale, SlimMenuPayload } from "../types/menu";

type UseMenuDataOptions = {
  onMenuLoaded?: (data: SlimMenuPayload) => void;
};

export function useMenuData(
  restaurantSlug: string,
  options?: UseMenuDataOptions,
  menuSlug?: string,
) {
  const [menuPayload, setMenuPayload] = useState<SlimMenuPayload | null>(null);
  const [isMenuLoading, setIsMenuLoading] = useState(true);
  const [menuError, setMenuError] = useState<string | null>(null);
  const { locale, applyServerDefaultLocale } = useTenantLocale();
  const searchParams = useSearchParams();
  const urlLang = parseLangFromSearchParams(searchParams);

  // Callbacks and the error locale are read through refs so that their identity
  // changing (which happens right after the first load) does not trigger a refetch.
  const onMenuLoadedRef = useRef(options?.onMenuLoaded);
  const applyDefaultRef = useRef(applyServerDefaultLocale);
  const localeRef = useRef(locale);
  useEffect(() => {
    onMenuLoadedRef.current = options?.onMenuLoaded;
    applyDefaultRef.current = applyServerDefaultLocale;
    localeRef.current = locale;
  });

  const loadedRef = useRef<{
    slug: string;
    lang: Locale | undefined;
    menuSlug?: string;
  } | null>(null);
  const requestedLang: Locale | undefined =
    urlLang ?? readLocaleHint(restaurantSlug) ?? undefined;

  useEffect(() => {
    if (
      !needsMenuFetch({
        slug: restaurantSlug,
        requestedLang,
        menuSlug,
        loaded: loadedRef.current,
      })
    ) {
      return;
    }

    let isMounted = true;
    const hasContent = loadedRef.current?.slug === restaurantSlug;

    async function loadMenu() {
      try {
        // Full-page spinner only for the first load; a language switch keeps the
        // current menu on screen until the new one arrives.
        if (!hasContent) {
          setIsMenuLoading(true);
        }
        setMenuError(null);

        const data = await fetchDinerMenu(restaurantSlug, requestedLang, menuSlug);

        if (!isMounted) {
          return;
        }

        loadedRef.current = {
          slug: restaurantSlug,
          menuSlug,
          lang: effectiveMenuLang(requestedLang, data.restaurant.default_locale),
        };
        setMenuPayload(data);
        applyDefaultRef.current(data.restaurant.default_locale, data.restaurant.settings);
        onMenuLoadedRef.current?.(data);
      } catch (error) {
        if (!isMounted) {
          return;
        }

        setMenuError(getMenuLoadErrorMessage(error, localeRef.current));
      } finally {
        if (isMounted) {
          setIsMenuLoading(false);
        }
      }
    }

    void loadMenu();

    return () => {
      isMounted = false;
    };
  }, [restaurantSlug, requestedLang, menuSlug]);

  return { menuPayload, isMenuLoading, menuError, locale, requestedLang };
}
