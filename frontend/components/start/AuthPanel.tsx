"use client";

import { useRef, useState } from "react";
import { createClient } from "../../utils/supabase/client";
import { getAuthCallbackUrl, signInWithGoogle } from "../auth/googleSignIn";
import { track } from "../../lib/posthogClient";
import { START_TEXT, type StartText } from "../../lib/startI18n";
import type { StartLang } from "../../lib/startLang";
import Turnstile, { TURNSTILE_SITE_KEY } from "./Turnstile";

type Mode = "link" | "password";

const input =
  "w-full rounded-xl border border-[#BCAAA4] px-3 py-2.5 text-sm outline-none ring-fresh-green focus:ring-2";
const primary =
  "w-full rounded-xl bg-fresh-green hover:bg-[#256628] px-4 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-60";

function authMessage(err: { message?: string } | null, t: StartText): string {
  const m = (err?.message ?? "").toLowerCase();
  if (m.includes("signups not allowed")) return t.noStaffAccount;
  if (m.includes("invalid login")) return t.authInvalidLogin;
  if (m.includes("email not confirmed")) return t.authNotConfirmed;
  if (m.includes("rate limit") || m.includes("too many")) return t.authRateLimit;
  if (m.includes("captcha")) return t.authCaptcha;
  if (m.includes("token has expired") || m.includes("invalid")) return t.authBadCode;
  if (m.includes("at least")) return t.authShortPassword;
  return err?.message || t.genericError;
}

/** Sign-in / sign-up for owners: Google, email link + 6-digit code, or email + password. */
export type AuthIntent = "signup" | "login";

