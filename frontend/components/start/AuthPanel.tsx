"use client";

import { useState } from "react";
import { createClient } from "../../utils/supabase/client";
import { getAuthCallbackUrl, signInWithGoogle } from "../auth/googleSignIn";
import { START_TEXT, type StartText } from "../../lib/startI18n";
import type { StartLang } from "../../lib/startLang";
import Turnstile, { TURNSTILE_SITE_KEY } from "./Turnstile";

type Mode = "link" | "password";

const input =
  "w-full rounded-xl border border-zinc-300 px-3 py-2.5 text-sm outline-none ring-zinc-400 focus:ring-2";
const primary =
  "w-full rounded-xl bg-zinc-900 px-4 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-60";

function authMessage(err: { message?: string } | null, t: StartText): string {
  const m = (err?.message ?? "").toLowerCase();
  if (m.includes("invalid login")) return t.authInvalidLogin;
  if (m.includes("email not confirmed")) return t.authNotConfirmed;
  if (m.includes("rate limit") || m.includes("too many")) return t.authRateLimit;
  if (m.includes("captcha")) return t.authCaptcha;
  if (m.includes("token has expired") || m.includes("invalid")) return t.authBadCode;
  if (m.includes("at least")) return t.authShortPassword;
  return err?.message || t.genericError;
}

/** Sign-in / sign-up for owners: Google, email link + 6-digit code, or email + password. */
export default function AuthPanel({ nextPath, lang }: { nextPath: string; lang: StartLang }) {
  const t = START_TEXT[lang];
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
    if (err) setError(authMessage(err, t));
    else after?.();
  }

  const captchaOpts = captcha ? { captchaToken: captcha } : {};
  const blocked = busy || (needsCaptcha && !captcha);

  const google = async () => {
    setError(null);
    try {
      await signInWithGoogle(nextPath);
    } catch (e) {
      setError(authMessage(e as Error, t));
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
        <p className="text-sm text-zinc-700">
          {sent === "link" && t.sentLink}
          {sent === "signup" && t.sentSignup}
          {sent === "reset" && t.sentReset}
          <b dir="ltr">{email}</b>.
        </p>
        {sent === "link" && (
          <form onSubmit={verifyCode} className="space-y-3">
            <p className="text-xs text-zinc-500">{t.codeHelp}</p>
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
        {error && <p className="text-xs text-red-600">{error}</p>}
        <button type="button" onClick={() => { setSent(null); setError(null); }} className="text-xs text-zinc-500 underline">
          {t.back}
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <button type="button" onClick={() => void google()} className={primary}>
        {t.google}
      </button>
      <div className="flex items-center gap-3 text-xs text-zinc-400">
        <span className="h-px flex-1 bg-zinc-200" /> {t.orEmail} <span className="h-px flex-1 bg-zinc-200" />
      </div>

      <div className="grid grid-cols-2 gap-1 rounded-xl bg-zinc-100 p-1 text-xs font-medium">
        {(["link", "password"] as const).map((m) => (
          <button
            key={m}
            type="button"
            onClick={() => { setMode(m); setError(null); }}
            className={`rounded-lg py-2 ${mode === m ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-500"}`}
          >
            {m === "link" ? t.tabLink : t.tabPassword}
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
        {mode === "password" && (
          <div className="flex justify-between text-xs text-zinc-500">
            <button type="button" onClick={() => { setIsSignup(!isSignup); setError(null); }} className="underline">
              {isSignup ? t.haveAccount : t.newAccount}
            </button>
            {!isSignup && (
              <button type="button" onClick={forgot} className="underline">
                {t.forgot}
              </button>
            )}
          </div>
        )}
      </form>
      {error && <p className="text-center text-xs text-red-600">{error}</p>}
    </div>
  );
}
