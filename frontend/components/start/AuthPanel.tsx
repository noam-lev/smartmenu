"use client";

import { useState } from "react";
import { createClient } from "../../utils/supabase/client";
import { getAuthCallbackUrl, signInWithGoogle } from "../auth/googleSignIn";
import Turnstile, { TURNSTILE_SITE_KEY } from "./Turnstile";

type Mode = "link" | "password";

const input =
  "w-full rounded-xl border border-zinc-300 px-3 py-2.5 text-sm outline-none ring-zinc-400 focus:ring-2";
const primary =
  "w-full rounded-xl bg-zinc-900 px-4 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-60";

function authMessage(err: { message?: string } | null): string {
  const m = (err?.message ?? "").toLowerCase();
  if (m.includes("invalid login")) return "אימייל או סיסמה שגויים.";
  if (m.includes("email not confirmed")) return "יש לאשר את האימייל קודם, בדקו את תיבת הדואר.";
  if (m.includes("rate limit") || m.includes("too many")) return "יותר מדי ניסיונות, נסו שוב בעוד כמה דקות.";
  if (m.includes("captcha")) return "האימות נכשל, נסו שוב.";
  if (m.includes("token has expired") || m.includes("invalid")) return "הקוד שגוי או שפג תוקפו.";
  if (m.includes("at least")) return "הסיסמה קצרה מדי (לפחות 8 תווים).";
  return err?.message || "משהו השתבש, נסו שוב.";
}

/** Sign-in / sign-up for owners: Google, email link + 6-digit code, or email + password. */
export default function AuthPanel({ nextPath }: { nextPath: string }) {
  const supabase = createClient();
  const [mode, setMode] = useState<Mode>("link");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [isSignup, setIsSignup] = useState(false);
  const [sent, setSent] = useState<"link" | "signup" | "reset" | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [captcha, setCaptcha] = useState<string | null>(null);
  const [captchaReset, setCaptchaReset] = useState(0);

  const needsCaptcha = Boolean(TURNSTILE_SITE_KEY);
  const redirectTo = getAuthCallbackUrl(nextPath);

  async function run(fn: () => Promise<{ error: { message?: string } | null }>, after?: () => void) {
    setError(null);
    setBusy(true);
    const { error: err } = await fn();
    setBusy(false);
    if (needsCaptcha) setCaptchaReset((n) => n + 1);
    if (err) setError(authMessage(err));
    else after?.();
  }

  const captchaOpts = captcha ? { captchaToken: captcha } : {};
  const blocked = busy || (needsCaptcha && !captcha);

  const google = async () => {
    setError(null);
    try {
      await signInWithGoogle(nextPath);
    } catch (e) {
      setError(authMessage(e as Error));
    }
  };

  const sendLink = (e: React.FormEvent) => {
    e.preventDefault();
    void run(
      () => supabase.auth.signInWithOtp({ email, options: { emailRedirectTo: redirectTo, ...captchaOpts } }),
      () => setSent("link"),
    );
  };

  const verifyCode = (e: React.FormEvent) => {
    e.preventDefault();
    void run(
      async () => {
        const { error: err } = await supabase.auth.verifyOtp({ email, token: code.trim(), type: "email" });
        if (!err) window.location.assign(nextPath);
        return { error: err };
      },
    );
  };

  const passwordSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (isSignup) {
      void run(
        () => supabase.auth.signUp({ email, password, options: { emailRedirectTo: redirectTo, ...captchaOpts } }),
        () => setSent("signup"),
      );
    } else {
      void run(
        async () => {
          const { error: err } = await supabase.auth.signInWithPassword({ email, password, options: captchaOpts });
          if (!err) window.location.assign(nextPath);
          return { error: err };
        },
      );
    }
  };

  const forgot = () => {
    if (!email) return setError("הכניסו את האימייל קודם.");
    void run(
      () =>
        supabase.auth.resetPasswordForEmail(email, {
          redirectTo: getAuthCallbackUrl("/auth/reset"),
          ...captchaOpts,
        }),
      () => setSent("reset"),
    );
  };

  if (sent) {
    return (
      <div className="space-y-4 text-center">
        <p className="text-sm text-zinc-700">
          {sent === "link" && "שלחנו קישור כניסה וקוד בן 6 ספרות אל "}
          {sent === "signup" && "שלחנו קישור לאישור החשבון אל "}
          {sent === "reset" && "שלחנו קישור לאיפוס סיסמה אל "}
          <b dir="ltr">{email}</b>.
        </p>
        {sent === "link" && (
          <form onSubmit={verifyCode} className="space-y-3">
            <p className="text-xs text-zinc-500">הקישור עובד רק באותו דפדפן. אם הוא נפתח במקום אחר, הקלידו את הקוד:</p>
            <input
              dir="ltr"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
              placeholder="123456"
              className={`${input} text-center tracking-widest`}
            />
            <button type="submit" disabled={busy || code.length !== 6} className={primary}>
              {busy ? "בודק…" : "כניסה עם קוד"}
            </button>
          </form>
        )}
        {error && <p className="text-xs text-red-600">{error}</p>}
        <button type="button" onClick={() => { setSent(null); setError(null); }} className="text-xs text-zinc-500 underline">
          חזרה
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <button type="button" onClick={() => void google()} className={primary}>
        המשך עם Google
      </button>
      <div className="flex items-center gap-3 text-xs text-zinc-400">
        <span className="h-px flex-1 bg-zinc-200" /> או באימייל <span className="h-px flex-1 bg-zinc-200" />
      </div>

      <div className="grid grid-cols-2 gap-1 rounded-xl bg-zinc-100 p-1 text-xs font-medium">
        {(["link", "password"] as const).map((m) => (
          <button
            key={m}
            type="button"
            onClick={() => { setMode(m); setError(null); }}
            className={`rounded-lg py-2 ${mode === m ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-500"}`}
          >
            {m === "link" ? "קישור וקוד במייל" : "אימייל וסיסמה"}
          </button>
        ))}
      </div>

      <form onSubmit={mode === "link" ? sendLink : passwordSubmit} className="space-y-3">
        <input
          type="email"
          required
          dir="ltr"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="you@restaurant.com"
          className={input}
        />
        {mode === "password" && (
          <input
            type="password"
            required
            minLength={8}
            dir="ltr"
            autoComplete={isSignup ? "new-password" : "current-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="סיסמה (לפחות 8 תווים)"
            className={input}
          />
        )}
        <Turnstile onToken={setCaptcha} resetKey={captchaReset} />
        <button type="submit" disabled={blocked} className={primary}>
          {busy ? "רגע…" : mode === "link" ? "שלחו לי קישור" : isSignup ? "יצירת חשבון" : "כניסה"}
        </button>
        {mode === "password" && (
          <div className="flex justify-between text-xs text-zinc-500">
            <button type="button" onClick={() => { setIsSignup(!isSignup); setError(null); }} className="underline">
              {isSignup ? "כבר יש לי חשבון" : "חשבון חדש"}
            </button>
            {!isSignup && (
              <button type="button" onClick={forgot} className="underline">
                שכחתי סיסמה
              </button>
            )}
          </div>
        )}
      </form>
      {error && <p className="text-center text-xs text-red-600">{error}</p>}
    </div>
  );
}
