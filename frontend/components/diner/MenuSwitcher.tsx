"use client";

import Link from "next/link";

import { FOLLOW_SCHEDULE_SLUG, menuPath } from "../../lib/menuPath";
import { tenantHref } from "../../lib/tenantLocale";
import type { Locale, MenuSummary } from "../../types/menu";
import { getUiMessage } from "../../utils/i18n";

export type MenuChip = { slug: string; name: string; hrefSlug?: string };

/**
 * Chips that switch between the menus of a restaurant, in this order: the menu the QR code
 * opens now, the menu being viewed (when it is not that one), then the extra menus on offer.
 * Rotation menus are never chips of their own: the QR code opens the one for the current hour.
 */
export function buildMenuChips(input: {
  current: MenuChip;
  scheduled: MenuSummary | null;
  parallel: MenuSummary[];
}): MenuChip[] {
  const chips: MenuChip[] = [];
  const add = (chip: MenuChip) => {
    if (chip.slug && !chips.some((c) => c.slug === chip.slug)) chips.push(chip);
  };
  if (input.scheduled) {
    add({ slug: input.scheduled.slug, name: input.scheduled.name, hrefSlug: FOLLOW_SCHEDULE_SLUG });
  }
  add(input.current);
  for (const menu of input.parallel) add({ slug: menu.slug, name: menu.name });
  return chips;
}

type Props = {
  restaurantSlug: string;
  locale: Locale;
  current: MenuChip;
  scheduled: MenuSummary | null;
  parallel: MenuSummary[];
  /** False when the menu on screen was opened by direct link outside its hours. */
  servedNow: boolean;
  /** Kept on every menu link, e.g. the waiter mode. */
  query?: string;
};

export default function MenuSwitcher({
  restaurantSlug,
  locale,
  current,
  scheduled,
  parallel,
  servedNow,
  query = "",
}: Props) {
  const chips = buildMenuChips({ current, scheduled, parallel });
  const showBanner = !servedNow && scheduled !== null && scheduled.slug !== current.slug;
  // A single menu and nothing to say: render nothing, so one-menu restaurants look unchanged.
  if (chips.length < 2 && !showBanner) return null;

  return (
    <div className="border-t border-zinc-100 px-4 pb-3 pt-2">
      {showBanner && scheduled ? (
        <div className="mb-2 flex items-center justify-between gap-3 rounded-xl bg-amber-50 px-3 py-2 text-xs leading-5 text-amber-900">
          <span>{getUiMessage("dinerMenuNotServedNow", locale)}</span>
          <Link
            href={tenantHref(menuPath(restaurantSlug, FOLLOW_SCHEDULE_SLUG) + query, locale)}
            className="shrink-0 font-semibold underline"
          >
            {scheduled.name}
          </Link>
        </div>
      ) : null}
      {chips.length >= 2 ? (
        <nav aria-label={getUiMessage("dinerMenuSwitcherLabel", locale)}>
          <div className="flex gap-2 overflow-x-auto">
            {chips.map((chip) => {
              const active = chip.slug === current.slug;
              return (
                <Link
                  key={chip.slug}
                  href={tenantHref(menuPath(restaurantSlug, chip.hrefSlug ?? chip.slug) + query, locale)}
                  aria-current={active ? "page" : undefined}
                  className={`shrink-0 rounded-full px-4 py-2 text-sm font-semibold ${
                    active ? "bg-zinc-900 text-white" : "bg-zinc-100 text-zinc-700"
                  }`}
                >
                  {chip.name}
                </Link>
              );
            })}
          </div>
        </nav>
      ) : null}
    </div>
  );
}
