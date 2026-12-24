"use client";

import { useCallback, useEffect, useState } from "react";

import { buildApiUrl } from "@/lib/apiBase";
import { fill, type OrdersMessages } from "@/lib/ordersI18n";
import { addPrinter, fetchPrinters, removePrinter, testPrinter, type Printer } from "@/lib/ownerOrdersApi";
import type { Locale } from "@/types/menu";

export default function PrinterManager({ slug, t, locale }: { slug: string; t: OrdersMessages; locale: Locale }) {
  const [printers, setPrinters] = useState<Printer[]>([]);
  const [kinds, setKinds] = useState<{ kind: string; label: string }[]>([]);
  const [kind, setKind] = useState("");
  const [name, setName] = useState("");
  const [paper, setPaper] = useState<384 | 576>(576);
  const [address, setAddress] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(
    () =>
      fetchPrinters(slug)
        .then((data) => {
          setPrinters(data.printers);
          setKinds(data.kinds);
          setKind((current) => current || (data.kinds[0]?.kind ?? ""));
        })
        // Hidden until the printing migration has run.
        .catch(() => setKinds([])),
    [slug],
  );
  useEffect(() => {
    void load();
  }, [load]);

  if (kinds.length === 0) return null;

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setNote(null);
    try {
      await action();
      await load();
    } catch (e) {
      setNote((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const input = "rounded-xl border border-zinc-200 bg-white px-3 py-2 text-base text-zinc-900";

  return (
    <section className="space-y-2 rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm">
      <h2 className="text-base font-semibold text-zinc-900">{t.printersTitle}</h2>
      <p className="text-xs text-zinc-500">{t.printersHint}</p>
      <ul className="divide-y divide-zinc-100">
        {printers.map((p) => (
          <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
            <span>
              <span className="block font-semibold text-zinc-900">{p.name || p.kind}</span>
              <span className="text-xs text-zinc-500">
                {p.last_seen_at ? fill(t.printerSeen, new Date(p.last_seen_at).toLocaleString(locale === "he" ? "he-IL" : "en-GB")) : t.printerNever}
              </span>
            </span>
            <span className="flex gap-3">
              <button type="button" disabled={busy} className="font-semibold" onClick={() => void run(async () => { await testPrinter(slug, p.id); setNote(t.printerTestSent); })}>
                {t.printerTest}
              </button>
              <button type="button" disabled={busy} className="text-red-600" onClick={() => void run(() => removePrinter(slug, p.id))}>
                {t.printerRemove}
              </button>
            </span>
          </li>
        ))}
      </ul>
      <form
        className="grid grid-cols-2 gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void run(async () => {
            const added = await addPrinter(slug, { kind, name: name.trim(), paper_width: paper });
            setAddress(new URL(buildApiUrl(added.path), window.location.origin).toString());
            setName("");
          });
        }}
      >
        <input className={`${input} col-span-2`} maxLength={40} placeholder={t.printerName} aria-label={t.printerName} value={name} onChange={(e) => setName(e.target.value)} />
        <select className={input} aria-label={t.printerType} value={kind} onChange={(e) => setKind(e.target.value)}>
          {kinds.map((k) => <option key={k.kind} value={k.kind}>{k.label}</option>)}
        </select>
        <select className={input} aria-label={t.printerPaper} value={paper} onChange={(e) => setPaper(Number(e.target.value) as 384 | 576)}>
          <option value={576}>80mm</option>
          <option value={384}>58mm</option>
        </select>
        <button type="submit" disabled={busy} className="col-span-2 min-h-[44px] rounded-xl bg-zinc-900 text-sm font-semibold text-white disabled:bg-zinc-300">
          {t.printerAdd}
        </button>
      </form>
      {address ? (
        <div className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
          <p>{t.printerAddress}</p>
          <p className="mt-1 break-all font-mono text-xs" dir="ltr">{address}</p>
        </div>
      ) : null}
      {note ? <p role="status" className="text-sm text-zinc-600">{note}</p> : null}
    </section>
  );
}
