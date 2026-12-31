"use client";

/** The superadmin's second sign-in step: a 6-digit code from an authenticator app. */

import { useState } from "react";

import { useSuperadminLang } from "../../context/SuperadminLangContext";
import { createClient } from "../../utils/supabase/client";

const inputClass =
  "w-full rounded-xl border border-zinc-300 bg-white px-3 py-2.5 text-center text-lg tracking-[0.4em] text-zinc-900 outline-none focus:border-zinc-900";
const buttonClass =
  "min-h-11 w-full rounded-xl bg-zinc-900 py-2.5 text-sm font-semibold text-white disabled:opacity-40";

function CodeForm({ factorId, onVerified }: { factorId: string | null; onVerified: () => void }) {
  const { t } = useSuperadminLang();
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setFailed(false);
    const supabase = createClient();
    let id = factorId;
    if (!id) {
      const { data } = await supabase.auth.mfa.listFactors();
      id = data?.totp[0]?.id ?? null;
    }
    const { error } = id
      ? await supabase.auth.mfa.challengeAndVerify({ factorId: id, code })
      : { error: new Error("no factor") };
    setBusy(false);
    if (error) setFailed(true);
    else onVerified();
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="space-y-3">
      <input
        dir="ltr"
        inputMode="numeric"
        autoComplete="one-time-code"
        maxLength={6}
        aria-label={t("mfa.code")}
        placeholder="000000"
        value={code}
        onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
        className={inputClass}
      />
      {failed ? <p role="alert" className="text-sm text-red-600">{t("mfa.wrong")}</p> : null}
      <button type="submit" disabled={busy || code.length !== 6} className={buttonClass}>
        {t("mfa.verify")}
      </button>
    </form>
  );
}

export function TotpChallenge({ onVerified }: { onVerified: () => void }) {
  const { t } = useSuperadminLang();
  return (
    <div className="space-y-3">
      <p className="text-sm text-zinc-500">{t("mfa.challengeHint")}</p>
      <CodeForm factorId={null} onVerified={onVerified} />
    </div>
  );
}

export function TotpEnroll({ onVerified }: { onVerified: () => void }) {
  const { t } = useSuperadminLang();
  const [factor, setFactor] = useState<{ id: string; qr: string; secret: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function start() {
    setBusy(true);
    setFailed(false);
    const supabase = createClient();
    // A setup that was abandoned half way would block a new one.
    const { data: existing } = await supabase.auth.mfa.listFactors();
    for (const old of existing?.all ?? []) {
      if (old.status === "unverified") await supabase.auth.mfa.unenroll({ factorId: old.id });
    }
    const { data, error } = await supabase.auth.mfa.enroll({ factorType: "totp" });
    setBusy(false);
    if (error || !data) setFailed(true);
    else setFactor({ id: data.id, qr: data.totp.qr_code, secret: data.totp.secret });
  }

  if (!factor) {
    return (
      <div className="space-y-3">
        <p className="text-sm text-zinc-500">{t("mfa.enrollHint")}</p>
        {failed ? <p role="alert" className="text-sm text-red-600">{t("mfa.startFailed")}</p> : null}
        <button type="button" onClick={() => void start()} disabled={busy} className={buttonClass}>
          {t("mfa.start")}
        </button>
      </div>
    );
  }
  return (
    <div className="space-y-3">
      <p className="text-sm text-zinc-500">{t("mfa.scan")}</p>
      {/* eslint-disable-next-line @next/next/no-img-element -- an inline data URL from Supabase */}
      <img src={factor.qr} alt="QR" className="mx-auto h-44 w-44 bg-white p-2" />
      <p dir="ltr" className="break-all text-center font-mono text-xs text-zinc-500">{factor.secret}</p>
      <CodeForm factorId={factor.id} onVerified={onVerified} />
    </div>
  );
}
