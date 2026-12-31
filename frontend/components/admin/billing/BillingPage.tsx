"use client";

import { useCallback, useEffect, useState } from "react";
import { Check } from "lucide-react";
import PageTopBar from "../../PageTopBar";
import { useAuthUser } from "../../../hooks/useAuthUser";
import { useTenantLocale } from "../../../context/TenantLocaleContext";
import {
  BILLING_PLANS,
  BillingError,
  billingState,
  couponPrice,
  type Coupon,
  formatPrice,
  getBilling,
  getPrices,
  changePlan,
  planDirection,
  pickCurrency,
  openPortal,
  parsePlanChoice,
  payNow,
  startCheckout,
  type BillingInterval,
  type BillingPlan,
  type BillingSummary,
  type PlanPrices,
} from "../../../lib/billingApi";
import { billingMessages, formatBillingDate } from "../../../lib/billingI18n";
import { clearCoupon } from "../../../lib/coupon";
import CouponField from "./CouponField";
import { getUiMessage } from "../../../utils/i18n";

const POLL_MS = 3000;
const POLL_MAX = 20;

/** Struck-through 12-month list price, shown subtly next to a discounted yearly price. */
function yearlyOriginal(prices: PlanPrices | null, plan: BillingPlan, currency: string, yearly: number, locale: string) {
  const monthly = prices?.[plan]?.month?.[currency];
  if (!monthly || monthly * 12 <= yearly) return null;
  return formatPrice(monthly * 12, currency, locale);
}

function PlanFeatures({ features }: { features: string[] }) {
  return (
    <ul className="mt-2 flex-1 space-y-1.5 text-sm text-zinc-600">
      {features.map((feature) => (
        <li key={feature} className="flex gap-2">
          <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" aria-hidden />
          <span>{feature}</span>
        </li>
      ))}
    </ul>
  );
}

