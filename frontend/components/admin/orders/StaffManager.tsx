"use client";

import { useCallback, useEffect, useState } from "react";

import type { OrdersMessages } from "@/lib/ordersI18n";
import { addStaff, fetchStaff, removeStaff, type StaffMember } from "@/lib/ownerOrdersApi";

/** The owner's list of waiters and the link they use. */
export default function StaffManager({ slug, t }: { slug: string; t: OrdersMessages }) {
  const [staff, setStaff] = useState<StaffMember[]>([]);
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const link = typeof window === "undefined" ? "" : `${window.location.origin}/restaurants/${slug}/waiter`;

  const load = useCallback(
    () => fetchStaff(slug).then(setStaff).catch((e: Error) => setError(e.message)),
    [slug],
  );
  useEffect(() => {
    void load();
  }, [load]);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm">
      <h2 className="text-base font-semibold text-zinc-900">{t.staffTitle}</h2>
      <p className="mt-1 text-xs text-zinc-500">{t.staffHint}</p>
      <ul className="mt-2 divide-y divide-zinc-100">
        {staff.map((member) => (
          <li key={member.user_id} className="flex min-h-[44px] items-center justify-between gap-2 text-sm">
            <span className="truncate text-zinc-900" dir="ltr">{member.email ?? member.user_id}</span>
            <button type="button" disabled={busy} onClick={() => void run(() => removeStaff(slug, member.user_id))} className="shrink-0 text-red-600">
              {t.staffRemove}
            </button>
          </li>
        ))}
      </ul>
      <form
        className="mt-2 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void run(async () => {
            await addStaff(slug, email.trim());
            setEmail("");
          });
        }}
      >
        <input type="email" required dir="ltr" aria-label={t.staffEmail} placeholder={t.staffEmail} value={email} onChange={(e) => setEmail(e.target.value)}
          className="min-w-0 flex-1 rounded-xl border border-zinc-200 px-3 py-2 text-base" />
        <button type="submit" disabled={busy} className="rounded-xl bg-zinc-900 px-4 text-sm font-semibold text-white disabled:bg-zinc-300">
          {t.staffAdd}
        </button>
      </form>
      {error ? <p role="alert" className="mt-2 text-sm text-red-600">{error}</p> : null}
      <p className="mt-3 text-sm text-zinc-700">{t.staffLink}</p>
      <div className="mt-1 flex items-center gap-2">
        <a href={link} className="min-w-0 flex-1 truncate text-sm text-zinc-500 underline" dir="ltr">{link}</a>
        <button type="button" className="rounded-xl border border-zinc-200 px-3 py-1.5 text-sm"
          onClick={() => void navigator.clipboard?.writeText(link).then(() => setCopied(true))}>
          {copied ? t.copied : t.copy}
        </button>
      </div>
    </section>
  );
}
