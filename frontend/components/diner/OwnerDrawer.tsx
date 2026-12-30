"use client";



import { useEffect, useMemo, useState } from "react";

import Link from "next/link";

import {

  ChevronLeft,

  ChevronRight,

  Lock,

  Menu,

  Plus,

  BarChart3,
  QrCode,

  CreditCard,
  ClipboardList,
  Users,
  Settings,

  Share2,

  UtensilsCrossed,

  X,

} from "lucide-react";
import { ordersMessages } from "../../lib/ordersI18n";
import { statsMessages } from "@/lib/statsI18n";
import { FOLLOW_SCHEDULE_SLUG, menuPath } from "../../lib/menuPath";
import { staffMenuPath, waiterPath } from "../../lib/staffMode";
import { billingMessages } from "../../lib/billingI18n";

import type { FatMenuPayload, Locale, MenuCategory, SlimMenuPayload } from "../../types/menu";

import type { OwnerRestaurant } from "../../types/owner";

import { tenantHref } from "../../lib/tenantLocale";

import { adminMenuHref } from "../../lib/ownerMenusApi";

import { getLocalizedText, getUiMessage, isRtlLocale } from "../../utils/i18n";

import { socialLinksFromSettings } from "../../lib/socialLinks";

import { updateRestaurantSocialLinks } from "../../lib/menuApi";

import SocialLinksEditor from "../SocialLinksEditor";

import OwnerDefaultLanguageSetting from "./OwnerDefaultLanguageSetting";
import OwnerCurrencySetting from "./OwnerCurrencySetting";
import OwnerTaxSetting from "./OwnerTaxSetting";
import OwnerTranslateMissing from "./OwnerTranslateMissing";
import { getSupportedLocalesFromSettings } from "../../lib/supportedLocales";

import { useLockBodyScroll } from "../../hooks/useLockBodyScroll";



type OwnerDrawerSection = "menus" | "social-links" | "settings";

type SettingsPanel = "default-language" | "currency" | "translate" | "tax" | null;



type OwnerDrawerProps = {

  locale: Locale;

  open: boolean;

  onClose: () => void;

  restaurants: OwnerRestaurant[];

  currentSlug: string;

  menuPayload: SlimMenuPayload | FatMenuPayload | null;

  onSettingsSaved: (settings: Record<string, unknown>) => void;

  /** Reloads the owner menu; when given, "Translate missing texts" is offered in Settings. */

  onMenuChanged?: () => Promise<void> | void;

  onSignOut: () => void;

  /** A waiter's drawer: the menu and the waiter screens, nothing of the management ones. */
  staff?: { canOrder: boolean };

};



