"use client";

import { useEffect, useState } from "react";

import { TotpEnroll } from "../../../../components/superadmin/Mfa";
import { useSuperadminLang } from "../../../../context/SuperadminLangContext";
import { createClient } from "../../../../utils/supabase/client";

export default function SuperadminSecurityPage() {
  const { t, dir } = useSuperadminLang();
  const [enabled, setEnabled] = useState<boolean | null>(null);

  useEffect(() => {
    void createClient()
      .auth.mfa.listFactors()
      .then(({ data }) => setEnabled(Boolean(data?.totp.length)));
  }, []);

  return (
    <main dir={dir} className="mx-auto w-full max-w-md px-4 py-6">
      <h1 className="text-xl font-bold text-zinc-900">{t("mfa.title")}</h1>
      <div className="mt-4 rounded-2xl border border-zinc-200 bg-white p-5">
        {enabled === null ? (
          <p className="text-sm text-zinc-500">{t("shell.loading")}</p>
        ) : enabled ? (
          <p className="text-sm font-medium text-emerald-700">{t("mfa.enabled")}</p>
        ) : (
          <TotpEnroll onVerified={() => setEnabled(true)} />
        )}
      </div>
    </main>
  );
}
