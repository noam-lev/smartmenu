"use client";

import { ArrowLeft, Menu } from "lucide-react";
import { useEffect, useState } from "react";

import LanguageMenu from "@/components/LanguageMenu";
import OwnerDrawer from "@/components/diner/OwnerDrawer";
import OwnerMenuButton from "@/components/diner/OwnerMenuButton";
import { useTenantLocale } from "@/context/TenantLocaleContext";
import { useAuthUser } from "@/hooks/useAuthUser";
import { useOwnerDrawerQueryParam } from "@/hooks/useOwnerDrawerQueryParam";
import { useOwnerRestaurants } from "@/hooks/useOwnerRestaurants";
import { useStaffMember } from "@/hooks/useStaffMember";
import { fetchDinerMenu } from "@/lib/menuApi";
import { FOLLOW_SCHEDULE_SLUG, menuPath } from "@/lib/menuPath";
import { mergeRestaurantSettingsIntoPayload } from "@/lib/mergeRestaurantSettings";
import { ordersMessages } from "@/lib/ordersI18n";
import { tenantHref } from "@/lib/tenantLocale";
import type { SlimMenuPayload } from "@/types/menu";
import { getUiMessage } from "@/utils/i18n";
import { createClient } from "@/utils/supabase/client";

/** The top of every management screen: language, and the hamburger back to the menu. */
export default function PageTopBar({ slug, menuHref }: { slug: string; menuHref?: string }) {
  const { locale, setLocale, supportedLocales, isRtl } = useTenantLocale();
  const { userId } = useAuthUser();
  const { restaurants } = useOwnerRestaurants(userId, slug);
  const owner = Boolean(userId) && restaurants.some((r) => r.slug === slug);
  const member = useStaffMember(slug, owner ? null : userId);
  const [open, setOpen] = useState(false);
  const [menuPayload, setMenuPayload] = useState<SlimMenuPayload | null>(null);
  useOwnerDrawerQueryParam(setOpen, owner);
  const toMenu = menuHref ?? menuPath(slug, FOLLOW_SCHEDULE_SLUG);

  // The owner's drawer needs the menu (settings, languages).
  useEffect(() => {
    if (!owner) return;
    let cancelled = false;
    void fetchDinerMenu(slug, locale)
      .then((data) => {
        if (!cancelled) setMenuPayload(data);
      })
      .catch(() => {
        // The drawer still opens, without the settings.
      });
    return () => {
      cancelled = true;
    };
  }, [owner, slug, locale]);

  const signOut = () =>
    void createClient().auth.signOut().then(() => window.location.assign(tenantHref(toMenu, locale)));

  return (
    <div className="admin-no-print flex min-h-[44px] items-center justify-between gap-2">
      {owner ? (
        <a href={tenantHref(toMenu, locale)} className="inline-flex min-h-[44px] items-center gap-1.5 text-sm font-semibold text-zinc-600">
          <ArrowLeft className={`h-4 w-4 ${isRtl ? "rotate-180" : ""}`} aria-hidden />
          {ordersMessages(locale).back}
        </a>
      ) : <span />}
      <div className="flex shrink-0 items-center gap-2">
        <LanguageMenu locale={locale} supportedLocales={supportedLocales} onLocaleChange={setLocale} />
        {owner || member ? (
          <OwnerMenuButton locale={locale} onClick={() => setOpen(true)} />
        ) : (
          <a href={tenantHref(toMenu, locale)} aria-label={getUiMessage("ownerDrawerOpenMenu", locale)}
            className="inline-flex shrink-0 items-center justify-center rounded-full border border-zinc-300 bg-white p-2 text-zinc-700 shadow-sm">
            <Menu className="h-5 w-5" aria-hidden />
          </a>
        )}
      </div>
      {owner || member ? (
        <OwnerDrawer locale={locale} open={open} onClose={() => setOpen(false)} restaurants={restaurants} currentSlug={slug}
          staff={!owner && member ? { canOrder: member.can_order } : undefined}
          menuPayload={menuPayload} onSignOut={signOut}
          onSettingsSaved={(settings) => setMenuPayload((prev) => (prev ? mergeRestaurantSettingsIntoPayload(prev, settings) : prev))} />
      ) : null}
    </div>
  );
}
