import { buildApiUrl } from "./apiBase";
import { getOwnerAuthHeaders } from "./menuApi";

export type StatsCount = { key: string | number; count: number };

/** Which fields are present depends on the plan (`level`). */
export type OwnerStats = {
  level: "basic" | "full" | "studio";
  days: number;
  views: number;
  visitors?: number;
  daily?: { day: string; views: number; orders?: number }[];
  dishes?: { name: string; opened: number; added: number }[];
  languages?: StatsCount[];
  hours?: StatsCount[];
  sources?: StatsCount[];
  tables?: StatsCount[];
  orders?: number;
  revenue?: { currency: string; total: number }[];
  waiter_calls?: number;
};

export async function fetchOwnerStats(slug: string, days: 7 | 30, locale: string): Promise<OwnerStats> {
  const query = new URLSearchParams({ days: String(days), locale });
  const response = await fetch(buildApiUrl(`/api/owner/${encodeURIComponent(slug)}/stats?${query}`), {
    cache: "no-store",
    headers: await getOwnerAuthHeaders(false),
  });
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return (await response.json()) as OwnerStats;
}