export default function AuthPanel({
  nextPath,
  lang,
  intent,
  onIntentChange,
  staff = false,
  initialEmail = "",
}: {
  nextPath: string;
  lang: StartLang;
  intent: AuthIntent;
  onIntentChange: (intent: AuthIntent) => void;
  /** A waiter signing in to an account the owner already opened: no sign-up. */
  staff?: boolean;
  initialEmail?: string;
}) {
  const t = START_TEXT[lang];
  const supabase = createClient();
  const [mode, setMode] = useState<Mode>("link");
  const [email, setEmail] = useState(initialEmail);
  const [password, setPassword] = useState("");
  const isSignup = intent === "signup";
  const [notice, setNotice] = useState<string | null>(null);
  const [sent, setSent] = useState<"link" | "signup" | "reset" | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [googleBusy, setGoogleBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [captcha, setCaptcha] = useState<string | null>(null);
  const [captchaReset, setCaptchaReset] = useState(0);

  const navigating = useRef(false);
  const needsCaptcha = Boolean(TURNSTILE_SITE_KEY);
  const redirectTo = getAuthCallbackUrl(nextPath);

  async function run(fn: () => Promise<{ error: { message?: string } | null }>, after?: () => void) {
    setError(null);
    setBusy(true);
    const { error: err } = await fn();
    // Keep the spinner up when a successful sign-in is about to navigate away.
    if (err || !navigating.current) setBusy(false);
    if (needsCaptcha) setCaptchaReset((n) => n + 1);
    if (err?.message === "account_exists") setError(null);
    else if (err) setError(authMessage(err, t));
    else after?.();
  }

  const captchaOpts = captcha ? { captchaToken: captcha } : {};
  const blocked = busy || googleBusy || (needsCaptcha && !captcha);

  const google = async () => {
    setError(null);
    setGoogleBusy(true);
    if (isSignup) track("signup_started", { method: "google" });
    try {
      // On success the browser navigates to Google; keep the spinner until then.
      await signInWithGoogle(nextPath);
    } catch (e) {
      setError(authMessage(e as Error, t));
      setGoogleBusy(false);
    }
  };

  const sendLink = (e: React.FormEvent) => {
    e.preventDefault();
    void run(
      () => supabase.auth.signInWithOtp({ email, options: { emailRedirectTo: redirectTo, shouldCreateUser: !staff, ...captchaOpts } }),
      () => {
        setSent("link");
        if (isSignup && !staff) track("signup_started", { method: "email_code" });
      },
    );
  };

  const verifyCode = (e: React.FormEvent) => {
    e.preventDefault();
    void run(
      async () => {
        const { error: err } = await supabase.auth.verifyOtp({ email, token: code.trim(), type: "email" });
        if (!err) {
          if (isSignup && !staff) track("signup_email_verified");
          navigating.current = true;
          window.location.assign(nextPath);
        }
        return { error: err };
      },
    );
  };

  const passwordSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (isSignup) {
      void run(
        async () => {
          const { data, error: err } = await supabase.auth.signUp({
            email,
            password,
            options: { emailRedirectTo: redirectTo, ...captchaOpts },
          });
          // Supabase hides existing accounts: a user with no identities means the email is taken.
          if (!err && data.user && (data.user.identities?.length ?? 1) === 0) {
            onIntentChange("login");
            setMode("password");
            setNotice(t.accountExists);
            return { error: { message: "account_exists" } };
          }
          return { error: err };
        },
        () => {
          setSent("signup");
          track("signup_started", { method: "password" });
        },
      );
    } else {
      void run(
        async () => {
          const { error: err } = await supabase.auth.signInWithPassword({ email, password, options: captchaOpts });
          if (!err) {
            navigating.current = true;
            window.location.assign(nextPath);
          }
          return { error: err };
        },
      );
    }
  };

  const forgot = () => {
    if (!email) return setError(t.enterEmailFirst);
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
        <p className="text-sm text-warm-brown">
          {sent === "link" && t.sentLink}
          {sent === "signup" && t.sentSignup}
          {sent === "reset" && t.sentReset}
          <b dir="ltr">{email}</b>.
        </p>
        {sent === "link" && (
          <form onSubmit={verifyCode} className="space-y-3">
            <p className="text-xs text-[#795548]">{t.codeHelp}</p>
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
              {busy ? t.checking : t.signInWithCode}
            </button>
          </form>
        )}
        {error && <p className="text-xs text-terracotta">{error}</p>}
        <button type="button" onClick={() => { setSent(null); setError(null); }} className="text-xs text-[#795548] underline">
          {t.back}
        </button>
      </div>
    );
  }

  const switchIntent = (next: AuthIntent) => {
    onIntentChange(next);
    setError(null);
    setNotice(null);
  };

  return (
    <div className="space-y-4">
      {staff ? null : (
        <div role="tablist" aria-label={t.authTitle} className="grid grid-cols-2 gap-1 rounded-xl bg-ticket p-1 text-sm font-semibold">
          {(["signup", "login"] as const).map((i) => (
            <button
              key={i}
              type="button"
              role="tab"
              aria-selected={intent === i}
              onClick={() => switchIntent(i)}
              className={`rounded-lg py-2 ${intent === i ? "bg-parchment text-espresso shadow-sm" : "text-[#795548]"}`}
            >
              {i === "signup" ? t.tabCreate : t.tabLogin}
            </button>
          ))}
        </div>
      )}
      {notice && <p role="status" className="rounded-xl bg-ticket/60 px-3 py-2 text-center text-xs text-espresso">{notice}</p>}
      <button
        type="button"
        onClick={() => void google()}
        disabled={googleBusy || busy}
        aria-busy={googleBusy}
        className={`${primary} inline-flex items-center justify-center gap-2`}
      >
        {googleBusy && (
          <span
            aria-hidden
            className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white"
          />
        )}
        {googleBusy ? t.oneMoment : t.google}
      </button>
      <div className="flex items-center gap-3 text-xs text-[#8D6E63]">
        <span className="h-px flex-1 bg-ticket-rule" /> {t.orEmail} <span className="h-px flex-1 bg-ticket-rule" />
      </div>

      <form onSubmit={mode === "link" ? sendLink : passwordSubmit} className="space-y-3">
        <input
          type="email"
          required
          dir="ltr"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder={t.emailPlaceholder}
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
            placeholder={t.passwordPlaceholder}
            className={input}
          />
        )}
        <Turnstile onToken={setCaptcha} resetKey={captchaReset} />
        <button type="submit" disabled={blocked} className={primary}>
          {busy ? t.oneMoment : mode === "link" ? t.sendLink : isSignup ? t.createAccount : t.signIn}
        </button>
        <div className="flex flex-wrap justify-between gap-2 text-xs text-[#795548]">
          <button type="button" onClick={() => { setMode(mode === "link" ? "password" : "link"); setError(null); }} className="underline">
            {mode === "link" ? t.usePasswordInstead : t.useLinkInstead}
          </button>
          {mode === "password" && !isSignup && (
            <button type="button" onClick={forgot} className="underline">
              {t.forgot}
            </button>
          )}
        </div>
      </form>
      {error && <p className="text-center text-xs text-terracotta">{error}</p>}
      {mode === "link" && !staff && (
        <p className="text-center text-xs text-[#795548]">{isSignup ? t.newHereNote : t.loginNoAccountNote}</p>
      )}
      {!staff && !isSignup && error === t.authInvalidLogin && (
        <p className="text-center text-xs text-[#795548]">
          {t.noAccountYet}{" "}
          <button type="button" onClick={() => switchIntent("signup")} className="font-semibold underline">{t.switchToCreate}</button>
        </p>
      )}
    </div>
  );
}