export default function OwnerDrawer({

  locale,

  open,

  onClose,

  restaurants,

  currentSlug,

  menuPayload,

  onSettingsSaved,
  onMenuChanged,

  onSignOut,
  staff,

}: OwnerDrawerProps) {

  const isRtl = isRtlLocale(locale);

  const [activeSection, setActiveSection] = useState<OwnerDrawerSection | null>(null);

  const [settingsPanel, setSettingsPanel] = useState<SettingsPanel>(null);

  useLockBodyScroll(open);

  useEffect(() => {

    if (!open) {

      setActiveSection(null);

      setSettingsPanel(null);

    }

  }, [open]);



  useEffect(() => {

    if (!open) return;

    const onKeyDown = (event: KeyboardEvent) => {

      if (event.key === "Escape") {

        if (settingsPanel) {

          setSettingsPanel(null);

        } else if (activeSection) {

          setActiveSection(null);

        } else {

          onClose();

        }

      }

    };

    document.addEventListener("keydown", onKeyDown);

    return () => document.removeEventListener("keydown", onKeyDown);

  }, [open, activeSection, settingsPanel, onClose]);



  const ownsCurrentRestaurant = restaurants.some((r) => r.slug === currentSlug);



  const socialLinksInitial = useMemo(

    () => socialLinksFromSettings(menuPayload?.restaurant.settings),

    [menuPayload?.restaurant.settings],

  );



  const handleSaveSocialLinks = async (payload: Record<string, string | null>) => {

    const settings = await updateRestaurantSocialLinks(currentSlug, payload);

    onSettingsSaved(settings);

  };



  const handleBack = () => {

    if (settingsPanel) {

      setSettingsPanel(null);

      return;

    }

    setActiveSection(null);

  };



  if (!open) return null;



  const BackIcon = isRtl ? ChevronRight : ChevronLeft;

  const showBack = Boolean(activeSection);



  const navItems: { id: OwnerDrawerSection; label: string; icon: typeof Menu }[] = [

    {

      id: "menus",

      label: getUiMessage("ownerDrawerMenus", locale),

      icon: UtensilsCrossed,

    },

  ];



  if (ownsCurrentRestaurant && menuPayload) {

    navItems.push({

      id: "settings",

      label: getUiMessage("ownerDrawerSettings", locale),

      icon: Settings,

    });

    navItems.push({

      id: "social-links",

      label: getUiMessage("socialLinksTitle", locale),

      icon: Share2,

    });

  }



  return (

    <div className="fixed inset-0 z-50">

      <button

        type="button"

        className="absolute inset-0 bg-zinc-900/40"

        aria-label={getUiMessage("ownerDrawerClose", locale)}

        onClick={onClose}

      />

      <aside

        className={`absolute inset-y-0 flex w-[min(100%,20rem)] flex-col bg-white shadow-xl ${

          isRtl ? "right-0" : "left-0"

        }`}

        role="dialog"

        aria-modal="true"

        aria-label={getUiMessage("ownerDrawerTitle", locale)}

      >

        <div className="flex items-center justify-between border-b border-zinc-200 px-4 py-3">

          {showBack ? (

            <button

              type="button"

              onClick={handleBack}

              className="inline-flex items-center gap-1 text-sm font-medium text-zinc-700"

            >

              <BackIcon className="h-4 w-4" aria-hidden />

              {getUiMessage("ownerDrawerBack", locale)}

            </button>

          ) : (

            <p className="text-sm font-semibold text-zinc-900">

              {staff ? ordersMessages(locale).waiterTitle : getUiMessage("ownerDrawerTitle", locale)}

            </p>

          )}

          <button

            type="button"

            onClick={onClose}

            className="rounded-full p-2 text-zinc-600 hover:bg-zinc-100"

            aria-label={getUiMessage("ownerDrawerClose", locale)}

          >

            <X className="h-5 w-5" aria-hidden />

          </button>

        </div>



        <div className="flex-1 overflow-y-auto">

          {staff ? (
            <StaffNav locale={locale} slug={currentSlug} canOrder={staff.canOrder} />
          ) : activeSection === "menus" ? (

            <MenusSection locale={locale} restaurants={restaurants} />

          ) : activeSection === "social-links" && ownsCurrentRestaurant && menuPayload ? (

            <div className="p-4">

              <SocialLinksEditor

                key={JSON.stringify(socialLinksInitial)}

                locale={locale}

                initialLinks={socialLinksInitial}

                onSave={handleSaveSocialLinks}

              />

            </div>

          ) : activeSection === "settings" && ownsCurrentRestaurant && menuPayload ? (

            settingsPanel === "default-language" ? (

              <OwnerDefaultLanguageSetting

                locale={locale}

                restaurantSlug={currentSlug}

                settings={menuPayload.restaurant.settings}

                defaultLocale={menuPayload.restaurant.default_locale}

                onSaved={onSettingsSaved}

              />

            ) : settingsPanel === "translate" && onMenuChanged ? (

              <OwnerTranslateMissing

                locale={locale}

                restaurantSlug={currentSlug}

                categories={menuPayload.menu.categories as MenuCategory[]}

                defaultLocale={menuPayload.restaurant.default_locale ?? "en"}

                languages={getSupportedLocalesFromSettings(

                  menuPayload.restaurant.settings,

                  menuPayload.restaurant.default_locale ?? "en",

                )}

                onMenuChanged={onMenuChanged}

              />

            ) : settingsPanel === "tax" ? (

              <OwnerTaxSetting locale={locale} restaurantSlug={currentSlug} onSaved={onSettingsSaved} />

            ) : settingsPanel === "currency" ? (

              <OwnerCurrencySetting

                locale={locale}

                restaurantSlug={currentSlug}

                currency={menuPayload.restaurant.currency || "USD"}

                onSaved={onSettingsSaved}

              />

            ) : (

              <nav className="flex flex-col gap-1 p-3">

                <button

                  type="button"

                  onClick={() => setSettingsPanel("currency")}

                  className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-start text-sm font-medium text-zinc-800 hover:bg-zinc-100"

                >

                  <span className="flex h-5 w-5 shrink-0 items-center justify-center text-xs font-bold text-zinc-600">

                    $

                  </span>

                  {getUiMessage("ownerSettingsCurrency", locale)}

                </button>

                <button
                  type="button"
                  onClick={() => setSettingsPanel("tax")}
                  className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-start text-sm font-medium text-zinc-800 hover:bg-zinc-100"
                >
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center text-xs font-bold text-zinc-600">
                    %
                  </span>
                  {ordersMessages(locale).taxTitle}
                </button>

                {onMenuChanged ? (

                  <button

                    type="button"

                    onClick={() => setSettingsPanel("translate")}

                    className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-start text-sm font-medium text-zinc-800 hover:bg-zinc-100"

                  >

                    <span className="flex h-5 w-5 shrink-0 items-center justify-center text-xs font-bold text-zinc-600">

                      →

                    </span>

                    {getUiMessage("ownerSettingsTranslate", locale)}

                  </button>

                ) : null}

                <button

                  type="button"

                  onClick={() => setSettingsPanel("default-language")}

                  className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-start text-sm font-medium text-zinc-800 hover:bg-zinc-100"

                >

                  <span className="flex h-5 w-5 shrink-0 items-center justify-center text-xs font-bold text-zinc-600">

                    Aa

                  </span>

                  {getUiMessage("ownerSettingsDefaultLanguage", locale)}

                </button>

              </nav>

            )

          ) : (

            <nav className="flex flex-col gap-1 p-3">

              {navItems.map((item) => {

                const Icon = item.icon;

                return (

                  <button

                    key={item.id}

                    type="button"

                    onClick={() => setActiveSection(item.id)}

                    className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-start text-sm font-medium text-zinc-800 hover:bg-zinc-100"

                  >

                    <Icon className="h-5 w-5 shrink-0 text-zinc-600" strokeWidth={1.75} aria-hidden />

                    {item.label}

                  </button>

                );

              })}

              {ownsCurrentRestaurant ? (
<>

                <Link
                  href={tenantHref(`/restaurants/${encodeURIComponent(currentSlug)}/admin/orders`, locale)}
                  onClick={onClose}
                  className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium text-zinc-800 hover:bg-zinc-100"
                >
                  <ClipboardList className="h-5 w-5 shrink-0 text-zinc-600" strokeWidth={1.75} aria-hidden />
                  {ordersMessages(locale).nav}
                </Link>
                <Link
                  href={tenantHref(`/restaurants/${encodeURIComponent(currentSlug)}/admin/team`, locale)}
                  onClick={onClose}
                  className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium text-zinc-800 hover:bg-zinc-100"
                >
                  <Users className="h-5 w-5 shrink-0 text-zinc-600" strokeWidth={1.75} aria-hidden />
                  {ordersMessages(locale).teamNav}
                </Link>
                <Link
                  href={tenantHref(`/restaurants/${encodeURIComponent(currentSlug)}/admin/stats`, locale)}
                  onClick={onClose}
                  className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium text-zinc-800 hover:bg-zinc-100"
                >
                  <BarChart3 className="h-5 w-5 shrink-0 text-zinc-600" strokeWidth={1.75} aria-hidden />
                  {statsMessages(locale).nav}
                </Link>
                <Link

                  href={tenantHref(

                    `/restaurants/${encodeURIComponent(currentSlug)}/admin/qr-codes`,

                    locale,

                  )}

                  onClick={onClose}

                  className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium text-zinc-800 hover:bg-zinc-100"

                >

                  <QrCode className="h-5 w-5 shrink-0 text-zinc-600" strokeWidth={1.75} aria-hidden />

                  {getUiMessage("qrCodesNav", locale)}

                </Link>
                <Link
                  href={tenantHref(`/restaurants/${encodeURIComponent(currentSlug)}/admin/billing`, locale)}
                  onClick={onClose}
                  className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium text-zinc-800 hover:bg-zinc-100"
                >
                  <CreditCard className="h-5 w-5 shrink-0 text-zinc-600" strokeWidth={1.75} aria-hidden />
                  {billingMessages(locale).nav}
                </Link>
</>

              ) : null}

            </nav>

          )}

        </div>



        <div className="border-t border-zinc-200 px-4 py-3">

          <button

            type="button"

            onClick={onSignOut}

            className="w-full rounded-xl px-3 py-2.5 text-sm font-medium text-red-600 hover:bg-red-50"

          >

            {getUiMessage("ownerDrawerSignOut", locale)}

          </button>

        </div>

      </aside>

    </div>

  );

}



