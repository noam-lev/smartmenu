"use client";

import { useCallback, useEffect, useState } from "react";
import { BillingError, checkCoupon, type Coupon } from "../../../lib/billingApi";
import type { billingMessages } from "../../../lib/billingI18n";
import { clearCoupon, storedCoupon } from "../../../lib/coupon";

type Props = {
  slug: string;
  t: ReturnType<typeof billingMessages>;
  /** The checked code and what it gives, or null when there is none to send to checkout. */
  onChange: (applied: { code: string; coupon: Coupon } | null) => void;
};

/** Coupon box: checks the code and says what it gives before the owner goes to pay. */
export default function CouponField({ slug, t, onChange }: Props) {
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const check = useCallback(
    async (value: string) => {
      setBusy(true);
      setMessage(null);
      onChange(null);
      try {
        const coupon = await checkCoupon(slug, value);
        if (!coupon.valid) {
          clearCoupon();
          setMessage({ ok: false, text: t.couponInvalid });
          return;
        }
        onChange({ code: value, coupon });
        const text =
          coupon.duration === "forever"
            ? t.couponForever
            : coupon.duration === "repeating"
              ? t.couponMonths.replace("{{months}}", String(coupon.duration_in_months ?? ""))
              : t.couponOnce;
        setMessage({ ok: true, text });
      } catch (e) {
        const tooMany = e instanceof BillingError && e.status === 429;
        setMessage({ ok: false, text: tooMany ? t.couponTooMany : t.couponUnchecked });
      } finally {
        setBusy(false);
      }
    },
    [slug, t, onChange],
  );

  // A code from a ?code= link is filled in and checked right away.
  useEffect(() => {
    const stored = storedCoupon();
    if (!stored) return;
    const timer = window.setTimeout(() => {
      setCode(stored);
      void check(stored);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [check]);

  return (
    <form
      className="mb-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (code.trim()) void check(code.trim());
      }}
    >
      <label className="block text-sm font-semibold text-zinc-700" htmlFor="coupon">
        {t.couponLabel}
      </label>
      <div className="mt-1 flex gap-2">
        <input
          id="coupon"
          dir="ltr"
          value={code}
          maxLength={64}
          onChange={(e) => {
            setCode(e.target.value);
            setMessage(null);
            onChange(null);
          }}
          className="w-48 rounded-xl border border-zinc-300 bg-white px-3 py-2 text-sm"
        />
        <button
          type="submit"
          disabled={busy || !code.trim()}
          className="rounded-xl border border-zinc-300 px-4 py-2 text-sm font-semibold text-zinc-700 disabled:opacity-60"
        >
          {t.couponCheck}
        </button>
      </div>
      {message ? (
        <p role="status" className={`mt-1 text-sm ${message.ok ? "text-emerald-700" : "text-red-600"}`}>
          {message.text}
        </p>
      ) : null}
    </form>
  );
}
