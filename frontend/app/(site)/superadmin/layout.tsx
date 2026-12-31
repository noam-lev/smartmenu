"use client";

import type { ReactNode } from "react";
import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Menu, X } from "lucide-react";
import { createClient } from "../../../utils/supabase/client";
import { pingSuperadmin } from "../../../lib/superadminApi";
import LoginButton from "../../../components/auth/LoginButton";
import { TotpChallenge, TotpEnroll } from "../../../components/superadmin/Mfa";
import {
  SuperadminLangProvider,
  useSuperadminLang,
} from "../../../context/SuperadminLangContext";
import type { SuperadminLang } from "../../../lib/superadminI18n";

const NAV_ITEMS = [
  { href: "/superadmin", labelKey: "nav.dashboard", end: true },
  { href: "/superadmin/business", labelKey: "nav.business", end: false },
  { href: "/superadmin/restaurants", labelKey: "nav.restaurants", end: false },
  { href: "/superadmin/coupons", labelKey: "nav.coupons", end: false },
  { href: "/superadmin/onboarding", labelKey: "nav.onboarding", end: false },
  { href: "/superadmin/security", labelKey: "nav.security", end: false },
] as const;

function navLinkClass(active: boolean) {
  return `block rounded-lg px-3 py-2.5 text-sm font-medium transition sm:py-2 ${
    active ? "bg-zinc-800 text-white" : "text-zinc-300 hover:bg-zinc-800/80 hover:text-white"
  }`;
}

function isNavActive(pathname: string, href: string, end: boolean) {
  if (end) {
    return pathname === href;
  }
  return pathname === href || pathname.startsWith(`${href}/`);
}

