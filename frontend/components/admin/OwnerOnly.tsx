"use client";

import { useParams } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import PageTopBar from "@/components/PageTopBar";
import { useTenantLocale } from "@/context/TenantLocaleContext";
import { useAuthUser } from "@/hooks/useAuthUser";
import { fetchOwnerRestaurants } from "@/lib/menuApi";
import { ordersMessages } from "@/lib/ordersI18n";
import { waiterPath } from "@/lib/staffMode";
import { tenantHref } from "@/lib/tenantLocale";

/**
 * Keeps signed-in people who are not the owner (waiters) out of the management screens.
 * The server refuses them anyway; this says so instead of showing an empty screen.
 */
export default function OwnerOnly({ children }: { children: ReactNode }) {
  const slug = decodeURIComponent(String(useParams().restaurant_slug ?? ""));
  const { locale } = useTenantLocale();
  const t = ordersMessages(locale);
  const { userId } = useAuthUser();
  const [deniedFor, setDeniedFor] = useState<string | null>(null);

  useEffect(() => {
    if (!userId) return;
    let cancelled = false;
    void fetchOwnerRestaurants(slug)
      .then((list) => {
        if (!cancelled) setDeniedFor(list.some((r) => r.slug === slug) ? null : userId);
      })
      .catch(() => {
        // Unknown: the server still checks every request.
      });
    return () => {
      cancelled = true;
    };
  }, [userId, slug]);

  if (!userId || deniedFor !== userId) return <>{children}</>;
  return (
    <main className="mx-auto min-h-[100dvh] max-w-xl px-4 pt-3">
      <PageTopBar slug={slug} />
      <p role="alert" className="mt-4 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{t.ownerOnly}</p>
      <a href={tenantHref(waiterPath(slug, null), locale)} className="mt-3 inline-flex min-h-[44px] items-center text-sm font-semibold underline">
        {t.waiterBack}
      </a>
    </main>
  );
}
