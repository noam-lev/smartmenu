/** The wizard's "how do guests order?" answers, as ordering settings. */
import { fetchOrderingSettings, saveOrderingSettings, type OrderingPreferences } from "./ownerOrdersApi";

export type OrderingStyle = "table" | "counter" | "waiter" | "menu";

export const ORDERING_STYLES: readonly OrderingStyle[] = ["table", "counter", "waiter", "menu"];

export function preferencesForStyle(style: OrderingStyle, tableCount: number | null): OrderingPreferences {
  const hasTables = style === "table" || style === "waiter";
  return {
    channels: {
      table: style === "table",
      named: style === "counter",
      waiter: style === "table" || style === "waiter",
    },
    tables: hasTables,
    waiter_call: hasTables,
    auto_accept: false,
    table_reject_from: 4,
    table_count: hasTables ? tableCount : null,
  };
}

/** The answer given during sign-up, kept in this browser until the menu is published. */
export type OrderingChoice = { style: OrderingStyle; tables: string };

const storageKey = (draftId: string) => `tafrito_ordering_${draftId}`;

export function rememberChoice(draftId: string, choice: OrderingChoice | null) {
  if (choice) localStorage.setItem(storageKey(draftId), JSON.stringify(choice));
}

export function recallChoice(draftId: string): OrderingChoice | null {
  try {
    const value = JSON.parse(localStorage.getItem(storageKey(draftId)) ?? "null") as OrderingChoice | null;
    return value && ORDERING_STYLES.includes(value.style) ? value : null;
  } catch {
    return null;
  }
}

/** Turns ordering on for the published restaurant. True when something was switched on. */
export async function applyChoice(draftId: string, slug: string): Promise<boolean> {
  const choice = recallChoice(draftId);
  if (!choice || choice.style === "menu") return false;
  const view = await fetchOrderingSettings(slug);
  // Never overwrite a restaurant that was already set up, or a plan without ordering.
  if (!view.allowed || Object.values(view.ordering.channels).some(Boolean)) return false;
  const count = Number(choice.tables);
  await saveOrderingSettings(slug, {
    ordering: preferencesForStyle(choice.style, Number.isInteger(count) && count >= 1 && count <= 500 ? count : null),
    tax: view.tax,
    country: view.country,
  });
  localStorage.removeItem(storageKey(draftId));
  return true;
}
