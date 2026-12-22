"use client";

import FeatureFlagsCard from "@/components/superadmin/FeatureFlagsCard";
import PlanLimitsCard from "@/components/superadmin/PlanLimitsCard";
import TaxCountriesCard from "@/components/superadmin/TaxCountriesCard";
import { useSuperadminLang } from "@/context/SuperadminLangContext";

export default function SuperadminDashboardPage() {
  const { t } = useSuperadminLang();
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-5 sm:px-6 sm:py-6 md:py-8">
      <header className="mb-6">
        <h1 className="text-xl font-bold text-zinc-900 sm:text-2xl">{t("dash.title")}</h1>
        <p className="mt-1 max-w-2xl text-sm leading-relaxed text-zinc-600">{t("dash.subtitle")}</p>
      </header>
      <div className="space-y-6">
        <FeatureFlagsCard />
        <PlanLimitsCard />
        <TaxCountriesCard />
      </div>
    </main>
  );
}
