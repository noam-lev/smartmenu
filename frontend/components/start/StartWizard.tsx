"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useAuthUser } from "../../hooks/useAuthUser";
import { compressImagesForUpload } from "../../lib/compressImage";
import BannerPicker from "./BannerPicker";
import { isImageFile, isPdfFile } from "../../lib/menuFileUtils";
import {
  OnboardingError,
  checkSlug,
  createDraft,
  errorMessage,
  getDraft,
  uploadDraftMedia,
  getStatus,
  patchDraft,
  publishDraft,
  slugFromName,
  startParse,
  uploadDraftImages,
  type Draft,
  type OnboardingStatus,
  type PublishResult,
} from "../../lib/onboardingApi";
import type { ParsedMenu } from "../../lib/superadminApi";
import ParsedMenuEditor from "../ParsedMenuEditor";
import AuthPanel from "./AuthPanel";
import Turnstile, { TURNSTILE_SITE_KEY } from "./Turnstile";

const STEPS = ["פרטים", "צילום", "סריקה", "בדיקה", "מוכן"] as const;
const MAX_FILES = 7;
const card = "rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm sm:p-6";
const input = "w-full rounded-xl border border-zinc-300 px-3 py-2.5 text-sm outline-none ring-zinc-400 focus:ring-2";
const primary = "rounded-xl bg-zinc-900 px-6 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-60";
const secondary = "rounded-xl border border-zinc-300 px-5 py-2.5 text-sm font-medium text-zinc-700 hover:bg-zinc-50";

const CURRENCY_SYMBOLS: Record<string, string> = { ILS: "₪", USD: "$", EUR: "€", GBP: "£", HUF: "Ft" };

function stepFor(d: Draft | null): number {
  if (!d) return 0;
  switch (d.status) {
    case "details": return 1;
    case "uploaded": return 2;
    case "parsing": return 2;
    case "failed": return 2;
    case "parsed": return 3;
    case "published": return 4;
  }
}