export default function BillingPage({ restaurantSlug }: { restaurantSlug: string }) {
  const { locale, isRtl } = useTenantLocale();
  const t = billingMessages(locale);
  const { userId } = useAuthUser();

  const [prices, setPrices] = useState<PlanPrices | null>(null);
  const [summary, setSummary] = useState<BillingSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [interval, setInterval_] = useState<BillingInterval>("month");
  const [highlight, setHighlight] = useState<BillingPlan | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  // "paid" waits until a card trial is really over; "checkout" is satisfied by a trial too.
  const [activating, setActivating] = useState<"checkout" | "paid" | null>(null);
  const [applied, setApplied] = useState<{ code: string; coupon: Coupon } | null>(null);
  const [slowActivation, setSlowActivation] = useState(false);
  const [confirming, setConfirming] = useState<{
    plan: BillingPlan;
    interval: BillingInterval;
    pay?: boolean;
  } | null>(null);
  const [changeNote, setChangeNote] = useState<string | null>(null);

  const load = useCallback(async () => {
    // One quiet retry: right after a payment the plan row is being rewritten by the webhook.
    for (let attempt = 0; attempt < 2; attempt += 1) {
      try {
        const s = await getBilling(restaurantSlug);
        setSummary(s);
        setError(null);
        return s;
      } catch (e) {
        if (e instanceof BillingError && e.status === 403) {
          setError(t.ownerOnly);
          return null;
        }
        if (attempt === 0) await new Promise((resolve) => setTimeout(resolve, 1500));
      }
    }
    setError(t.loadError);
    return null;
  }, [restaurantSlug, t.loadError, t.ownerOnly]);

  // Plan picked on the landing page / sign-up (?plan= in the URL, else remembered in localStorage).
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const choice = parsePlanChoice(
      params.get("plan") ?? localStorage.getItem("tafrito_plan"),
      params.get("interval") ?? localStorage.getItem("tafrito_interval"),
    );
    setHighlight(choice.plan);
    setInterval_(choice.interval);
    if (params.get("billing") === "success") {
      setActivating("checkout");
      clearCoupon();
    }
  }, []);

  useEffect(() => {
    if (!userId) return;
    void load();
  }, [userId, load]);

  // Prices come from Polar, so the page always matches what checkout will charge.
  useEffect(() => {
    if (!userId) return;
    let cancelled = false;
    void getPrices(restaurantSlug)
      .then((p) => {
        if (!cancelled) setPrices(p);
      })
      .catch(() => {
        // Without prices the cards say the price is shown at checkout.
      });
    return () => {
      cancelled = true;
    };
  }, [userId, restaurantSlug]);

  // After paying, the plan changes when the payment provider's webhook arrives: poll for it.
  useEffect(() => {
    if (!activating || !userId) return;
    let tries = 0;
    const timer = window.setInterval(() => {
      tries += 1;
      void load().then((s) => {
        const done = s && s.managed_by_provider && s.plan_tier !== "free" && s.status === "active";
        if (done && (activating === "checkout" || !s.card_trial_end)) {
          setActivating(null);
          localStorage.removeItem("tafrito_plan");
          localStorage.removeItem("tafrito_interval");
        } else if (tries >= POLL_MAX) {
          setActivating(null);
          setSlowActivation(true);
        }
      });
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [activating, userId, load]);

  const go = async (key: string, action: () => Promise<string>) => {
    setBusy(key);
    setError(null);
    try {
      window.location.href = await action();
    } catch (e) {
      setBusy(null);
      setError(e instanceof BillingError && e.status !== 502 && e.status !== 503 ? e.message : t.checkoutFailed);
    }
  };

  const confirmChange = async () => {
    if (!confirming) return;
    setBusy("change");
    setError(null);
    try {
      if (confirming.pay) {
        await payNow(restaurantSlug, confirming.plan, confirming.interval);
        setConfirming(null);
        setChangeNote(t.upgraded);
        setActivating("paid");
        return;
      }
      const res = await changePlan(restaurantSlug, confirming.plan, confirming.interval);
      setConfirming(null);
      if (res.result === "upgraded") {
        setChangeNote(t.upgraded);
        setActivating("checkout");
      } else {
        setChangeNote(t.scheduled.replace("{{date}}", formatBillingDate(res.applies_at ?? null, locale)));
      }
      await load();
    } catch (e) {
      setError(e instanceof BillingError && e.status >= 400 && e.status < 500 ? e.message : t.changeFailed);
    } finally {
      setBusy(null);
    }
  };

  const state = summary ? billingState(summary) : null;
  const dateText = summary ? formatBillingDate(summary.current_period_end, locale) : "";
  const inTrial = state === "card_trial";
  const canChange = (state === "paid" || inTrial) && summary?.billing_enabled;
  const offer = summary?.card_trial_offer ?? null;
  const chargeDate = formatBillingDate(summary?.card_trial_end ?? offer?.first_charge_at ?? null, locale);
  const canBuy = state === "trial" || state === "trial_ended" || state === "manual";

  return (
    <div className="min-h-[100dvh] bg-zinc-50" dir={isRtl ? "rtl" : "ltr"}>
      <div className="mx-auto max-w-4xl px-4 py-6">
        <PageTopBar slug={restaurantSlug} />
        <header className="mb-6 flex items-start gap-3 border-b border-zinc-200 pb-4">
          <div className="min-w-0 flex-1">
            <p className="text-xs font-semibold uppercase tracking-wide text-zinc-500">
              {getUiMessage("ownerDashboard", locale)}
            </p>
            <h1 className="mt-1 text-2xl font-bold text-zinc-900">{t.title}</h1>
            <p className="mt-2 text-sm text-zinc-600">{t.subtitle}</p>
          </div>
        </header>

        {!summary && !error ? <p className="text-sm text-zinc-500">{t.loading}</p> : null}
        {error ? (
          <p role="alert" className="mb-4 text-sm text-red-600">
            {error}
          </p>
        ) : null}
        {activating ? <p className="mb-4 rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800">{t.processing}</p> : null}
        {slowActivation ? <p className="mb-4 rounded-xl bg-amber-50 p-3 text-sm text-amber-800">{t.processingSlow}</p> : null}

        {summary && state ? (
          <div className="space-y-6">
            <section className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm">
              <p className="text-xs font-semibold uppercase tracking-wide text-zinc-500">{t.currentPlan}</p>
              <p className="mt-1 text-lg font-bold text-zinc-900">
                {summary.plan_tier && summary.plan_tier in t.plan
                  ? t.plan[summary.plan_tier as BillingPlan].name
                  : summary.plan_tier}
              </p>
              <p className={`mt-1 text-sm ${state === "past_due" || state === "trial_ended" ? "text-red-600" : "text-zinc-600"}`}>
                {t.state[state]}
              </p>
              {dateText && (state === "paid" || state === "past_due") ? (
                <p className="mt-1 text-xs text-zinc-500">{t.renews.replace("{{date}}", dateText)}</p>
              ) : null}
              {dateText && state === "paid_canceling" ? (
                <p className="mt-1 text-xs text-zinc-500">{t.endsOn.replace("{{date}}", dateText)}</p>
              ) : null}
              {state === "card_trial" ? (
                <p className="mt-1 text-xs text-zinc-500">{t.firstCharge.replace("{{date}}", chargeDate)}</p>
              ) : null}
              {summary.pending_change ? (
                <p className="mt-1 text-xs text-amber-700">
                  {t.pendingChange
                    .replace("{{plan}}", t.plan[summary.pending_change.plan].name)
                    .replace("{{interval}}", summary.pending_change.interval === "year" ? t.yearly : t.monthly)
                    .replace("{{date}}", formatBillingDate(summary.pending_change.applies_at, locale))}
                </p>
              ) : null}
              {state === "paid" || state === "paid_canceling" || state === "past_due" || inTrial || state === "card_trial_canceling" ? (
                <button
                  type="button"
                  disabled={busy !== null}
                  onClick={() => void go("portal", () => openPortal(restaurantSlug))}
                  className="mt-3 rounded-xl bg-zinc-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60"
                >
                  {busy === "portal" ? t.redirecting : t.manage}
                </button>
              ) : null}
              {summary.managed_by_provider ? (
                <button
                  type="button"
                  disabled={busy !== null}
                  onClick={() => void go("receipts", () => openPortal(restaurantSlug))}
                  className="ms-2 mt-3 rounded-xl border border-zinc-300 px-4 py-2 text-sm font-semibold text-zinc-700 disabled:opacity-60"
                >
                  {busy === "receipts" ? t.redirecting : t.receipts}
                </button>
              ) : null}
              {summary.billing_enabled || summary.managed_by_provider ? (
                <p className="mt-3 text-xs text-zinc-500">{t.invoiceNote}</p>
              ) : null}
            </section>

            {changeNote ? <p className="rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800">{changeNote}</p> : null}

            {canChange ? (
              <section>
                <h2 className="mb-3 text-sm font-semibold text-zinc-700">{t.changePlanTitle}</h2>
                <div className="mb-4 inline-flex rounded-xl border border-zinc-200 bg-white p-1 text-sm">
                  {(["month", "year"] as const).map((i) => (
                    <button
                      key={i}
                      type="button"
                      aria-pressed={interval === i}
                      onClick={() => {
                        setInterval_(i);
                        setConfirming(null);
                      }}
                      className={`rounded-lg px-4 py-1.5 font-semibold ${interval === i ? "bg-zinc-900 text-white" : "text-zinc-600"}`}
                    >
                      {i === "month" ? t.monthly : t.yearly}
                    </button>
                  ))}
                </div>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                  {BILLING_PLANS.map((plan) => {
                    const direction = planDirection(
                      { plan: summary.plan_tier, interval: summary.billing_interval },
                      { plan, interval },
                    );
                    const options = prices?.[plan]?.[interval];
                    const currency = pickCurrency(options, Intl.DateTimeFormat().resolvedOptions().timeZone);
                    const isConfirming = confirming?.plan === plan && confirming.interval === interval;
                    const intervalLabel = interval === "year" ? t.yearly : t.monthly;
                    return (
                      <div
                        key={plan}
                        className={`flex flex-col rounded-2xl border bg-white p-4 shadow-sm ${direction === "current" ? "border-emerald-500 ring-2 ring-emerald-200" : "border-zinc-200"}`}
                      >
                        <h3 className="text-lg font-bold text-zinc-900">{t.plan[plan].name}</h3>
                        <PlanFeatures features={t.plan[plan].features} />
                        {options && currency ? (
                          <p className="mt-3 text-2xl font-bold text-zinc-900">
                            {interval === "year" && yearlyOriginal(prices, plan, currency, options[currency], locale) ? (
                              <s className="me-2.5 ms-0.5 inline-block text-sm font-normal text-zinc-400">{yearlyOriginal(prices, plan, currency, options[currency], locale)}</s>
                            ) : null}
                            {formatPrice(options[currency], currency, locale)}
                            <span className="ms-1 text-sm font-medium text-zinc-500">
                              {interval === "month" ? t.perMonth : t.perYear}
                            </span>
                          </p>
                        ) : null}
                        {direction === "current" && !isConfirming ? (
                          <p className="mt-3 text-sm font-semibold text-emerald-700">{t.currentBadge}</p>
                        ) : null}
                        {direction === "current" && !isConfirming && !inTrial ? null : isConfirming ? (
                          <div className="mt-3 space-y-2">
                            <p className="text-xs text-zinc-700">
                              {(confirming.pay
                                ? t.confirmPayNow
                                : inTrial
                                  ? t.confirmTrialSwitch
                                  : direction === "upgrade"
                                    ? t.confirmUpgrade
                                    : t.confirmDowngrade)
                                .replace("{{plan}}", t.plan[plan].name)
                                .replace("{{interval}}", intervalLabel)
                                .replace("{{date}}", inTrial ? chargeDate : dateText)}
                            </p>
                            <div className="flex gap-2">
                              <button
                                type="button"
                                disabled={busy !== null}
                                onClick={() => void confirmChange()}
                                className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60"
                              >
                                {busy === "change" ? t.changing : t.confirmYes}
                              </button>
                              <button
                                type="button"
                                disabled={busy !== null}
                                onClick={() => setConfirming(null)}
                                className="rounded-xl border border-zinc-300 px-4 py-2 text-sm font-semibold text-zinc-700"
                              >
                                {t.confirmNo}
                              </button>
                            </div>
                          </div>
                        ) : (
                          <div className="mt-3 flex flex-wrap gap-2">
                            {direction !== "current" || summary.pending_change ? (
                              <button
                                type="button"
                                disabled={busy !== null}
                                onClick={() => {
                                  setChangeNote(null);
                                  setConfirming({ plan, interval });
                                }}
                                className={`rounded-xl px-4 py-2 text-sm font-semibold disabled:opacity-60 ${direction === "upgrade" ? "bg-emerald-600 text-white" : "border border-zinc-300 text-zinc-700"}`}
                              >
                                {direction === "current" ? t.keepPlan : direction === "upgrade" ? t.upgrade : t.downgrade}
                              </button>
                            ) : null}
                            {inTrial ? (
                              <button
                                type="button"
                                disabled={busy !== null}
                                onClick={() => {
                                  setChangeNote(null);
                                  setConfirming({ plan, interval, pay: true });
                                }}
                                className="rounded-xl border border-zinc-300 px-4 py-2 text-sm font-semibold text-zinc-700 disabled:opacity-60"
                              >
                                {t.payNow}
                              </button>
                            ) : null}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </section>
            ) : null}

            {canBuy && summary.billing_enabled ? (
              <section>
                {offer ? (
                  <div className="mb-4 rounded-2xl border border-emerald-200 bg-emerald-50 p-4">
                    <h2 className="font-bold text-emerald-900">{t.trialOfferTitle.replace("{{date}}", chargeDate)}</h2>
                    <p className="mt-1 text-sm text-emerald-900">
                      {t.trialOfferBody.replace("{{days}}", String(offer.days)).replace("{{date}}", chargeDate)}
                    </p>
                  </div>
                ) : null}
                <CouponField slug={restaurantSlug} t={t} onChange={setApplied} />
                <div className="mb-4 inline-flex rounded-xl border border-zinc-200 bg-white p-1 text-sm">
                  {(["month", "year"] as const).map((i) => (
                    <button
                      key={i}
                      type="button"
                      aria-pressed={interval === i}
                      onClick={() => setInterval_(i)}
                      className={`rounded-lg px-4 py-1.5 font-semibold ${interval === i ? "bg-zinc-900 text-white" : "text-zinc-600"}`}
                    >
                      {i === "month" ? t.monthly : t.yearly}
                      {i === "year" ? <span className="ms-2 text-xs font-medium text-emerald-600">{t.yearlyNote}</span> : null}
                    </button>
                  ))}
                </div>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                  {BILLING_PLANS.map((plan) => (
                    <div
                      key={plan}
                      className={`flex flex-col rounded-2xl border bg-white p-4 shadow-sm ${highlight === plan ? "border-emerald-500 ring-2 ring-emerald-200" : "border-zinc-200"}`}
                    >
                      <h2 className="text-lg font-bold text-zinc-900">{t.plan[plan].name}</h2>
                      <PlanFeatures features={t.plan[plan].features} />
                      {(() => {
                        const options = prices?.[plan]?.[interval];
                        const currency = pickCurrency(options, Intl.DateTimeFormat().resolvedOptions().timeZone);
                        if (!options || !currency) return <p className="mt-3 text-xs text-zinc-500">{t.priceAtCheckout}</p>;
                        const reduced = couponPrice(applied?.coupon ?? null, plan, interval, currency, options[currency]);
                        return (
                          <p className="mt-3 text-2xl font-bold text-zinc-900">
                            {reduced !== null ? (
                              <s className="me-2.5 ms-0.5 inline-block text-sm font-normal text-zinc-400">{formatPrice(options[currency], currency, locale)}</s>
                            ) : interval === "year" && yearlyOriginal(prices, plan, currency, options[currency], locale) ? (
                              <s className="me-2.5 ms-0.5 inline-block text-sm font-normal text-zinc-400">{yearlyOriginal(prices, plan, currency, options[currency], locale)}</s>
                            ) : null}
                            {formatPrice(reduced ?? options[currency], currency, locale)}
                            <span className="ms-1 text-sm font-medium text-zinc-500">
                              {interval === "month" ? t.perMonth : t.perYear}
                            </span>
                          </p>
                        );
                      })()}
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() =>
                          void go(plan, () =>
                            startCheckout(restaurantSlug, plan, interval, { trial: offer !== null, code: applied?.code }),
                          )
                        }
                        className="mt-3 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60"
                      >
                        {busy === plan ? t.redirecting : offer ? t.trialStart.replace("{{date}}", chargeDate) : t.choose}
                      </button>
                      {offer ? (
                        <button
                          type="button"
                          disabled={busy !== null}
                          onClick={() => void go(`${plan}-now`, () => startCheckout(restaurantSlug, plan, interval, { code: applied?.code }))}
                          className="mt-2 rounded-xl border border-zinc-300 px-4 py-2 text-sm font-semibold text-zinc-700 disabled:opacity-60"
                        >
                          {busy === `${plan}-now` ? t.redirecting : t.payNow}
                        </button>
                      ) : null}
                    </div>
                  ))}
                </div>
              </section>
            ) : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}
