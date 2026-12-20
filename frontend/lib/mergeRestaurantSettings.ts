import type { FatMenuPayload, Locale, SlimMenuPayload } from "../types/menu";
import { isValidLocale } from "./tenantLocale";

export function mergeRestaurantSettingsIntoPayload<
  T extends SlimMenuPayload | FatMenuPayload,
>(prev: T, settings: Record<string, unknown>): T {
  const rawDefault = settings.default_locale;
  const default_locale =
    typeof rawDefault === "string" && isValidLocale(rawDefault)
      ? (rawDefault as Locale)
      : prev.restaurant.default_locale;

  const rawCurrency = settings.currency;
  const currency =
    typeof rawCurrency === "string" && rawCurrency
      ? rawCurrency.toUpperCase()
      : prev.restaurant.currency;

  return {
    ...prev,
    restaurant: {
      ...prev.restaurant,
      default_locale,
      currency,
      settings: {
        ...(prev.restaurant.settings ?? {}),
        ...settings,
      },
    },
  };
}
