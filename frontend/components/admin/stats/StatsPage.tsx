"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";

import PageTopBar from "@/components/PageTopBar";
import { useTenantLocale } from "@/context/TenantLocaleContext";
import { fetchOwnerStats, type OwnerStats } from "@/lib/ownerStatsApi";
import { fill } from "@/lib/ordersI18n";
import { statsCsv } from "@/lib/statsCsv";
import { statsMessages, type StatsMessages } from "@/lib/statsI18n";
import { tenantHref } from "@/lib/tenantLocale";
import { Bars, Columns } from "./Charts";

const card = "rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm";

function Tile({ title, value, hint }: { title: string; value: string; hint?: string }) {
  return (
    <div className={card}>
      <p className="text-xs text-zinc-500">{title}</p>
      <p className="mt-1 text-2xl font-bold text-zinc-900">{value}</p>
      {hint ? <p className="mt-1 text-xs text-zinc-500">{hint}</p> : null}
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className={card}>
      <h2 className="text-base font-semibold text-zinc-900">{title}</h2>
      {children}
    </section>
  );
}

function money(total: number, currency: string, locale: string): string {
  try {
    return new Intl.NumberFormat(locale, { style: "currency", currency }).format(total);
  } catch {
    return `${total} ${currency}`;
  }
}

function languageName(code: string, locale: string): string {
  try {
    return new Intl.DisplayNames([locale], { type: "language" }).of(code) ?? code;
  } catch {
    return code || "?";
  }
}

const shortDay = (day: string) => `${day.slice(8, 10)}/${day.slice(5, 7)}`;

function download(stats: OwnerStats, t: StatsMessages, slug: string) {
  const csv = statsCsv(stats, { date: t.date, views: t.views, orders: t.orders, dishes: t.dishes, opened: t.opened, added: t.added });
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `${slug}-${stats.days}-days.csv`;
  link.click();
  URL.revokeObjectURL(url);
}

