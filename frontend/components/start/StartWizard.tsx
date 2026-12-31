"use client";

import { getBilling } from "../../lib/billingApi";
import { billingMessages, formatBillingDate } from "../../lib/billingI18n";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { useAuthUser } from "../../hooks/useAuthUser";
import { START_TEXT } from "../../lib/startI18n";
import { setStartLang, useStartLang } from "../../lib/startLang";
import { compressImageForUpload, compressImagesForUpload } from "../../lib/compressImage";
import { utmParams, withUtm } from "../../lib/analytics";
import { track } from "../../lib/posthogClient";
import BannerPicker from "./BannerPicker";
import ChefLoader from "./ChefLoader";
import { isImageFile, isPdfFile } from "../../lib/menuFileUtils";
import {
  OnboardingError,
  checkSlug,
  createDraft,
  deleteDraft,
  errorMessage,
  getDraft,
  listDrafts,
  type DraftSummary,
  uploadDraftMedia,
  getStatus,
  patchDraft,
  publishDraft,
  slugFromName,
  startParse,
  translateDraft,
  uploadDraftImages,
  type Draft,
  type DraftMenu,
  menuLanguages,
  type OnboardingStatus,
  type PublishResult,
} from "../../lib/onboardingApi";
import { LOCALE_CODES, localeNativeName } from "../../lib/locales";
import type { Locale } from "../../types/menu";
import OrderingStyleQuestion from "./OrderingStyleQuestion";
import { applyChoice, recallChoice, rememberChoice, type OrderingChoice } from "../../lib/orderingStyles";
import { CURRENCY_CODES, currencyLabel, currencySymbol, suggestCurrency } from "../../lib/currencies";
import DraftMenuEditor from "../DraftMenuEditor";
import AuthPanel, { type AuthIntent } from "./AuthPanel";
import DeleteDraft from "./DeleteDraft";

const MAX_FILES = 7;
const noSubscribe = () => () => {};
const card = "rounded-2xl border border-ticket-rule bg-parchment p-4 shadow-sm sm:p-6";
const input = "w-full rounded-xl border border-[#BCAAA4] px-3 py-2.5 text-sm outline-none ring-fresh-green focus:ring-2";
const primary = "rounded-xl bg-fresh-green hover:bg-[#256628] px-6 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-60";
const secondary = "rounded-xl border border-[#BCAAA4] px-5 py-2.5 text-sm font-medium text-warm-brown hover:bg-ticket/60";


function stepFor(d: Draft | null): number {
  if (!d) return 0;
  switch (d.status) {
    // A draft that adds a menu to an existing restaurant has no details to fill in.
    case "details": return 1;
    case "uploaded": return 2;
    case "parsing": return 2;
    case "failed": return 2;
    case "parsed": return 3;
    case "published": return 4;
  }
}