function LanguageSwitch({ className = "" }: { className?: string }) {
  const { lang, setLang, t } = useSuperadminLang();
  const options: { value: SuperadminLang; label: string }[] = [
    { value: "he", label: "עברית" },
    { value: "en", label: "English" },
  ];
  return (
    <div
      role="group"
      aria-label={t("lang.label")}
      dir="ltr"
      className={`flex gap-1 rounded-lg border border-zinc-700 p-0.5 ${className}`}
    >
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          onClick={() => setLang(o.value)}
          aria-pressed={lang === o.value}
          className={`flex-1 rounded-md px-2 py-1.5 text-xs font-medium transition ${
            lang === o.value ? "bg-white text-zinc-900" : "text-zinc-300 hover:bg-zinc-800"
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

function NavLinks({
  pathname,
  onLinkClick,
}: {
  pathname: string;
  onLinkClick?: () => void;
}) {
  const { t } = useSuperadminLang();
  return (
    <nav className="flex flex-col gap-1 p-3">
      {NAV_ITEMS.map((item) => (
        <Link
          key={item.href}
          href={item.href}
          onClick={onLinkClick}
          className={navLinkClass(isNavActive(pathname, item.href, item.end))}
        >
          {t(item.labelKey)}
        </Link>
      ))}
    </nav>
  );
}

type AuthState = "loading" | "unauthenticated" | "forbidden" | "authed" | "mfaCode" | "mfaSetup";

export default function SuperadminLayout({ children }: { children: ReactNode }) {
  return (
    <SuperadminLangProvider>
      <SuperadminShell>{children}</SuperadminShell>
    </SuperadminLangProvider>
  );
}

function SuperadminShell({ children }: { children: ReactNode }) {
  const { t, dir } = useSuperadminLang();
  const pathname = usePathname();
  const [authState, setAuthState] = useState<AuthState>("loading");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [mfaDone, setMfaDone] = useState(0);

  useEffect(() => {
    const supabase = createClient();
    let cancelled = false;

    async function check() {
      const {
        data: { user },
      } = await supabase.auth.getUser();
      if (cancelled) return;

      if (!user) {
        setAuthState("unauthenticated");
        return;
      }

      const { data: level } = await supabase.auth.mfa.getAuthenticatorAssuranceLevel();
      if (cancelled) return;
      if (level?.nextLevel === "aal2" && level.currentLevel !== "aal2") {
        setAuthState("mfaCode");
        return;
      }

      const answer = await pingSuperadmin();
      if (cancelled) return;
      setAuthState(answer === "ok" ? "authed" : answer === "mfa_required" ? "mfaSetup" : "forbidden");
    }

    void check();

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((_event, session) => {
      if (!session?.user) {
        setAuthState("unauthenticated");
      } else {
        // Deferred: calling Supabase from inside this callback can deadlock its client.
        setTimeout(() => void check(), 0);
      }
    });

    return () => {
      cancelled = true;
      subscription.unsubscribe();
    };
  }, [mfaDone]);

  useEffect(() => {
    setMobileNavOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!mobileNavOpen) {
      return;
    }
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setMobileNavOpen(false);
      }
    };
    document.addEventListener("keydown", onKeyDown);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = prevOverflow;
    };
  }, [mobileNavOpen]);

  const handleLogout = async () => {
    const supabase = createClient();
    await supabase.auth.signOut();
    setAuthState("unauthenticated");
  };

  if (authState === "loading") {
    return (
      <div dir={dir} className="flex min-h-[100dvh] items-center justify-center bg-zinc-950 text-zinc-400">
        <p className="text-sm">{t("shell.loading")}</p>
      </div>
    );
  }

  if (authState === "unauthenticated") {
    return (
      <div dir={dir} className="flex min-h-[100dvh] flex-col items-center justify-center bg-zinc-950 px-4 pb-[max(1rem,env(safe-area-inset-bottom))] pt-[max(1rem,env(safe-area-inset-top))]">
        <div className="w-full max-w-sm rounded-2xl border border-zinc-800 bg-zinc-900 p-6 shadow-xl">
          <h1 className="text-center text-lg font-semibold text-white">{t("shell.superadmin")}</h1>
          <p className="mt-1 text-center text-xs text-zinc-500">
            {t("shell.signInHint")}
          </p>
          <div className="mt-6 flex justify-center">
            <LoginButton nextPath="/superadmin" />
          </div>
          <LanguageSwitch className="mt-5" />
        </div>
      </div>
    );
  }

  if (authState === "mfaCode" || authState === "mfaSetup") {
    const Step = authState === "mfaCode" ? TotpChallenge : TotpEnroll;
    return (
      <div dir={dir} className="flex min-h-[100dvh] flex-col items-center justify-center bg-zinc-950 px-4 py-6">
        <div className="w-full max-w-sm rounded-2xl bg-white p-6 text-center shadow-xl">
          <h1 className="mb-3 text-lg font-semibold text-zinc-900">{t("mfa.title")}</h1>
          <Step onVerified={() => setMfaDone((n) => n + 1)} />
          <button type="button" onClick={() => void handleLogout()} className="mt-4 text-sm text-zinc-500 underline">
            {t("shell.signOut")}
          </button>
        </div>
      </div>
    );
  }

  if (authState === "forbidden") {
    return (
      <div dir={dir} className="flex min-h-[100dvh] flex-col items-center justify-center bg-zinc-950 px-4 pb-[max(1rem,env(safe-area-inset-bottom))] pt-[max(1rem,env(safe-area-inset-top))]">
        <div className="w-full max-w-sm rounded-2xl border border-zinc-800 bg-zinc-900 p-6 shadow-xl text-center">
          <h1 className="text-lg font-semibold text-white">{t("shell.accessDenied")}</h1>
          <p className="mt-2 text-sm text-zinc-400">
            {t("shell.noPrivileges")}
          </p>
          <button
            type="button"
            onClick={() => void handleLogout()}
            className="mt-5 min-h-11 w-full rounded-xl bg-white py-2.5 text-sm font-semibold text-zinc-900"
          >
            {t("shell.signOut")}
          </button>
        </div>
      </div>
    );
  }

  const currentItem = NAV_ITEMS.find((i) => isNavActive(pathname, i.href, i.end));
  const currentSectionLabel = currentItem ? t(currentItem.labelKey) : t("shell.controlCenter");

  return (
    <div dir={dir} className="flex min-h-[100dvh] flex-col bg-zinc-100 text-zinc-900 md:flex-row">
      {/* Mobile top bar */}
      <header className="sticky top-0 z-30 flex min-h-14 shrink-0 items-center gap-3 border-b border-zinc-200 bg-white px-3 pt-[max(0.5rem,env(safe-area-inset-top))] pb-2 shadow-sm md:hidden">
        <button
          type="button"
          onClick={() => setMobileNavOpen(true)}
          className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-zinc-200 bg-zinc-50 text-zinc-900 active:bg-zinc-100"
          aria-expanded={mobileNavOpen}
          aria-controls="superadmin-mobile-nav"
          aria-label={t("shell.openMenu")}
        >
          <Menu className="h-5 w-5" aria-hidden />
        </button>
        <div className="min-w-0 flex-1 py-1">
          <p className="truncate text-xs font-semibold uppercase tracking-wide text-zinc-500">{t("shell.superadmin")}</p>
          <p className="truncate text-sm font-bold text-zinc-900">{currentSectionLabel}</p>
        </div>
      </header>

      {/* Mobile drawer + backdrop */}
      <div
        className={`fixed inset-0 z-40 bg-black/50 transition-opacity duration-200 md:hidden ${
          mobileNavOpen ? "opacity-100" : "pointer-events-none opacity-0"
        }`}
        aria-hidden={!mobileNavOpen}
        onClick={() => setMobileNavOpen(false)}
      />

      <aside
        id="superadmin-mobile-nav"
        className={`fixed inset-y-0 start-0 z-50 flex w-[min(20rem,calc(100vw-2.5rem))] max-w-[20rem] flex-col border-e border-zinc-800 bg-zinc-950 text-zinc-100 shadow-2xl transition-transform duration-200 ease-out md:hidden ${
          mobileNavOpen ? "translate-x-0" : "-translate-x-full rtl:translate-x-full pointer-events-none"
        }`}
        aria-hidden={!mobileNavOpen}
      >
        <div className="flex items-center justify-between border-b border-zinc-800 px-4 py-3 pt-[max(0.75rem,env(safe-area-inset-top))]">
          <div className="min-w-0">
            <p className="text-xs font-semibold uppercase tracking-wide text-zinc-500">{t("shell.superadmin")}</p>
            <p className="truncate text-sm font-bold text-white">{t("shell.menu")}</p>
          </div>
          <button
            type="button"
            onClick={() => setMobileNavOpen(false)}
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-zinc-400 hover:bg-zinc-800 hover:text-white"
            aria-label={t("shell.closeMenu")}
          >
            <X className="h-5 w-5" aria-hidden />
          </button>
        </div>
        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
          <NavLinks pathname={pathname} onLinkClick={() => setMobileNavOpen(false)} />
        </div>
        <div className="space-y-2 border-t border-zinc-800 p-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
          <LanguageSwitch />
          <button
            type="button"
            onClick={() => {
              setMobileNavOpen(false);
              void handleLogout();
            }}
            className="min-h-11 w-full rounded-lg border border-zinc-700 px-3 py-2.5 text-sm font-medium text-zinc-200 hover:bg-zinc-900 sm:min-h-0 sm:py-2"
          >
            {t("shell.logout")}
          </button>
        </div>
      </aside>

      {/* Desktop sidebar */}
      <aside className="hidden w-56 shrink-0 flex-col border-e border-zinc-800 bg-zinc-950 text-zinc-100 md:flex">
        <div className="border-b border-zinc-800 px-4 py-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-zinc-500">{t("shell.superadmin")}</p>
          <p className="text-sm font-bold text-white">{t("shell.controlCenter")}</p>
        </div>
        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
          <NavLinks pathname={pathname} />
        </div>
        <div className="space-y-2 border-t border-zinc-800 p-3">
          <LanguageSwitch />
          <button
            type="button"
            onClick={() => {
              void handleLogout();
            }}
            className="w-full rounded-lg border border-zinc-700 px-3 py-2 text-sm font-medium text-zinc-200 hover:bg-zinc-900"
          >
            {t("shell.logout")}
          </button>
        </div>
      </aside>

      {/* Main: full width on mobile */}
      <div className="min-h-0 min-w-0 flex-1 overflow-x-hidden pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        {children}
      </div>
    </div>
  );
}