function StaffNav({ locale, slug, canOrder }: { locale: Locale; slug: string; canOrder: boolean }) {
  const t = ordersMessages(locale);
  const links = [
    { href: waiterPath(slug, null), text: t.waiterBack, icon: ClipboardList },
    ...(canOrder ? [{ href: staffMenuPath(slug, null), text: t.newOrder, icon: Plus }] : []),
    { href: menuPath(slug, FOLLOW_SCHEDULE_SLUG), text: t.viewMenu, icon: UtensilsCrossed },
  ];
  return (
    <nav className="flex flex-col gap-1 p-3">
      {links.map(({ href, text, icon: Icon }) => (
        // A full load: the menu page reads its mode from the address when it opens.
        <a key={href} href={tenantHref(href, locale)}
          className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium text-zinc-800 hover:bg-zinc-100">
          <Icon className="h-5 w-5 shrink-0 text-zinc-600" strokeWidth={1.75} aria-hidden />
          {text}
        </a>
      ))}
    </nav>
  );
}

function MenusSection({
  locale,
  restaurants,
}: {
  locale: Locale;
  restaurants: OwnerRestaurant[];
}) {
  const [lockedOpen, setLockedOpen] = useState(false);

  if (restaurants.length === 0) {
    return (
      <div className="px-4 py-8 text-center text-sm text-zinc-500">
        {getUiMessage("ownerDrawerNoRestaurants", locale)}
      </div>
    );
  }

  const singleRestaurant = restaurants.length === 1;

  return (
    <div className="p-3">
      {restaurants.map((restaurant) => {
        const unlocked = restaurant.multi_menu === true;
        const menusHref = tenantHref(
          `/restaurants/${encodeURIComponent(restaurant.slug)}/admin/menus`,
          locale,
        );
        return (
          <div key={restaurant.id} className={singleRestaurant ? "" : "mb-4"}>
            {!singleRestaurant ? (
              <p className="mb-1 px-3 text-xs font-semibold uppercase tracking-wide text-zinc-500">
                {restaurant.name}
              </p>
            ) : null}
            <div className="flex flex-col gap-0.5">
              {restaurant.menus.length > 0 ? (
                restaurant.menus.map((menu) => (
                  <a
                    key={menu.id}
                    href={tenantHref(adminMenuHref(restaurant.slug, menu), locale)}
                    className={`flex items-center justify-between gap-2 rounded-xl px-3 py-2.5 text-sm font-medium hover:bg-zinc-100 ${
                      menu.is_active ? "text-zinc-800" : "text-zinc-500"
                    }`}
                  >
                    <span className="min-w-0 truncate">
                      {getLocalizedText(menu, "name", locale)}
                    </span>
                    <span className="flex shrink-0 items-center gap-1">
                      {menu.kind === "parallel" ? (
                        <span className="rounded-full bg-sky-100 px-2 py-0.5 text-[10px] font-semibold text-sky-700">
                          {getUiMessage("ownerMenusKindExtra", locale)}
                        </span>
                      ) : null}
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          menu.is_active
                            ? "bg-emerald-100 text-emerald-700"
                            : "bg-zinc-200 text-zinc-600"
                        }`}
                      >
                        {getUiMessage(
                          menu.is_active ? "ownerDrawerMenuActive" : "ownerMenusHiddenBadge",
                          locale,
                        )}
                      </span>
                    </span>
                  </a>
                ))
              ) : (
                <p className="px-3 py-2 text-xs text-zinc-500">
                  {getUiMessage("ownerMenusNoMenus", locale)}
                </p>
              )}
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-2 px-1">
              {unlocked ? (
                <a
                  href={`${menusHref}${menusHref.includes("?") ? "&" : "?"}add=1`}
                  className="inline-flex min-h-[44px] items-center gap-1.5 rounded-xl bg-zinc-900 px-3 text-sm font-semibold text-white hover:bg-zinc-800"
                >
                  <Plus className="h-4 w-4" aria-hidden />
                  {getUiMessage("ownerMenusAdd", locale)}
                </a>
              ) : (
                <button
                  type="button"
                  onClick={() => setLockedOpen(true)}
                  className="inline-flex min-h-[44px] items-center gap-1.5 rounded-xl border border-zinc-200 bg-zinc-50 px-3 text-sm font-semibold text-zinc-500 hover:bg-zinc-100"
                >
                  <Lock className="h-4 w-4" aria-hidden />
                  {getUiMessage("ownerMenusAdd", locale)}
                </button>
              )}
              <a
                href={menusHref}
                className="inline-flex min-h-[44px] items-center rounded-xl px-3 text-sm font-semibold text-zinc-700 underline-offset-2 hover:bg-zinc-100 hover:underline"
              >
                {getUiMessage("ownerMenusManage", locale)}
              </a>
            </div>
          </div>
        );
      })}
      {lockedOpen ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={getUiMessage("ownerMenusLockedTitle", locale)}
          className="fixed inset-0 z-[80] flex items-end justify-center bg-black/40 p-4 sm:items-center"
          onClick={() => setLockedOpen(false)}
        >
          <div
            className="w-full max-w-sm rounded-2xl bg-white p-5 shadow-xl"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="flex items-center gap-2 text-zinc-900">
              <Lock className="h-5 w-5" aria-hidden />
              <h2 className="text-base font-bold">{getUiMessage("ownerMenusLockedTitle", locale)}</h2>
            </div>
            <p className="mt-2 text-sm text-zinc-600">
              {getUiMessage("ownerMenusLockedBody", locale)}
            </p>
            <button
              type="button"
              onClick={() => setLockedOpen(false)}
              className="mt-4 min-h-[44px] w-full rounded-xl bg-zinc-900 text-sm font-semibold text-white"
            >
              {getUiMessage("ownerMenusLockedClose", locale)}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