export default function StatsPage({ restaurantSlug }: { restaurantSlug: string }) {
  const { locale, isRtl } = useTenantLocale();
  const t = statsMessages(locale);
  const [days, setDays] = useState<7 | 30>(30);
  const [result, setResult] = useState<{ key: string; stats: OwnerStats | null } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const key = `${restaurantSlug}|${days}|${locale}|${attempt}`;

  useEffect(() => {
    let cancelled = false;
    void fetchOwnerStats(restaurantSlug, days, locale)
      .then((stats) => {
        if (!cancelled) setResult({ key, stats });
      })
      .catch(() => {
        if (!cancelled) setResult({ key, stats: null });
      });
    return () => {
      cancelled = true;
    };
  }, [restaurantSlug, days, locale, key]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  const loading = result?.key !== key;
  const stats = result?.stats ?? null;
  const daily = stats?.daily ?? [];
  const hourCounts = new Map((stats?.hours ?? []).map((h) => [Number(h.key), h.count]));
  const sourceName: Record<string, string> = { qr: t.sourceQr, table: t.sourceTable, link: t.sourceLink };
  const billing = tenantHref(`/restaurants/${encodeURIComponent(restaurantSlug)}/admin/billing`, locale);

  return (
    <main dir={isRtl ? "rtl" : "ltr"} lang={locale} className="min-h-[100dvh] bg-zinc-50 px-4 pb-16 pt-3">
      <div className="mx-auto max-w-xl space-y-4">
        <div>
          <PageTopBar slug={restaurantSlug} />
          <h1 className="text-2xl font-bold text-zinc-900">{t.nav}</h1>
        </div>

        {stats && stats.level !== "basic" ? (
          <div className="flex gap-2">
            {([7, 30] as const).map((n) => (
              <button key={n} type="button" aria-pressed={days === n} onClick={() => setDays(n)}
                className={`min-h-[44px] rounded-full px-4 text-sm font-semibold ${days === n ? "bg-zinc-900 text-white" : "border border-zinc-300 bg-white text-zinc-700"}`}>
                {fill(t.days, n)}
              </button>
            ))}
          </div>
        ) : null}

        {loading ? <p role="status" className="text-sm text-zinc-500">{t.loading}</p> : null}
        {!loading && !stats ? (
          <p role="alert" className="text-sm text-red-600">
            {t.failed} <button type="button" onClick={retry} className="min-h-[44px] font-semibold underline">{t.retry}</button>
          </p>
        ) : null}

        {stats ? (
          <div className={`space-y-4 ${loading ? "opacity-50" : ""}`}>
            <div className="grid grid-cols-2 gap-3">
              <Tile title={`${t.views} · ${fill(t.days, stats.days)}`} value={stats.views.toLocaleString(locale)} />
              {stats.visitors !== undefined ? <Tile title={t.visitors} value={stats.visitors.toLocaleString(locale)} hint={t.visitorsHint} /> : null}
              {stats.orders !== undefined ? <Tile title={t.orders} value={stats.orders.toLocaleString(locale)} /> : null}
              {stats.revenue ? (
                <Tile title={t.revenue} value={stats.revenue.map((r) => money(r.total, r.currency, locale)).join(" + ") || "0"} />
              ) : null}
              {stats.waiter_calls !== undefined ? <Tile title={t.waiterCalls} value={stats.waiter_calls.toLocaleString(locale)} /> : null}
            </div>

            {stats.views === 0 && !stats.orders ? <p className="text-sm text-zinc-600">{t.empty}</p> : null}

            {daily.length && stats.views > 0 ? (
              <Section title={t.viewsByDay}>
                <Columns label={t.viewsByDay} points={daily.map((d) => ({ x: shortDay(d.day), y: d.views }))} />
                <details className="mt-2 text-sm">
                  <summary className="min-h-[44px] cursor-pointer py-3 text-zinc-600 underline">{t.daysTable}</summary>
                  <table className="w-full tabular-nums">
                    <thead><tr className="text-start text-zinc-500"><th className="text-start">{t.date}</th><th className="text-end">{t.views}</th></tr></thead>
                    <tbody>{daily.map((d) => <tr key={d.day}><td>{shortDay(d.day)}</td><td className="text-end">{d.views}</td></tr>)}</tbody>
                  </table>
                </details>
              </Section>
            ) : null}

            {stats.level === "studio" && stats.orders ? (
              <Section title={t.ordersByDay}>
                <Columns label={t.ordersByDay} points={daily.map((d) => ({ x: shortDay(d.day), y: d.orders ?? 0 }))} />
              </Section>
            ) : null}

            {stats.dishes?.length ? (
              <Section title={t.dishes}>
                <p className="mt-1 text-xs text-zinc-500">{t.opened} · {t.added}</p>
                <Bars rows={stats.dishes.map((d, i) => ({ id: String(i), name: d.name, value: d.opened, note: String(d.added) }))} />
              </Section>
            ) : null}

            {stats.hours?.length ? (
              <Section title={t.hours}>
                <Columns label={t.hours} points={Array.from({ length: 24 }, (_, h) => ({ x: `${String(h).padStart(2, "0")}:00`, y: hourCounts.get(h) ?? 0 }))} />
              </Section>
            ) : null}

            {stats.languages?.length ? (
              <Section title={t.languages}>
                <Bars rows={stats.languages.map((l) => ({ id: String(l.key), name: languageName(String(l.key), locale), value: l.count }))} />
              </Section>
            ) : null}

            {stats.sources?.length ? (
              <Section title={t.sources}>
                <Bars rows={stats.sources.map((s) => ({ id: String(s.key), name: sourceName[String(s.key)] ?? String(s.key), value: s.count }))} />
              </Section>
            ) : null}

            {stats.tables?.length ? (
              <Section title={t.tables}>
                <Bars rows={stats.tables.map((r) => ({ id: String(r.key), name: fill(t.table, r.key), value: r.count }))} />
              </Section>
            ) : null}

            {stats.level === "studio" ? (
              <button type="button" onClick={() => download(stats, t, restaurantSlug)}
                className="min-h-[44px] w-full rounded-xl border border-zinc-300 bg-white text-sm font-semibold text-zinc-800">
                {t.export}
              </button>
            ) : (
              <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
                {stats.level === "basic" ? t.upgradeFull : t.upgradeStudio}{" "}
                <a href={billing} className="font-semibold underline">{t.upgrade}</a>
              </p>
            )}
            <p className="text-xs text-zinc-500">{t.ownVisits}</p>
          </div>
        ) : null}
      </div>
    </main>
  );
}
