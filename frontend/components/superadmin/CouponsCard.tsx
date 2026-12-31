"use client";

import { useEffect, useState, type FormEvent } from "react";

import { createCoupon, deleteCoupon, fetchCoupons, type SuperadminCoupon } from "@/lib/superadminApi";
import { EMPTY_COUPON, couponBody, randomCode, type CouponForm } from "@/lib/couponForm";
import { useSuperadminLang } from "@/context/SuperadminLangContext";

const INPUT = "w-full rounded-lg border border-zinc-300 bg-white px-2 py-1.5 text-sm";

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs leading-snug text-zinc-600">{label}</span>
      {children}
    </label>
  );
}

/** Create, list and delete discount codes. */
export default function CouponsCard() {
  const { t, lang } = useSuperadminLang();
  const [coupons, setCoupons] = useState<SuperadminCoupon[] | null>(null);
  const [plans, setPlans] = useState<string[]>([]);
  const [form, setForm] = useState<CouponForm>(EMPTY_COUPON);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function load() {
    const res = await fetchCoupons();
    setCoupons(res.coupons);
    setPlans(res.plans);
  }

  useEffect(() => {
    let cancelled = false;
    fetchCoupons()
      .then((res) => {
        if (cancelled) return;
        setCoupons(res.coupons);
        setPlans(res.plans);
      })
      .catch((e: Error) => {
        if (cancelled) return;
        setCoupons([]);
        setError(e.message);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const set = <K extends keyof CouponForm>(key: K, value: CouponForm[K]) =>
    setForm((f) => ({ ...f, [key]: value }));

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await action();
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void run(async () => {
      await createCoupon(couponBody(form));
      setForm(EMPTY_COUPON);
      setNotice(t("coupons.created"));
    });
  }

  function remove(coupon: SuperadminCoupon) {
    if (!window.confirm(t("coupons.confirmDelete", { code: coupon.code ?? coupon.name }))) return;
    void run(() => deleteCoupon(coupon.id));
  }

  const planName = (key: string) => {
    const [tier, interval] = key.split(":");
    return interval ? `${t(`plan.${tier}`)} · ${t(`coupons.${interval}`)}` : key;
  };
  const day = (iso: string) => new Date(iso).toLocaleDateString(lang === "he" ? "he-IL" : "en-GB");
  const value = (c: SuperadminCoupon) =>
    c.type === "percentage"
      ? `${(c.basis_points ?? 0) / 100}%`
      : Object.entries(c.amounts ?? {})
          .map(([currency, cents]) => `${cents / 100} ${currency.toUpperCase()}`)
          .join(" / ");
  const duration = (c: SuperadminCoupon) =>
    c.duration === "repeating"
      ? t("coupons.monthsValue", { n: c.duration_in_months ?? 0 })
      : t(`coupons.${c.duration}`);

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-xl font-bold text-zinc-900 sm:text-2xl">{t("coupons.title")}</h1>
        <p className="mt-1 text-sm text-zinc-600">{t("coupons.hint")}</p>
      </header>

      {error && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
      {notice && <p role="status" className="rounded-lg bg-green-50 px-3 py-2 text-sm text-green-700">{notice}</p>}

      <form onSubmit={submit} className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm sm:p-5">
        <h2 className="mb-3 text-base font-semibold text-zinc-900">{t("coupons.new")}</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={t("coupons.name")}>
            <input required maxLength={100} className={INPUT} value={form.name} onChange={(e) => set("name", e.target.value)} />
          </Field>
          <div>
            <Field label={t("coupons.code")}>
              <input required minLength={3} maxLength={64} pattern="[A-Za-z0-9]+" dir="ltr" className={INPUT}
                value={form.code} onChange={(e) => set("code", e.target.value)} />
            </Field>
            <button type="button" onClick={() => set("code", randomCode())} className="mt-1 text-xs font-medium text-zinc-700 underline">
              {t("coupons.random")}
            </button>
          </div>
          <Field label={t("coupons.type")}>
            <select className={INPUT} value={form.type} onChange={(e) => set("type", e.target.value as CouponForm["type"])}>
              <option value="percentage">{t("coupons.percentage")}</option>
              <option value="fixed">{t("coupons.fixed")}</option>
            </select>
          </Field>
          {form.type === "percentage" ? (
            <Field label={t("coupons.percent")}>
              <input required type="number" min={0.01} max={100} step={0.01} dir="ltr" className={INPUT}
                value={form.percent} onChange={(e) => set("percent", e.target.value)} />
            </Field>
          ) : (
            <div className="grid grid-cols-2 gap-3">
              <Field label={t("coupons.usd")}>
                <input required={!form.ils} type="number" min={0.01} step={0.01} dir="ltr" className={INPUT}
                  value={form.usd} onChange={(e) => set("usd", e.target.value)} />
              </Field>
              <Field label={t("coupons.ils")}>
                <input required={!form.usd} type="number" min={0.01} step={0.01} dir="ltr" className={INPUT}
                  value={form.ils} onChange={(e) => set("ils", e.target.value)} />
              </Field>
            </div>
          )}
          <Field label={t("coupons.duration")}>
            <select className={INPUT} value={form.duration} onChange={(e) => set("duration", e.target.value as CouponForm["duration"])}>
              <option value="once">{t("coupons.once")}</option>
              <option value="repeating">{t("coupons.repeating")}</option>
              <option value="forever">{t("coupons.forever")}</option>
            </select>
          </Field>
          {form.duration === "repeating" ? (
            <Field label={t("coupons.months")}>
              <input required type="number" min={1} max={999} dir="ltr" className={INPUT}
                value={form.months} onChange={(e) => set("months", e.target.value)} />
            </Field>
          ) : <div className="hidden sm:block" />}
          <Field label={t("coupons.max")}>
            <input type="number" min={1} dir="ltr" className={INPUT} value={form.max} onChange={(e) => set("max", e.target.value)} />
          </Field>
          <Field label={t("coupons.perCustomer")}>
            <input type="number" min={1} dir="ltr" className={INPUT} value={form.perCustomer} onChange={(e) => set("perCustomer", e.target.value)} />
          </Field>
          <Field label={t("coupons.starts")}>
            <input type="date" dir="ltr" className={INPUT} value={form.starts} onChange={(e) => set("starts", e.target.value)} />
          </Field>
          <Field label={t("coupons.ends")}>
            <input type="date" dir="ltr" min={form.starts || undefined} className={INPUT} value={form.ends} onChange={(e) => set("ends", e.target.value)} />
          </Field>
        </div>
        {plans.length > 0 && (
          <fieldset className="mt-3">
            <legend className="mb-1 text-xs text-zinc-600">{t("coupons.plans")}</legend>
            <div className="flex flex-wrap gap-x-4 gap-y-2">
              {plans.map((p) => (
                <label key={p} className="flex items-center gap-1.5 text-sm text-zinc-800">
                  <input type="checkbox" checked={form.products.includes(p)}
                    onChange={(e) =>
                      set("products", e.target.checked ? [...form.products, p] : form.products.filter((x) => x !== p))
                    } />
                  {planName(p)}
                </label>
              ))}
            </div>
          </fieldset>
        )}
        <button type="submit" disabled={busy} className="mt-4 rounded-lg bg-zinc-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
          {t("coupons.create")}
        </button>
      </form>

      <section className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm sm:p-5">
        <h2 className="mb-3 text-base font-semibold text-zinc-900">{t("coupons.list")}</h2>
        {coupons === null ? (
          <p className="text-sm text-zinc-500">{t("shell.loading")}</p>
        ) : coupons.length === 0 ? (
          <p className="text-sm text-zinc-500">{t("coupons.none")}</p>
        ) : (
          <ul className="divide-y divide-zinc-100">
            {coupons.map((c) => (
              <li key={c.id} className="flex flex-wrap items-start justify-between gap-3 py-3">
                <div className="min-w-0">
                  <p className="flex flex-wrap items-center gap-2 text-sm font-semibold text-zinc-900">
                    <span dir="ltr" className="font-mono break-all">{c.code ?? t("coupons.noCode")}</span>
                    <span dir="ltr">{value(c)}</span>
                    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${c.usable ? "bg-green-100 text-green-800" : "bg-zinc-200 text-zinc-600"}`}>
                      {t(c.usable ? "coupons.active" : "coupons.inactive")}
                    </span>
                  </p>
                  <p className="mt-1 text-xs leading-relaxed text-zinc-500">
                    {[
                      c.name,
                      duration(c),
                      c.max_redemptions === null
                        ? t("coupons.usedUnlimited", { n: c.redemptions_count ?? 0 })
                        : t("coupons.used", { n: c.redemptions_count ?? 0, max: c.max_redemptions }),
                      c.starts_at && t("coupons.from", { d: day(c.starts_at) }),
                      c.ends_at && t("coupons.expires", { d: day(c.ends_at) }),
                      c.products.length ? c.products.map(planName).join(", ") : t("coupons.allPlans"),
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                </div>
                <button type="button" disabled={busy} onClick={() => remove(c)}
                  className="rounded-lg border border-red-200 px-3 py-1.5 text-xs font-medium text-red-700 disabled:opacity-50">
                  {t("coupons.delete")}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