export default function StartWizard({ draftId }: { draftId?: string }) {
  const { userId, isLoading } = useAuthUser();
  const [status, setStatus] = useState<OnboardingStatus | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [loaded, setLoaded] = useState(!draftId);
  const [published, setPublished] = useState<PublishResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // details
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [slugTouched, setSlugTouched] = useState(false);
  const [slugHint, setSlugHint] = useState<string | null>(null);
  const [locale, setLocale] = useState<"he" | "en">("he");
  const [currency, setCurrency] = useState("ILS");
  const [terms, setTerms] = useState(false);
  // photos
  const [files, setFiles] = useState<File[]>([]);
  const [captcha, setCaptcha] = useState<string | null>(null);
  const [captchaReset, setCaptchaReset] = useState(0);

  const nextPath = draftId ? `/start/${draftId}` : "/start";
  const step = published ? 4 : stepFor(draft);

  const applyDraft = useCallback((d: Draft) => {
    setDraft(d);
    setName(d.restaurant_name);
    setSlug(d.slug);
    setSlugTouched(true);
    setLocale(d.default_locale);
    setCurrency(d.currency);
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
        if (!cancelled) setError(e instanceof OnboardingError && e.reason === "draft_not_found" ? "הטיוטה לא נמצאה." : errorMessage(e));
      } finally {
        if (!cancelled) setLoaded(true);
      }
    })();
    return () => { cancelled = true; };
  }, [userId, draftId, applyDraft]);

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
    const t = setTimeout(() => {
      checkSlug(slug)
        .then((r) => setSlugHint(r.available ? "ok" : r.suggestions.length ? `taken:${r.suggestions.join(",")}` : r.reason ?? "taken"))
        .catch(() => setSlugHint(null));
    }, 500);
    return () => clearTimeout(t);
  }, [slug, userId, draft]);

  const onName = (v: string) => {
    setName(v);
    if (!slugTouched) setSlug(slugFromName(v));
  };

  async function guarded(fn: () => Promise<void>) {
    setError(null);
    setBusy(true);
    try { await fn(); } catch (e) { setError(errorMessage(e)); } finally { setBusy(false); }
  }

  const submitDetails = () =>
    guarded(async () => {
      if (draft) {
        applyDraft(await patchDraft(draft.id, { restaurant_name: name, slug, default_locale: locale, currency }));
        return;
      }
      const d = await createDraft({ restaurant_name: name, slug, default_locale: locale, currency, accept_terms: terms });
      applyDraft(d);
      window.history.replaceState(null, "", `/start/${d.id}`);
    });

  const pickFiles = (list: FileList | null) => {
    const next = Array.from(list ?? []);
    const pdf = next.filter(isPdfFile);
    const imgs = next.filter(isImageFile);
    if (pdf.length + imgs.length !== next.length) return setError("אפשר להעלות תמונות או קובץ PDF אחד.");
    if (pdf.length > 1 || (pdf.length && imgs.length)) return setError("העלו קובץ PDF אחד או עד 7 תמונות, לא את שניהם.");
    if (imgs.length > MAX_FILES) return setError("אפשר להעלות עד 7 תמונות.");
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
      }
      try {
        setDraft(await startParse(d.id, captcha));
      } finally {
        setCaptchaReset((n) => n + 1);
      }
    });

  const manualMenu = () =>
    guarded(async () => {
      if (!draft) return;
      const empty: ParsedMenu = { categories: [{ name_he: "", name_en: "", items: [{ name_he: "", name_en: "", description_he: null, description_en: null, base_price: 0 }] }] };
      setDraft(await patchDraft(draft.id, { parsed_menu: empty }));
      setDraft((d) => (d ? { ...d, status: "parsed" } : d));
    });

  const uploadMedia = async (file: File) => {
    if (!draft) throw new Error("no draft");
    const [ready] = await compressImagesForUpload([file]);
    try {
      return await uploadDraftMedia(draft.id, ready);
    } catch (e) {
      throw new Error(errorMessage(e));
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
      patchDraft(draftIdForSave, { parsed_menu: JSON.parse(menuJson) as ParsedMenu })
        .then(() => {
          lastSaved.current = menuJson;
          setSaveState("saved");
        })
        .catch(() => setSaveState("error"));
    }, 1500);
    return () => clearTimeout(timer);
  }, [menuJson, draftIdForSave]);

  const saveMenu = (menu: ParsedMenu) => setDraft((d) => (d ? { ...d, parsed_menu: menu } : d));

  const publish = () =>
    guarded(async () => {
      if (!draft?.parsed_menu) return;
      const clean: ParsedMenu = {
        banner_image_url: draft.parsed_menu.banner_image_url ?? null,
        categories: draft.parsed_menu.categories
          .map((c) => ({ ...c, items: c.items.filter((i) => i.name_he.trim() || i.name_en.trim()).map((i) => ({ ...i, name_he: i.name_he.trim() || i.name_en.trim() })) }))
          .filter((c) => (c.name_he.trim() || c.name_en.trim()) && c.items.length)
          .map((c) => ({ ...c, name_he: c.name_he.trim() || c.name_en.trim() })),
      };
      if (!clean.categories.length) throw new Error("הוסיפו לפחות קטגוריה אחת עם מנה אחת.");
      await patchDraft(draft.id, { parsed_menu: clean });
      setPublished(await publishDraft(draft.id));
    });

  const needsCaptcha = Boolean(TURNSTILE_SITE_KEY);
  const checkable = !draft && slug.length >= 3;
  const slugBad = checkable && slugHint !== null && slugHint !== "ok";
  const detailsOk = name.trim() && slug.length >= 3 && !slugBad && (draft || terms);

  // ------------------------------------------------------------------- render
  let body: React.ReactNode;
  if (isLoading || (userId && !loaded)) {
    body = <p className="text-center text-sm text-zinc-500">טוען…</p>;
  } else if (!userId) {
    body = (
      <div className={card}>
        <h1 className="text-xl font-bold text-zinc-900">פותחים תפריט דיגיטלי בחינם</h1>
        <p className="mt-1 mb-5 text-sm text-zinc-600">צלמו את התפריט, ובכמה דקות הוא באוויר. 30 יום ניסיון, בלי כרטיס אשראי.</p>
        <AuthPanel nextPath={nextPath} />
      </div>
    );
  } else if (status && !status.can_create && !draft) {
    body = (
      <div className={card}>
        <p className="text-sm text-zinc-700">הגעתם למספר המסעדות המותר בחשבון ({status.max_restaurants}). לפתיחת מסעדה נוספת צרו קשר.</p>
        <Link href="/" className="mt-3 inline-block text-sm underline">חזרה לאתר</Link>
      </div>
    );
  } else if (step === 0 || step === 1 && !draft) {
    body = null;
  }

  const content = body ?? (
    <>
      <nav aria-label="התקדמות" className="mb-4 flex flex-wrap gap-x-3 gap-y-1 text-xs">
        {STEPS.map((label, i) => (
          <span key={label} className={i === step ? "font-bold text-zinc-900" : i < step ? "text-zinc-600" : "text-zinc-400"}>
            {i + 1}. {label}
          </span>
        ))}
      </nav>
      <div className={card}>
        {step <= 0 && (
          <div className="space-y-4">
            <h1 className="text-lg font-semibold text-zinc-900">פרטי המסעדה</h1>
            <label className="block text-sm font-medium text-zinc-700">
              שם המסעדה
              <input value={name} onChange={(e) => onName(e.target.value)} maxLength={80} className={`${input} mt-1`} />
            </label>
            <label className="block text-sm font-medium text-zinc-700">
              כתובת התפריט
              <div dir="ltr" className="mt-1 flex items-center gap-1 text-sm text-zinc-500">
                <span>tafrito.com/restaurants/</span>
                <input
                  value={slug}
                  onChange={(e) => { setSlugTouched(true); setSlug(e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, "")); }}
                  maxLength={40}
                  placeholder="my-restaurant"
                  className={input}
                />
              </div>
            </label>
            {checkable && slugHint === "ok" && <p className="text-xs text-emerald-700">הכתובת פנויה.</p>}
            {slugBad && (
              <p className="text-xs text-red-600">
                {slugHint?.startsWith("taken:")
                  ? <>הכתובת תפוסה. נסו: {slugHint.slice(6).split(",").map((s) => (
                      <button key={s} type="button" dir="ltr" onClick={() => setSlug(s)} className="mx-1 underline">{s}</button>
                    ))}</>
                  : slugHint === "reserved" ? "הכתובת הזו שמורה למערכת." : slugHint === "invalid" ? "3 עד 40 תווים: אותיות באנגלית, ספרות ומקפים." : "הכתובת תפוסה."}
              </p>
            )}
            <div className="grid grid-cols-2 gap-3">
              <label className="block text-sm font-medium text-zinc-700">
                שפת התפריט
                <select value={locale} onChange={(e) => setLocale(e.target.value as "he" | "en")} className={`${input} mt-1`}>
                  <option value="he">עברית</option>
                  <option value="en">English</option>
                </select>
              </label>
              <label className="block text-sm font-medium text-zinc-700">
                מטבע
                <select value={currency} onChange={(e) => setCurrency(e.target.value)} className={`${input} mt-1`}>
                  {["ILS", "USD", "EUR", "GBP"].map((c) => <option key={c}>{c}</option>)}
                </select>
              </label>
            </div>
            {!draft && (
              <label className="flex items-start gap-2 text-xs text-zinc-600">
                <input type="checkbox" checked={terms} onChange={(e) => setTerms(e.target.checked)} className="mt-0.5" />
                <span>
                  קראתי ואני מאשר/ת את <Link href="/terms" target="_blank" className="underline">תנאי השימוש</Link> ו<Link href="/privacy" target="_blank" className="underline">מדיניות הפרטיות</Link>.
                </span>
              </label>
            )}
            <div className="flex justify-end">
              <button type="button" onClick={() => void submitDetails()} disabled={busy || !detailsOk} className={primary}>
                {busy ? "שומר…" : "המשך"}
              </button>
            </div>
          </div>
        )}

        {step === 1 && (
          <div className="space-y-4">
            <h1 className="text-lg font-semibold text-zinc-900">צלמו את התפריט</h1>
            <p className="text-sm text-zinc-600">צלמו כל עמוד בתאורה טובה, או העלו PDF אחד. עד 7 עמודים.</p>
            <input
              type="file"
              accept="image/*,application/pdf"
              capture="environment"
              multiple
              onChange={(e) => pickFiles(e.target.files)}
              className="block w-full cursor-pointer rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-2.5 text-sm file:ml-3 file:rounded-lg file:border-0 file:bg-zinc-900 file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-white"
            />
            {files.length > 0 && <p className="text-xs text-zinc-500">נבחרו {files.length} קבצים.</p>}
            <Turnstile onToken={setCaptcha} resetKey={captchaReset} />
            {status && <p className="text-xs text-zinc-500">נותרו {Math.max(status.parse_limit - status.parses_used, 0)} סריקות {status.parse_limit_period === "total" ? "בתקופת הניסיון" : "להיום"}.</p>}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <button type="button" onClick={() => void manualMenu()} disabled={busy} className={secondary}>אעדיף להקליד ידנית</button>
              <button type="button" onClick={() => void uploadAndScan()} disabled={busy || files.length === 0 || (needsCaptcha && !captcha)} className={primary}>
                {busy ? "מעלה…" : "סרקו את התפריט"}
              </button>
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-4">
            <h1 className="text-lg font-semibold text-zinc-900">סורקים את התפריט</h1>
            {parsing || draft?.status === "uploaded" ? (
              <p className="text-sm text-zinc-600" role="status">ה־AI קורא את התפריט ומתרגם אותו, זה לוקח עד דקה. אפשר לסגור את הדף ולחזור, הסריקה ממשיכה ברקע.</p>
            ) : (
              <>
                <p className="text-sm text-red-700">
                  {draft?.error === "parse_timeout" ? "הסריקה נתקעה. נסו שוב, זה לא נספר במכסה." : "הסריקה נכשלה. נסו שוב, זה לא נספר במכסה."}
                </p>
                <Turnstile onToken={setCaptcha} resetKey={captchaReset} />
                <div className="flex flex-wrap justify-between gap-3">
                  <button type="button" onClick={() => void manualMenu()} disabled={busy} className={secondary}>להקליד ידנית</button>
                  <button type="button" onClick={() => void guarded(async () => { if (draft) { try { setDraft(await startParse(draft.id, captcha)); } finally { setCaptchaReset((n) => n + 1); } } })} disabled={busy || (needsCaptcha && !captcha)} className={primary}>
                    נסו שוב
                  </button>
                </div>
              </>
            )}
          </div>
        )}

        {step === 3 && draft?.parsed_menu && (
          <div className="space-y-4">
            <h1 className="text-lg font-semibold text-zinc-900">בדקו את התפריט</h1>
            <p className="text-sm text-zinc-600">עברו על השמות והמחירים ותקנו מה שצריך. אפשר לערוך הכל גם אחרי הפרסום.</p>
            <BannerPicker
              url={draft.parsed_menu.banner_image_url}
              onUpload={uploadMedia}
              onChange={(u) => saveMenu({ ...draft.parsed_menu!, banner_image_url: u })}
            />
            <ParsedMenuEditor
              menu={draft.parsed_menu}
              onChange={saveMenu}
              onUploadImage={uploadMedia}
              lang="he"
              currencySymbol={CURRENCY_SYMBOLS[draft.currency] ?? draft.currency}
            />
            <p className="text-xs text-zinc-500" role="status">
              {saveState === "saving" ? "שומר…" : saveState === "saved" ? "נשמר" : saveState === "error" ? "השמירה האוטומטית נכשלה, נסו שוב בעוד רגע" : ""}
            </p>
            <div className="flex justify-end">
              <button type="button" onClick={() => void publish()} disabled={busy} className={primary}>
                {busy ? "מפרסם…" : "פרסמו את התפריט"}
              </button>
            </div>
          </div>
        )}

        {step === 4 && (
          <div className="space-y-4 text-center">
            <h1 className="text-xl font-bold text-zinc-900">התפריט באוויר 🎉</h1>
            {published ? (
              <>
                <p dir="ltr" className="text-sm text-zinc-600">tafrito.com{published.menu_path}</p>
                <div className="flex flex-wrap justify-center gap-3">
                  <Link href={published.menu_path} className={primary}>לצפייה בתפריט</Link>
                  <Link href={`${published.admin_path}/qr-codes`} className={secondary}>קוד QR להדפסה</Link>
                  <Link href={published.admin_path} className={secondary}>לניהול התפריט</Link>
                </div>
              </>
            ) : (
              <Link href="/" className={secondary}>חזרה לאתר</Link>
            )}
          </div>
        )}
      </div>
      {error && <p role="alert" className="mt-3 text-center text-sm text-red-600">{error}</p>}
    </>
  );

  return (
    <main dir="rtl" className="min-h-[100dvh] bg-zinc-50 px-4 py-6 sm:py-10">
      <div className={`mx-auto w-full ${step === 3 ? "max-w-3xl" : "max-w-lg"}`}>
        <div className="mb-4 text-center text-sm font-bold tracking-wide text-zinc-900">Tafrito</div>
        {content}
        {body && error && <p role="alert" className="mt-3 text-center text-sm text-red-600">{error}</p>}
      </div>
    </main>
  );
}
