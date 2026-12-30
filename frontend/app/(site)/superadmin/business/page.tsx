"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";

import { useSuperadminLang } from "@/context/SuperadminLangContext";
import { fetchPlatformStats, type PlatformStats } from "@/lib/superadminApi";

const card = "rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm";

function Tile({ title, value, hint }: { title: string; value: number; hint?: string }) {
  return (
    <div className={card}>
      <p className="text-xs text-zinc-500">{title}</p>
      <p className="mt-1 text-2xl font-bold text-zinc-900">{value.toLocaleString()}</p>
      {hint ? <p className="mt-1 text-xs text-zinc-500">{hint}</p> : null}
    </div>
  );
}

function Section({ title, empty, children }: { title: string; empty: string | null; children: ReactNode }) {
  return (
    <section className={card}>
      <h2 className="text-base font-semibold text-zinc-900">{title}</h2>
      {empty ? <p className="mt-2 text-sm text-zinc-500">{empty}</p> : children}
    </section>
  );
}

export default function BusinessPage() {
  const { t } = useSuperadminLang();
  const [stats, setStats] = useState<PlatformStats | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchPlatformStats()
      .then(setStats)
      .catch((e: Error) => setError(e.message));
  }, []);

  const planName = (plan: string) => (plan === "none" ? t("biz.noRestaurant") : plan);
  const paid = stats?.plans.filter((p) => p.provider === "polar").reduce((sum, p) => sum + p.count, 0) ?? 0;

  return (
    <main className="mx-auto w-full max-w-4xl px-4 py-5 sm:px-6 sm:py-6 md:py-8">
      <h1 className="mb-6 text-xl font-bold text-zinc-900 sm:text-2xl">{t("nav.business")}</h1>
      {error ? <p role="alert" className="text-sm text-red-600">{error}</p> : null}
      {!stats && !error ? <p role="status" className="text-sm text-zinc-500">{t("shell.loading")}</p> : null}
      {stats ? (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Tile title={t("biz.total")} value={stats.restaurants.total} hint={t("biz.new").replace("{{n}}", String(stats.restaurants.new_30d))} />
            <Tile title={t("biz.active")} value={stats.active_7d} hint={`${t("biz.active30").replace("{{n}}", String(stats.active_30d))}. ${t("biz.activeHint")}`} />
            <Tile title={t("biz.trials")} value={stats.trials} />
            <Tile title={t("biz.paying")} value={paid} hint={t("biz.money")} />
            <Tile title={t("biz.canceling")} value={stats.canceling} />
            <Tile title={t("biz.pastDue")} value={stats.past_due} />
            <Tile title={t("biz.canceled")} value={stats.canceled_30d} />
          </div>

          <Section title={t("biz.endingTitle")} empty={stats.trials_ending.length ? null : t("biz.none")}>
            <ul className="mt-2 divide-y divide-zinc-100 text-sm">
              {stats.trials_ending.map((r) => (
                <li key={r.slug} className="flex justify-between gap-3 py-2">
                  <Link href={`/restaurants/${encodeURIComponent(r.slug)}/menus/main-menu`} className="truncate underline">{r.name}</Link>
                  <span className="shrink-0 tabular-nums text-zinc-500">{new Date(r.ends_at).toLocaleDateString("he-IL")}</span>
                </li>
              ))}
            </ul>
          </Section>

          <Section title={t("biz.plansTitle")} empty={stats.plans.length ? null : t("biz.none")}>
            <ul className="mt-2 divide-y divide-zinc-100 text-sm">
              {stats.plans.map((p) => (
                <li key={`${p.plan}-${p.provider}-${p.interval}`} className="flex justify-between gap-3 py-2">
                  <span>
                    {p.plan}
                    {p.provider !== "polar" ? ` · ${t("biz.manual")}` : p.interval === "year" ? ` · ${t("biz.year")}` : ` · ${t("biz.month")}`}
                  </span>
                  <span className="tabular-nums">{p.count}</span>
                </li>
              ))}
            </ul>
          </Section>

          <Section title={t("biz.scansTitle")} empty={stats.scans.length ? null : t("biz.none")}>
            <ul className="mt-2 divide-y divide-zinc-100 text-sm">
              {stats.scans.map((s) => (
                <li key={s.plan} className="flex justify-between gap-3 py-2">
                  <span>{planName(s.plan)}</span>
                  <span className="tabular-nums text-zinc-600">{t("biz.scanRow").replace("{{ok}}", String(s.ok)).replace("{{failed}}", String(s.failed))}</span>
                </li>
              ))}
            </ul>
          </Section>

          <Section title={t("biz.topTitle")} empty={stats.top.length ? null : t("biz.none")}>
            <table className="mt-2 w-full text-sm">
              <thead className="text-zinc-500">
                <tr>
                  <th className="py-1 text-start font-medium">{t("biz.name")}</th>
                  <th className="py-1 text-start font-medium">{t("biz.plan")}</th>
                  <th className="py-1 text-end font-medium">{t("biz.views")}</th>
                  <th className="py-1 text-end font-medium">{t("biz.orders")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100">
                {stats.top.map((r) => (
                  <tr key={r.slug}>
                    <td className="py-2 break-words">{r.name}</td>
                    <td className="py-2">{r.plan}</td>
                    <td className="py-2 text-end tabular-nums">{r.views}</td>
                    <td className="py-2 text-end tabular-nums">{r.orders}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Section>
        </div>
      ) : null}
    </main>
  );
}
