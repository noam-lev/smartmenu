import PlanLimitsCard from "@/components/superadmin/PlanLimitsCard";

export default function SuperadminDashboardPage() {
  return (
    <main className="px-4 py-5 sm:px-6 sm:py-6 md:py-8">
      <h1 className="text-xl font-bold text-zinc-900 sm:text-2xl">Dashboard</h1>
      <p className="mt-2 max-w-xl text-sm leading-relaxed text-zinc-600 sm:text-base">
        Superadmin overview. Wire metrics, health checks, and tenant summaries here.
      </p>
      <div className="mt-4">
        <PlanLimitsCard />
      </div>
    </main>
  );
}
