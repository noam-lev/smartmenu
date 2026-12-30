"use client";

import { track } from "../../../lib/posthogClient";
import { useCallback, useEffect, useState, useSyncExternalStore } from "react";

import { useDialogs } from "@/context/DialogProvider";
import PageTopBar from "@/components/PageTopBar";
import { useTenantLocale } from "@/context/TenantLocaleContext";
import { fill, ordersMessages } from "@/lib/ordersI18n";
import { addStaff, fetchOrderingSettings, fetchTeam, OwnerApiError, removeStaff, resendStaffInvite, type StaffMember, type Team } from "@/lib/ownerOrdersApi";
import { tenantHref } from "@/lib/tenantLocale";

const card = "rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm";

/** Who can get into this restaurant: the owners (view only) and the waiters. */
export default function TeamPage({ restaurantSlug }: { restaurantSlug: string }) {
  const { locale, isRtl } = useTenantLocale();
  const t = ordersMessages(locale);
  const { confirm } = useDialogs();
  const [team, setTeam] = useState<Team | null>(null);
  const [orderingOff, setOrderingOff] = useState(false);
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [notice, setNotice] = useState<{ text: string; ok: boolean } | null>(null);
  const base = `/restaurants/${encodeURIComponent(restaurantSlug)}`;
  // The server has no origin; read it in a way hydration allows.
  const origin = useSyncExternalStore(() => () => {}, () => window.location.origin, () => "");
  const link = `${origin}${base}/waiter`;

  const load = useCallback(
    () => fetchTeam(restaurantSlug).then(setTeam).catch((e: Error) => setError(e.message)),
    [restaurantSlug],
  );
  useEffect(() => {
    void load();
    fetchOrderingSettings(restaurantSlug)
      .then((view) => setOrderingOff(!view.allowed || !view.ordering.channels.waiter))
      .catch(() => setOrderingOff(false));
  }, [load, restaurantSlug]);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await action();
      await load();
    } catch (e) {
      const code = e instanceof OwnerApiError ? e.code : undefined;
      setError(code === "staff_limit" ? t.staffFull : code === "staff_plan" ? t.staffNoPlan : (e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function remove(member: StaffMember) {
    const message = fill(t.staffRemoveConfirm, member.email ?? member.user_id);
    if (!(await confirm({ title: t.staffRemove, message, variant: "danger" }))) return;
    await run(() => removeStaff(restaurantSlug, member.user_id));
  }

  const mailed = (sent: boolean, address: string) =>
    setNotice({ text: fill(sent ? t.inviteSent : t.inviteFailed, address), ok: sent });

  const limit = team?.limit ?? null;
  const noWaiters = limit === 0;
  const full = limit !== null && limit > 0 && (team?.staff.length ?? 0) >= limit;

  // The add form is closed at the limit, so the server never sees the attempt: count it here.
  const blocked = noWaiters ? "staff_plan" : full ? "staff_limit" : null;
  useEffect(() => {
    if (blocked) track("limit_hit", { limit: blocked });
  }, [blocked]);

  const row = "flex min-h-[44px] items-center justify-between gap-2 text-sm";

  return (
    <main dir={isRtl ? "rtl" : "ltr"} lang={locale} className="min-h-[100dvh] bg-zinc-50 px-4 pb-16 pt-3">
      <div className="mx-auto max-w-xl space-y-4">
        <div>
          <PageTopBar slug={restaurantSlug} />
          <h1 className="text-2xl font-bold text-zinc-900">{t.teamNav}</h1>
        </div>
        {error ? <p role="alert" className="text-sm text-red-600">{error}</p> : null}

        <section className={card}>
          <h2 className="text-base font-semibold text-zinc-900">{t.staffTitle}</h2>
          <p className="mt-1 text-xs text-zinc-500">{t.staffHint}</p>
          {orderingOff ? (
            <p className="mt-2 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
              {t.staffOrderingOff}{" "}
              <a href={tenantHref(`${base}/admin/orders`, locale)} className="font-semibold underline">{t.staffSettingsLink}</a>
            </p>
          ) : null}
          <ul className="mt-2 divide-y divide-zinc-100">
            {team?.staff.map((member) => (
              <li key={member.user_id} className={row}>
                <span className="truncate text-zinc-900" dir="ltr">{member.email ?? member.user_id}</span>
                <button type="button" disabled={busy} className="min-h-[44px] ms-auto shrink-0 text-zinc-600 underline"
                  onClick={() => void run(async () => mailed((await resendStaffInvite(restaurantSlug, member.user_id)).sent, member.email ?? ""))}>
                  {t.inviteAgain}
                </button>
                <button type="button" disabled={busy} onClick={() => void remove(member)} className="min-h-[44px] shrink-0 text-red-600">
                  {t.staffRemove}
                </button>
              </li>
            ))}
          </ul>
          {noWaiters ? (
            <p className="mt-2 text-sm text-zinc-700">
              {t.staffNoPlan}{" "}
              <a href={tenantHref(`${base}/admin/billing`, locale)} className="font-semibold underline">{t.staffUpgrade}</a>
            </p>
          ) : (
            <form
              className="mt-2 flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                void run(async () => {
                  const added = await addStaff(restaurantSlug, email.trim());
                  mailed(added.invite_sent, added.email);
                  setEmail("");
                });
              }}
            >
              <input type="email" required dir="ltr" aria-label={t.staffEmail} placeholder={t.staffEmail} value={email} onChange={(e) => setEmail(e.target.value)}
                className="min-w-0 flex-1 rounded-xl border border-zinc-200 px-3 py-2 text-base" />
              <button type="submit" disabled={busy || full} className="rounded-xl bg-zinc-900 px-4 text-sm font-semibold text-white disabled:bg-zinc-300">
                {t.staffAdd}
              </button>
            </form>
          )}
          {limit !== null && limit > 0 ? (
            <p className="mt-2 text-xs text-zinc-500">{fill(t.staffCount, String(team?.staff.length ?? 0)).replace("{{max}}", String(limit))}</p>
          ) : null}
          {full ? <p className="mt-1 text-sm text-amber-700">{t.staffFull}</p> : null}
          {notice ? (
            <p role="status" className={`mt-2 text-sm font-semibold ${notice.ok ? "text-emerald-700" : "text-amber-700"}`}>{notice.text}</p>
          ) : null}
          <p className="mt-3 text-sm text-zinc-700">{t.staffLink}</p>
          <div className="mt-1 flex items-center gap-2">
            <a href={link} className="min-w-0 flex-1 truncate text-sm text-zinc-500 underline" dir="ltr">{link}</a>
            <button type="button" className="rounded-xl border border-zinc-200 px-3 py-1.5 text-sm"
              onClick={() => void navigator.clipboard?.writeText(link).then(() => setCopied(true))}>
              {copied ? t.copied : t.copy}
            </button>
          </div>
        </section>

        <section className={card}>
          <h2 className="text-base font-semibold text-zinc-900">{t.ownersTitle}</h2>
          <ul className="mt-2 divide-y divide-zinc-100">
            {team?.owners.map((member) => (
              <li key={member.user_id} className={row}>
                <span className="truncate text-zinc-900" dir="ltr">{member.email ?? member.user_id}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </main>
  );
}
