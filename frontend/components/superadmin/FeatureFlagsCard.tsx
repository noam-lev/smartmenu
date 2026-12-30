"use client";

import { useEffect, useState } from "react";

import { useSuperadminLang } from "@/context/SuperadminLangContext";
import { useFadingStatus } from "@/hooks/useFadingStatus";
import { fetchFeatureFlags, saveFeatureFlags, type FeatureFlags } from "@/lib/superadminApi";

/** Platform-wide switches. */
export default function FeatureFlagsCard() {
  const { t } = useSuperadminLang();
  const [flags, setFlags] = useState<FeatureFlags | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  useFadingStatus(status, t("limits.saved"), setStatus);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    fetchFeatureFlags()
      .then(setFlags)
      .catch((e: Error) => setStatus(e.message));
  }, []);

  async function toggle(next: FeatureFlags) {
    setIsSaving(true);
    setStatus(null);
    try {
      setFlags(await saveFeatureFlags(next));
      setStatus(t("limits.saved"));
    } catch (e) {
      setStatus((e as Error).message);
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <section className="w-full rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm sm:p-5">
      <h2 className="text-base font-semibold text-zinc-900">{t("flags.title")}</h2>
      {flags ? (
        <label className="mt-3 flex items-start gap-3">
          <input
            type="checkbox"
            className="mt-1 h-4 w-4"
            checked={flags.free_gets_pro_ordering}
            disabled={isSaving}
            onChange={(e) => void toggle({ ...flags, free_gets_pro_ordering: e.target.checked })}
          />
          <span>
            <span className="block text-sm font-medium text-zinc-900">{t("flags.freeOrdering")}</span>
            <span className="block text-sm text-zinc-500">{t("flags.freeOrderingHint")}</span>
          </span>
        </label>
      ) : null}
      {status ? <p className="mt-2 text-sm text-zinc-500">{status}</p> : null}
    </section>
  );
}