export default function StartWizard({ draftId, initialIntent = "signup" }: { draftId?: string; initialIntent?: AuthIntent }) {
  const { userId, isLoading } = useAuthUser();
  const lang = useStartLang();
  const t = START_TEXT[lang];
  const rtl = lang === "he";
  const [status, setStatus] = useState<OnboardingStatus | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [loaded, setLoaded] = useState(!draftId);
  const [published, setPublished] = useState<PublishResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [intent, setIntent] = useState<AuthIntent>(initialIntent);
  const [openDrafts, setOpenDrafts] = useState<DraftSummary[]>([]);

  // details
  const [name, setName] = useState("");
  const [slugOverride, setSlugOverride] = useState<string | null>(null);
  const [slugEditing, setSlugEditing] = useState(false);
  const [slugHint, setSlugHint] = useState<string | null>(null);
  const [fallbackSlug] = useState(() => `menu-${Math.random().toString(36).slice(2, 6)}`);
  const [localeChoice, setLocaleChoice] = useState<Locale | null>(null);
  const [currencyChoice, setCurrencyChoice] = useState<string | null>(null);
  // Defaults follow the visitor's language until they choose otherwise.
  const locale: Locale = localeChoice ?? lang;
  const currency =
    currencyChoice ??
    (typeof navigator === "undefined"
      ? "USD"
      : suggestCurrency(navigator.languages ?? [navigator.language], Intl.DateTimeFormat().resolvedOptions().timeZone));
  const slug = slugOverride ?? (slugFromName(name) || fallbackSlug);
  const [extraLocale, setExtraLocale] = useState<Locale | "">("");
  const [terms, setTerms] = useState(false);
  const [termsShake, setTermsShake] = useState(0);
  const [termsMissing, setTermsMissing] = useState(false);
  const [ordering, setOrdering] = useState<OrderingChoice | null>(null);
  const [orderingResult, setOrderingResult] = useState<"on" | "failed" | null>(null);
  // photos
  const [files, setFiles] = useState<File[]>([]);

  // The landing page passes ?plan=starter|pro|enterprise; keep it for the payments stage.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const plan = params.get("plan");
    if (plan && ["starter", "pro", "enterprise"].includes(plan)) localStorage.setItem("tafrito_plan", plan);
    const interval = params.get("interval");
    if (interval === "month" || interval === "year") localStorage.setItem("tafrito_interval", interval);
  }, []);

  const [chosenPlan, setChosenPlan] = useState(false);
  useEffect(() => setChosenPlan(Boolean(localStorage.getItem("tafrito_plan"))), []);
  // After publishing: offer the longer trial to whoever may still take it.
  const [trialDate, setTrialDate] = useState<string | null>(null);
  const publishedSlug = published?.restaurant_slug;
  useEffect(() => {
    if (!publishedSlug) return;
    let cancelled = false;
    void getBilling(publishedSlug)
      .then((s) => {
        if (!cancelled) setTrialDate(s.card_trial_offer?.first_charge_at ?? null);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [publishedSlug]);
  const addMode = Boolean(draft?.target_restaurant_id);
  // Signing in leaves the page, so the campaign parameters ride along in the return address.
  const search = useSyncExternalStore(noSubscribe, () => window.location.search, () => "");
  const nextPath = withUtm(draftId ? `/start/${draftId}` : "/start", search);
  // Lets the owner walk back and forth; the draft keeps everything entered so far.
  const [nav, setNav] = useState<{ step: number; status: string | undefined } | null>(null);
  // A real status change (scan started, finished, failed) takes over from manual navigation.
  const view = nav && nav.status === draft?.status ? nav.step : null;
  const setView = (n: number) => setNav({ step: n, status: draft?.status });
  const step = published ? 4 : view ?? stepFor(draft);
  const backArrow = rtl ? "→" : "←";
  const forwardArrow = rtl ? "←" : "→";
  const hasMenu = Boolean(draft?.parsed_menu) && draft?.status === "parsed";

  const atRestaurantLimit = Boolean(status && !status.can_create && !draft);
  useEffect(() => {
    if (atRestaurantLimit) track("limit_hit", { limit: "restaurant_limit" });
  }, [atRestaurantLimit]);

  const signedIn = Boolean(userId);
  useEffect(() => {
    if (!signedIn || !loaded) return;
    track("wizard_step_viewed", { step: ["details", "upload", "scan", "review", "published"][step] ?? String(step) });
  }, [signedIn, loaded, step]);

  const applyDraft = useCallback((d: Draft) => {
    setDraft(d);
    setName(d.restaurant_name);
    setSlugOverride(d.slug);
    setLocaleChoice(d.default_locale);
    setCurrencyChoice(d.currency);
    setOrdering(recallChoice(d.id));
  }, []);

  // Load status (and the draft when resuming) once signed in.
  useEffect(() => {
    if (!userId) return;
    let cancelled = false;
    void (async () => {
      try {
        const [s, d] = await Promise.all([getStatus(), draftId ? getDraft(draftId) : Promise.resolve(null)]);
        if (cancelled) return;
        setStatus(s);
        if (d) applyDraft(d);
      } catch (e) {
        if (!cancelled) setError(e instanceof OnboardingError && e.reason === "draft_not_found" ? t.draftNotFound : errorMessage(e, lang));
      } finally {
        if (!cancelled) setLoaded(true);
      }
    })();
    return () => { cancelled = true; };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userId, draftId, applyDraft]);

  // Offer to resume unfinished sign-ups when starting a fresh one.
  useEffect(() => {
    if (!userId || draftId) return;
    let cancelled = false;
    listDrafts().then((d) => { if (!cancelled) setOpenDrafts(d); }).catch(() => undefined);
    return () => { cancelled = true; };
  }, [userId, draftId]);

  // Poll while a parse runs in the background.
  const parsing = draft?.status === "parsing";
  useEffect(() => {
    if (!parsing || !draft) return;
    const id = draft.id;
    const timer = setInterval(() => {
      void getDraft(id).then(setDraft).catch(() => undefined);
    }, 2500);
    return () => clearInterval(timer);
  }, [parsing, draft]);

  // Slug check, debounced.
  useEffect(() => {
    if (draft || !userId || slug.length < 3) return;
    const timer = setTimeout(() => {
      checkSlug(slug)
        .then((r) => setSlugHint(r.available ? "ok" : r.suggestions.length ? `taken:${r.suggestions.join(",")}` : r.reason ?? "taken"))
        .catch(() => setSlugHint(null));
    }, 500);
    return () => clearTimeout(timer);
  }, [slug, userId, draft]);

  async function guarded(fn: () => Promise<void>) {
    setError(null);
    setBusy(true);
    try { await fn(); } catch (e) { setError(errorMessage(e, lang)); } finally { setBusy(false); }
  }

  const submitDetails = () =>
    guarded(async () => {
      if (draft) {
        rememberChoice(draft.id, ordering);
        applyDraft(await patchDraft(draft.id, { restaurant_name: name, slug, default_locale: locale, currency }));
        setView(1);
        return;
      }
      const d = await createDraft({ restaurant_name: name, slug, default_locale: locale, currency, accept_terms: terms, ui_lang: lang, utm: utmParams(window.location.search) });
      rememberChoice(d.id, ordering);
      applyDraft(d);
      window.history.replaceState(null, "", `/start/${d.id}`);
    });

  // Photos add up, so a phone camera (one shot at a time) can collect several pages.
  const pickFiles = (list: FileList | null) => {
    const added = Array.from(list ?? []);
    if (!added.length) return;
    if (!added.every((f) => isPdfFile(f) || isImageFile(f))) return setError(t.badFileType);
    const same = (a: File, b: File) => a.name === b.name && a.size === b.size && a.lastModified === b.lastModified;
    const keep = added.every(isImageFile) && files.every(isImageFile) ? files : [];
    const next = [...keep, ...added.filter((f) => !keep.some((k) => same(k, f)))];
    const pdfs = next.filter(isPdfFile).length;
    if (pdfs > 1 || (pdfs && next.length > pdfs)) return setError(t.mixedFiles);
    if (next.length > MAX_FILES) return setError(t.tooManyImages);
    setError(null);
    setFiles(next);
  };

  const uploadAndScan = () =>
    guarded(async () => {
      if (!draft) return;
      let d = draft;
      if (files.length) {
        const ready = files.length === 1 && isPdfFile(files[0]) ? files : await compressImagesForUpload(files);
        d = await uploadDraftImages(draft.id, ready);
        setDraft(d);
        setFiles([]);
      }
      setDraft(await startParse(d.id));
    });

  const manualMenu = () =>
    guarded(async () => {
      if (!draft) return;
      track("menu_typed_manually");
      const empty: DraftMenu = { categories: [{ name: "", translations: {}, items: [{ name: "", description: null, base_price: 0, translations: {} }] }] };
      setDraft(await patchDraft(draft.id, { parsed_menu: empty }));
      setDraft((d) => (d ? { ...d, status: "parsed" } : d));
    });

  const uploadMedia = async (file: File) => {
    if (!draft) throw new Error("no draft");
    const ready = await compressImageForUpload(file);
    try {
      return await uploadDraftMedia(draft.id, ready);
    } catch (e) {
      throw new Error(errorMessage(e, lang));
    }
  };

  // Autosave edits so closing the page never loses them.
  const draftIdForSave = draft?.id;
  const menuJson = draft?.status === "parsed" && draft.parsed_menu ? JSON.stringify(draft.parsed_menu) : null;
  const lastSaved = useRef<string | null>(null);
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  useEffect(() => {
    if (!draftIdForSave || menuJson === null) return;
    if (lastSaved.current === null) {
      lastSaved.current = menuJson;
      return;
    }
    if (menuJson === lastSaved.current) return;
    const timer = setTimeout(() => {
      setSaveState("saving");
      patchDraft(draftIdForSave, { parsed_menu: JSON.parse(menuJson) as DraftMenu })
        .then(() => {
          lastSaved.current = menuJson;
          setSaveState("saved");
        })
        .catch(() => setSaveState("error"));
    }, 1500);
    return () => clearTimeout(timer);
  }, [menuJson, draftIdForSave]);

  const saveMenu = (menu: DraftMenu) => setDraft((d) => (d ? { ...d, parsed_menu: menu } : d));

  const addTranslation = () =>
    guarded(async () => {
      if (!draft) return;
      if (!extraLocale) return;
      await patchDraft(draft.id, { parsed_menu: draft.parsed_menu ?? undefined });
      setDraft(await translateDraft(draft.id, extraLocale));
      setExtraLocale("");
    });

  const publish = () =>
    guarded(async () => {
      if (!draft?.parsed_menu) return;
      const filled = (text: string, translations: Partial<Record<Locale, { name: string }>>) =>
        text.trim() || Object.values(translations).find((x) => x?.name?.trim())?.name.trim() || "";
      const clean: DraftMenu = {
        banner_image_url: draft.parsed_menu.banner_image_url ?? null,
        failed_pages: draft.parsed_menu.failed_pages,
        unclear_pages: draft.parsed_menu.unclear_pages,
        categories: draft.parsed_menu.categories
          .map((c) => ({
            ...c,
            name: filled(c.name, c.translations),
            items: c.items
              .filter((i) => filled(i.name, i.translations))
              .map((i) => ({ ...i, name: filled(i.name, i.translations) })),
          }))
          .filter((c) => c.name && c.items.length),
      };
      if (!clean.categories.length) throw new Error(t.addCategoryFirst);
      const unchecked = clean.categories.flatMap((c) => c.items).filter((i) => i.flags?.length || !i.base_price).length;
      if (unchecked && !window.confirm(t.publishUnchecked(unchecked))) return;
      await patchDraft(draft.id, { parsed_menu: clean });
      const result = await publishDraft(draft.id);
      setPublished(result);
      // The menu is live either way; a failure here is fixed in the orders settings.
      applyChoice(draft.id, result.restaurant_slug)
        .then((on) => setOrderingResult(on ? "on" : null))
        .catch(() => setOrderingResult("failed"));
    });

  // Where "back" goes from this step: always rendered at the top of the card.
  const backTo = step === 1 && !addMode ? 0 : step === 2 && draft?.status === "failed" ? 1 : step === 3 ? 1 : null;

  // Discard the draft (wizard footer and the "unfinished sign-up" list). An add-menu draft
  // returns to that restaurant's menu management page, a new restaurant to a fresh start.
  const removeDraft = async (id: string, returnTo?: string) => {
    setError(null);
    try {
      await deleteDraft(id);
    } catch (e) {
      setError(errorMessage(e, lang));
      return;
    }
    if (returnTo) {
      window.location.assign(returnTo);
    } else {
      setOpenDrafts((list) => list.filter((d) => d.id !== id));
    }
  };
  const checkable = !draft && slug.length >= 3;
  const slugBad = checkable && slugHint !== null && slugHint !== "ok";
  const detailsReady = name.trim() && slug.length >= 3 && !slugBad;

  const linkOpen = slugEditing || slugBad;
  const qs = `?lang=${lang}`;

  // ------------------------------------------------------------------- render
  let body: React.ReactNode;
  if (isLoading || (userId && !loaded)) {
    body = <p className="text-center text-sm text-[#795548]">{t.loading}</p>;
  } else if (!userId) {
    body = (
      <div className={card}>
        <h1 className="text-xl font-bold text-espresso">{intent === "login" ? t.loginTitle : t.authTitle}</h1>
        <p className="mt-1 mb-5 text-sm text-warm-brown">{intent === "login" ? t.loginSubtitle : t.authSubtitle}</p>
        <AuthPanel nextPath={nextPath} lang={lang} intent={intent} onIntentChange={setIntent} />
      </div>
    );
  } else if (status && !status.can_create && !draft) {
    body = (
      <div className={card}>
        <p className="text-sm text-warm-brown">{t.limitReached(status.max_restaurants)}</p>
        <Link href="/" className="mt-3 inline-block text-sm underline">{t.backToSite}</Link>
      </div>
    );
  }

  const content = body ?? (
    <>
      <div aria-hidden="true" className="mb-2 flex gap-1">
        {t.steps.map((label, i) => (addMode && i === 0 ? null : (
          <span key={label} className={`h-1.5 flex-1 rounded-full ${i < step ? "bg-fresh-green" : i === step ? "bg-warm-gold" : "bg-ticket-rule"}`} />
        )))}
      </div>
      <nav aria-label={t.progress} className="mb-4 flex flex-wrap gap-x-3 gap-y-1 text-xs">
        {t.steps.map((label, i) => (addMode && i === 0 ? null : (
          <span key={label} className={i === step ? "font-bold text-fresh-green" : i < step ? "text-warm-brown" : "text-[#8D6E63]"}>
            {addMode ? i : i + 1}. {label}
          </span>
        )))}
      </nav>
      {!draft && openDrafts.length > 0 && (
        <aside className="mb-3 rounded-xl border border-ticket-rule bg-ticket/40 px-3 py-2 text-xs text-warm-brown">
          <p className="font-semibold text-espresso">{t.resumeTitle}</p>
          <ul className="mt-1 space-y-0.5">
            {openDrafts.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center gap-x-3 gap-y-0.5">
                <Link href={`/start/${d.id}${qs}`} className="underline">
                  {t.resumeItem(d.menu_name || d.restaurant_name || t.resumeUntitled)}
                </Link>
                <DeleteDraft t={t} label={t.deleteDraftNamed(d.menu_name || d.restaurant_name || t.resumeUntitled)} onDelete={() => removeDraft(d.id)} />
              </li>
            ))}
          </ul>
        </aside>
      )}
      <div className={card}>
        {backTo !== null && (
          <button type="button" onClick={() => setView(backTo)} disabled={busy} className="mb-3 text-sm text-warm-brown underline">
            {backArrow} {t.back}
          </button>
        )}
        {step <= 0 && (
          <div className="space-y-4">
            <h1 className="text-lg font-semibold text-espresso">{t.detailsTitle}</h1>
            <label className="block text-sm font-medium text-warm-brown">
              {t.restaurantName}
              <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} className={`${input} mt-1`} />
            </label>
            {name.trim() && (
              <div dir="ltr" className="flex flex-wrap items-center gap-x-2 text-xs text-[#795548]">
                <span className="shrink-0">tafrito.com/restaurants/</span>
                {linkOpen ? (
                  <input
                    value={slug}
                    onChange={(e) => setSlugOverride(e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, ""))}
                    maxLength={40}
                    aria-label={t.linkLabel}
                    className={`${input} !w-auto min-w-0 flex-1 !py-1`}
                  />
                ) : (
                  <span className="truncate font-semibold text-espresso">{slug}</span>
                )}
                {checkable && slugHint === "ok" && !linkOpen && <span className="text-emerald-600" title={t.linkAvailable}>✓</span>}
                {!draft && !slugBad && (
                  <button type="button" onClick={() => setSlugEditing((v) => !v)} className="shrink-0 underline">
                    {slugEditing ? t.linkDone : t.linkChange}
                  </button>
                )}
                {linkOpen && <p dir={rtl ? "rtl" : "ltr"} className="basis-full text-xs text-[#795548]">{t.linkHelp}</p>}
              </div>
            )}
            {slugBad && (
              <p className="text-xs text-terracotta">
                {slugHint?.startsWith("taken:")
                  ? <>{t.linkTaken} {slugHint.slice(6).split(",").map((s) => (
                      <button key={s} type="button" dir="ltr" onClick={() => setSlugOverride(s)} className="mx-1 underline">{s}</button>
                    ))}</>
                  : slugHint === "reserved" ? t.linkReserved : slugHint === "invalid" ? t.linkInvalid : t.linkTakenPlain}
              </p>
            )}
            <div className="grid grid-cols-2 gap-3">
              <label className="block text-sm font-medium text-warm-brown">
                {t.menuLanguage}
                <select value={locale} onChange={(e) => setLocaleChoice(e.target.value as Locale)} className={`${input} mt-1`}>
                  {LOCALE_CODES.map((code) => <option key={code} value={code}>{localeNativeName(code)}</option>)}
                </select>
              </label>
              <label className="block text-sm font-medium text-warm-brown">
                {t.currency}
                <select value={currency} onChange={(e) => setCurrencyChoice(e.target.value)} className={`${input} mt-1`}>
                  {CURRENCY_CODES.map((c) => <option key={c} value={c}>{currencyLabel(c, lang)}</option>)}
                </select>
              </label>
            </div>
            <p className="-mt-2 text-xs text-[#795548]">{t.menuLanguageHelp}</p>
            {!addMode && <OrderingStyleQuestion value={ordering} onChange={setOrdering} lang={lang} />}
            {!draft && (
              <div>
                <label
                  key={termsShake}
                  className={`flex cursor-pointer items-start gap-3 rounded-lg border-2 p-3 text-sm text-warm-brown transition ${termsMissing && !terms ? "tf-shake border-red-500 bg-red-50" : "border-[#D7CCC8] bg-white/60"}`}
                >
                  <input type="checkbox" checked={terms} onChange={(e) => { setTerms(e.target.checked); if (e.target.checked) setTermsMissing(false); }} className="mt-0.5 h-6 w-6 shrink-0 cursor-pointer accent-[#2E7D32]" />
                  <span>
                    {t.termsPrefix}<Link href={`/terms${qs}`} target="_blank" className="underline">{t.terms}</Link>{t.and}<Link href={`/privacy${qs}`} target="_blank" className="underline">{t.privacy}</Link>.
                  </span>
                </label>
                {termsMissing && !terms && <p role="alert" className="mt-1 text-xs font-semibold text-red-600">{t.termsRequired}</p>}
              </div>
            )}
            <div className="flex justify-end">
              <button type="button" onClick={() => { if (!draft && !terms && detailsReady) { setTermsMissing(true); setTermsShake((k) => k + 1); return; } void submitDetails(); }} disabled={busy || !detailsReady} className={primary}>
                {busy ? t.saving : t.continue}
              </button>
            </div>
          </div>
        )}

        {step === 1 && (
          <div className="space-y-4">
            <h1 className="text-lg font-semibold text-espresso">{t.photosTitle}</h1>
            {addMode && draft?.menu_name && <p className="text-sm font-medium text-espresso">{t.newMenuFor(draft.menu_name)}</p>}
            <p className="text-sm text-warm-brown">{t.photosHelp}</p>
            <input
              type="file"
              accept="image/*,application/pdf"
              multiple
              onChange={(e) => {
                pickFiles(e.target.files);
                e.target.value = "";
              }}
              className="block w-full cursor-pointer rounded-xl border border-[#BCAAA4] bg-ticket/50 px-3 py-2.5 text-sm file:me-3 file:rounded-lg file:border-0 file:bg-fresh-green file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-white"
            />
            {files.length > 0 && (
              <div className="space-y-1">
                <p className="text-xs text-[#795548]">{t.filesSelected(files.length)}</p>
                <ul className="space-y-1">
                  {files.map((f, i) => (
                    <li key={`${f.name}-${f.size}-${f.lastModified}`} className="flex items-center justify-between gap-2 rounded-lg bg-ticket/50 px-3 py-1.5 text-xs">
                      <span className="truncate" dir="ltr">{i + 1}. {f.name}</span>
                      <button type="button" onClick={() => setFiles(files.filter((_, x) => x !== i))} className="shrink-0 font-medium text-terracotta">
                        {t.removeFile}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {status && <p className="text-xs text-[#795548]">{t.scansLeft(Math.max(status.parse_limit - status.parses_used, 0), status.parse_limit, status.parse_limit_period)}</p>}
            {hasMenu && (
              <button type="button" onClick={() => setView(3)} className={`${secondary} w-full`}>{t.backToMenu} {forwardArrow}</button>
            )}
            <div className="flex flex-wrap items-center justify-between gap-3">
              {!hasMenu && <button type="button" onClick={() => void manualMenu()} disabled={busy} className={secondary}>{t.typeManually}</button>}
              <button type="button" onClick={() => void uploadAndScan()} disabled={busy || files.length === 0} className={primary}>
                {busy ? t.uploading : t.scanMenu}
              </button>
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-4">
            {/* "uploaded" means a scan is only about to start, or was refused: no loader once idle. */}
            {parsing || (busy && draft?.status === "uploaded") ? (
              <ChefLoader slowMessage={t.scanSlow} messages={t.scanMessages} pages={draft?.image_urls.length} startedAt={draft?.parse_started_at} />
            ) : (
              <>
                <h1 className="text-lg font-semibold text-espresso">{t.scanTitle}</h1>
                <p className="text-sm text-terracotta">
                  {draft?.status === "uploaded" ? (error ? null : t.scanNotStarted) : draft?.error === "parse_timeout" ? t.scanTimeout : draft?.error === "parse_empty" ? t.scanEmpty : t.scanFailed}
                </p>
                <div className="flex flex-wrap justify-between gap-3">
                  <button type="button" onClick={() => void manualMenu()} disabled={busy} className={secondary}>{t.typeManuallyShort}</button>
                  <button type="button" onClick={() => void guarded(async () => { if (draft) setDraft(await startParse(draft.id)); })} disabled={busy} className={primary}>
                    {t.tryAgain}
                  </button>
                </div>
              </>
            )}
          </div>
        )}

        {step === 3 && draft?.parsed_menu && (
          <div className="space-y-4">
            <h1 className="text-lg font-semibold text-espresso">{t.reviewTitle}</h1>
            <p className="text-sm text-warm-brown">{t.reviewHelp}</p>
            {draft.image_urls.length > 0 && (
              <div>
                <p className="text-xs font-semibold text-espresso">{t.yourPhotos}</p>
                <div className="mt-1 flex gap-2 overflow-x-auto">
                  {draft.image_urls.map((url, i) => (
                    <a key={url} href={url} target="_blank" rel="noreferrer" className="shrink-0 text-center text-xs text-[#795548]">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={url} alt={t.photoNumber(i + 1)} className="h-24 w-20 rounded-lg border border-ticket-rule object-cover" />
                      {t.photoNumber(i + 1)}
                    </a>
                  ))}
                </div>
              </div>
            )}
            {Boolean(draft.parsed_menu.failed_pages?.length) && (
              <p className="rounded-xl bg-amber-50 p-3 text-xs text-amber-900">{t.pagesFailed(draft.parsed_menu.failed_pages!.join(", "))}</p>
            )}
            {Boolean(draft.parsed_menu.unclear_pages?.length) && (
              <p className="rounded-xl bg-amber-50 p-3 text-xs text-amber-900">{t.pagesUnclear(draft.parsed_menu.unclear_pages!.join(", "))}</p>
            )}
            {!addMode && (
              <BannerPicker
                t={t}
                url={draft.parsed_menu.banner_image_url}
                onUpload={uploadMedia}
                onChange={(u) => saveMenu({ ...draft.parsed_menu!, banner_image_url: u })}
              />
            )}
            <DraftMenuEditor
              menu={draft.parsed_menu}
              onChange={saveMenu}
              onUploadImage={uploadMedia}
              lang={lang}
              source={draft.default_locale}
              languages={menuLanguages(draft.parsed_menu, draft.default_locale)}
              currencySymbol={currencySymbol(draft.currency, lang)}
              sourceImages={draft.image_urls}
            />
            <p className="text-xs text-[#795548]" role="status">
              {saveState === "saving" ? t.autosaving : saveState === "saved" ? t.autosaved : saveState === "error" ? t.autosaveFailed : ""}
            </p>
            <div className="rounded-xl bg-ticket/50 p-3 text-xs text-warm-brown">
              <p className="font-semibold text-espresso">{t.laterTitle}</p>
              <p className="mt-1">{t.laterBody}</p>
              <ul className="mt-1 list-disc ps-5">
                {t.laterItems.map((x) => <li key={x}>{x}</li>)}
              </ul>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3">
              {menuLanguages(draft.parsed_menu, draft.default_locale).length >= 2 ? <span /> : (
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      aria-label={t.translateTo}
                      value={extraLocale}
                      onChange={(e) => setExtraLocale(e.target.value as Locale | "")}
                      className={`${input} w-auto`}
                    >
                      <option value="">{t.translateTo}</option>
                      {LOCALE_CODES.filter((code) => code !== draft.default_locale).map((code) => (
                        <option key={code} value={code}>{localeNativeName(code)}</option>
                      ))}
                    </select>
                    <button type="button" onClick={() => void addTranslation()} disabled={busy || !extraLocale} className={secondary}>
                      {busy ? t.translating : extraLocale ? t.addLanguage(localeNativeName(extraLocale)) : t.translateTo}
                    </button>
                  </div>
                  <p className="mt-1 text-xs text-[#795548]">{t.translateHelp}</p>
                </div>
              )}
              <button type="button" onClick={() => void publish()} disabled={busy} className={primary}>
                {busy ? t.publishing : t.publish}
              </button>
            </div>
          </div>
        )}

        {draft && step <= 3 && draft.status !== "published" && (
          <div className="mt-5 border-t border-ticket-rule pt-3">
            <DeleteDraft t={t} label={t.deleteDraft} disabled={busy} onDelete={() => removeDraft(draft.id, addMode ? `/restaurants/${draft.slug}/admin/menus` : "/start")} />
          </div>
        )}

        {step === 4 && (
          <div className="space-y-4 text-center">
            <h1 className="text-xl font-bold text-espresso">{addMode ? t.doneMenuAdded : t.doneTitle}</h1>
            {published ? (
              <>
                <p dir="ltr" className="text-sm text-warm-brown">tafrito.com{published.menu_path}</p>
                {orderingResult && (
                  <p role="status" className="text-sm text-warm-brown">
                    {orderingResult === "on" ? t.orderingOn : t.orderingFailed}{" "}
                    <Link href={`/restaurants/${published.restaurant_slug}/admin/orders`} className="font-semibold underline">{t.orderingOpen}</Link>
                  </p>
                )}
                <div className="flex flex-wrap justify-center gap-3">
                  <Link href={published.menu_path} className={primary}>{t.viewMenu}</Link>
                  <Link href={`/restaurants/${published.restaurant_slug}/admin/qr-codes`} className={secondary}>{t.printQr}</Link>
                  <Link href={published.admin_path} className={secondary}>{t.manage}</Link>
                  {chosenPlan && <Link href={`/restaurants/${published.restaurant_slug}/admin/billing`} className={secondary}>{billingMessages(lang).nav}</Link>}
                </div>
                {trialDate && (
                  <Link href={`/restaurants/${published.restaurant_slug}/admin/billing`} className="block text-sm font-semibold text-fresh-green underline">
                    {billingMessages(lang).trialOfferTitle.replace("{{date}}", formatBillingDate(trialDate, lang))}
                  </Link>
                )}
              </>
            ) : (
              <Link href="/" className={secondary}>{t.backToSite}</Link>
            )}
          </div>
        )}
      </div>
      {error && <p role="alert" className="mt-3 text-center text-sm text-terracotta">{error}</p>}
    </>
  );

  return (
    <main dir={rtl ? "rtl" : "ltr"} lang={lang} className="min-h-[100dvh] bg-kraft px-4 py-6 sm:py-10">
      <div className={`mx-auto w-full ${step === 3 ? "max-w-3xl" : "max-w-lg"}`}>
        <div className="mb-4 flex items-center justify-between text-sm">
          <span className="font-bold tracking-wide text-espresso">{t.brand}</span>
          <span className="flex gap-2 text-xs text-[#795548]">
            <button type="button" onClick={() => setStartLang("en")} className={lang === "en" ? "font-bold text-fresh-green" : "underline"}>English</button>
            <span>|</span>
            <button type="button" onClick={() => setStartLang("he")} className={lang === "he" ? "font-bold text-fresh-green" : "underline"}>עברית</button>
          </span>
        </div>
        {content}
        {body && error && <p role="alert" className="mt-3 text-center text-sm text-terracotta">{error}</p>}
      </div>
    </main>
  );
}
