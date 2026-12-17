"use client";

import { useState } from "react";
import Link from "next/link";
import { createClient } from "../../../../utils/supabase/client";
import { START_TEXT } from "../../../../lib/startI18n";
import { useStartLang } from "../../../../lib/startLang";

export default function ResetPasswordPage() {
  const lang = useStartLang();
  const t = START_TEXT[lang];
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const { error: err } = await createClient().auth.updateUser({ password });
    setBusy(false);
    if (err) setError(err.message);
    else setDone(true);
  };

  return (
    <main dir={lang === "he" ? "rtl" : "ltr"} className="flex min-h-[100dvh] items-center justify-center bg-zinc-50 px-4">
      <div className="w-full max-w-sm rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm">
        <h1 className="text-lg font-bold text-zinc-900">{t.resetTitle}</h1>
        {done ? (
          <p className="mt-4 text-sm text-zinc-700">
            {t.resetDone} <Link href="/start" className="font-semibold underline">{t.resetContinue}</Link>
          </p>
        ) : (
          <form onSubmit={(e) => void submit(e)} className="mt-4 space-y-3">
            <input
              type="password"
              required
              minLength={8}
              dir="ltr"
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={t.resetPlaceholder}
              className="w-full rounded-xl border border-zinc-300 px-3 py-2.5 text-sm outline-none ring-zinc-400 focus:ring-2"
            />
            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-xl bg-zinc-900 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60"
            >
              {busy ? t.saving : t.resetSubmit}
            </button>
            {error && <p className="text-xs text-red-600">{error}</p>}
          </form>
        )}
      </div>
    </main>
  );
}
