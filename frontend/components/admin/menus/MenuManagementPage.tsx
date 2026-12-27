"use client";

import {
  DndContext,
  KeyboardSensor,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import { FOLLOW_SCHEDULE_SLUG, menuPath } from "@/lib/menuPath";
import { restrictToVerticalAxis } from "@dnd-kit/modifiers";
import {
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { ArrowLeft, GripVertical, Lock, MoreHorizontal, Plus } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useTenantLocale } from "../../../context/TenantLocaleContext";
import { useDialogs } from "../../../context/DialogProvider";
import {
  OwnerMenuError,
  adminMenuHref,
  createOwnerMenu,
  deleteOwnerMenu,
  duplicateOwnerMenu,
  listOwnerMenus,
  patchOwnerMenu,
  reorderOwnerMenus,
  setDefaultOwnerMenu,
  setRestaurantTimezone,
  type OwnerMenuRow,
  type OwnerMenusList,
} from "../../../lib/ownerMenusApi";
import type { Schedule } from "../../../lib/menuSchedule";
import { parseSchedule } from "../../../lib/menuSchedule";
import {
  createAddMenuDraft,
  deleteDraft,
  errorMessage as onboardingErrorMessage,
  listDrafts,
  type DraftSummary,
} from "../../../lib/onboardingApi";
import { localeNativeName } from "../../../lib/locales";
import { tenantHref } from "../../../lib/tenantLocale";
import type { Locale } from "../../../types/menu";
import {
  getLocalizedText,
  getUiMessage,
  getUiTemplate,
  isRtlLocale,
  uiDictionaryLocale,
  type UiMessageKey,
} from "../../../utils/i18n";
import Modal from "../../ui/Modal";
import ScheduleEditor from "./ScheduleEditor";

/** Name per language code (only the restaurant's languages are ever present). */
type Names = Partial<Record<Locale, string>>;
type Dialog =
  | { type: "add" }
  | { type: "locked" }
  | { type: "hours"; menu: OwnerMenuRow }
  | { type: "rename"; menu: OwnerMenuRow }
  | { type: "duplicate"; menu: OwnerMenuRow };

const EMPTY_NAMES: Names = {};

function errorMessage(error: unknown, locale: Locale): string {
  if (error instanceof OwnerMenuError) {
    const map: Partial<Record<string, UiMessageKey>> = {
      menu_limit: "ownerMenusErrorLimit",
      menu_has_orders: "ownerMenusErrorOrders",
      default_menu_rules: "ownerMenusErrorDefault",
      invalid_default: "ownerMenusErrorDefault",
      invalid_spec: "ownerMenusErrorNameRequired",
      forbidden_plan: "ownerMenusLockedBody",
    };
    const key = map[error.code];
    if (key) return getUiMessage(key, locale);
  }
  return getUiMessage("ownerMenusErrorGeneric", locale);
}

const COMMON_TIMEZONES = [
  "Asia/Jerusalem",
  "Europe/London",
  "Europe/Paris",
  "Europe/Berlin",
  "Europe/Athens",
  "Europe/Moscow",
  "Asia/Dubai",
  "Asia/Kolkata",
  "Asia/Tokyo",
  "Australia/Sydney",
  "America/New_York",
  "America/Chicago",
  "America/Denver",
  "America/Los_Angeles",
  "UTC",
];

/** All zones the browser knows, or a short list; the current value is always included. */
function timezoneOptions(current: string): string[] {
  const all =
    typeof Intl !== "undefined" && "supportedValuesOf" in Intl
      ? (Intl as unknown as { supportedValuesOf: (key: string) => string[] }).supportedValuesOf("timeZone")
      : COMMON_TIMEZONES;
  const zones = new Set<string>([current, ...all]);
  return [...zones].sort((a, b) => a.localeCompare(b));
}

function namesPayload(names: Names, languages: Locale[]): Partial<Record<Locale, string>> {
  const out: Partial<Record<Locale, string>> = {};
  for (const code of languages) {
    const value = (names[code] ?? "").trim();
    if (value) out[code] = value;
  }
  return out;
}

export default function MenuManagementPage({ restaurantSlug }: { restaurantSlug: string }) {
  const { locale, applyServerDefaultLocale } = useTenantLocale();
  const { confirm, alert } = useDialogs();
  const applyDefaultRef = useRef(applyServerDefaultLocale);
  useEffect(() => {
    applyDefaultRef.current = applyServerDefaultLocale;
  }, [applyServerDefaultLocale]);
  const isRtl = isRtlLocale(locale);
  const t = useCallback((key: UiMessageKey) => getUiMessage(key, locale), [locale]);

  const [data, setData] = useState<OwnerMenusList | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [busy, setBusy] = useState(false);
  // True from the moment we leave for another page (new menu's editor, the photo wizard) until it
  // opens: a full-page spinner, and the list is not reloaded underneath it.
  const [navigating, setNavigating] = useState(false);
  const [openActions, setOpenActions] = useState<string | null>(null);
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [names, setNames] = useState<Names>(EMPTY_NAMES);
  const [kind, setKind] = useState<"rotation" | "parallel">("parallel");

  // Unfinished "add a menu" drafts of this restaurant (best effort: the page works without).
  const [drafts, setDrafts] = useState<DraftSummary[]>([]);
  const restaurantId = data?.restaurant_id;
  useEffect(() => {
    if (!restaurantId) return;
    let cancelled = false;
    listDrafts()
      .then((all) => {
        if (!cancelled) setDrafts(all.filter((d) => d.target_restaurant_id === restaurantId && d.status !== "published"));
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [restaurantId]);

  const load = useCallback(async () => {
    try {
      setData(await listOwnerMenus(restaurantSlug));
      setLoadError(false);
    } catch {
      setLoadError(true);
    }
  }, [restaurantSlug]);

  // First load. The drawer's "+ Add menu" links here with ?add=1 to open the add dialog.
  useEffect(() => {
    let cancelled = false;
    listOwnerMenus(restaurantSlug)
      .then((list) => {
        if (cancelled) return;
        setData(list);
        applyDefaultRef.current(list.default_locale, {
          default_locale: list.default_locale,
          supported_locales: list.supported_locales,
        });
        setLoadError(false);
        const url = new URL(window.location.href);
        if (url.searchParams.get("add") === "1") {
          url.searchParams.delete("add");
          window.history.replaceState(window.history.state, "", url);
          setNames(EMPTY_NAMES);
          setKind("parallel");
          setDialog({ type: list.multi_menu ? "add" : "locked" });
        }
      })
      .catch(() => {
        if (!cancelled) setLoadError(true);
      });
    return () => {
      cancelled = true;
    };
  }, [restaurantSlug]);

  const showError = useCallback(
    (error: unknown) =>
      alert({ title: getUiMessage("dialogErrorTitle", locale), message: errorMessage(error, locale) }),
    [alert, locale],
  );

  const run = async (action: () => Promise<void | "navigating">) => {
    setBusy(true);
    let leaving = false;
    try {
      if ((await action()) === "navigating") {
        leaving = true;
        setNavigating(true); // keep busy; the page is being replaced
        return;
      }
      await load();
    } catch (error) {
      await showError(error);
      await load();
    } finally {
      if (!leaving) setBusy(false);
    }
  };

  // The languages the restaurant operates in (default first) drive every name field.
  const defaultLanguage: Locale = data?.default_locale ?? locale;
  const languages: Locale[] = data?.supported_locales?.length ? data.supported_locales : [locale];
  const menus = data?.menus ?? [];
  const unlocked = data?.multi_menu === true;
  const nameOf = (menu: OwnerMenuRow) =>
    getLocalizedText({ ...menu, translations: menu.translations ?? undefined }, "name", locale);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );

  const onDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    const from = menus.findIndex((m) => m.id === active.id);
    const to = menus.findIndex((m) => m.id === over.id);
    if (from < 0 || to < 0) return;
    const next = [...menus];
    next.splice(to, 0, next.splice(from, 1)[0]);
    setData((prev) => (prev ? { ...prev, menus: next } : prev));
    void run(() => reorderOwnerMenus(restaurantSlug, next.map((m) => m.slug)));
  };

  const openRename = (menu: OwnerMenuRow) => {
    const current: Names = {};
    for (const code of languages) {
      const value = (menu.translations?.[code] as { name?: string } | undefined)?.name;
      current[code] = value ?? (code === defaultLanguage ? menu.name : "");
    }
    setNames(current);
    setDialog({ type: "rename", menu });
    setOpenActions(null);
  };

  const submitDialog = () => {
    if (!dialog || dialog.type === "locked" || dialog.type === "hours") return;
    const payload = namesPayload(names, languages);
    if (dialog.type !== "duplicate" && !payload[defaultLanguage]) {
      void alert({
        title: getUiMessage("dialogErrorTitle", locale),
        message: t("ownerMenusErrorNameRequired"),
      });
      return;
    }
    const current = dialog;
    setDialog(null);
    void run(async () => {
      if (current.type === "add") {
        const created = await createOwnerMenu(restaurantSlug, { names: payload, kind });
        window.location.href = tenantHref(adminMenuHref(restaurantSlug, created), locale);
        return "navigating";
      } else if (current.type === "rename") {
        await patchOwnerMenu(restaurantSlug, current.menu.slug, { names: payload });
      } else {
        await duplicateOwnerMenu(restaurantSlug, current.menu.slug, payload);
      }
    });
  };

  const saveHours = (menu: OwnerMenuRow, schedule: Schedule | null) => {
    setDialog(null);
    void run(async () => {
      await patchOwnerMenu(restaurantSlug, menu.slug, { schedule });
    });
  };

  // Add a menu by photographing it: a wizard draft is created for this restaurant, and the
  // wizard (scan, review, publish) takes over.
  const addFromPhoto = () => {
    const name = (names[defaultLanguage] ?? "").trim();
    if (!name) {
      void alert({
        title: getUiMessage("dialogErrorTitle", locale),
        message: t("ownerMenusErrorNameRequired"),
      });
      return;
    }
    setDialog(null);
    void run(async () => {
      try {
        const draft = await createAddMenuDraft(restaurantSlug, name);
        window.location.href = `/start/${draft.id}`;
        return "navigating";
      } catch (error) {
        await alert({
          title: getUiMessage("dialogErrorTitle", locale),
          message: onboardingErrorMessage(error, uiDictionaryLocale(locale)),
        });
      }
    });
  };

  const toggleVisible = (menu: OwnerMenuRow) => {
    setOpenActions(null);
    void run(async () => {
      await patchOwnerMenu(restaurantSlug, menu.slug, { isActive: !menu.is_active });
    });
  };

  const makeDefault = (menu: OwnerMenuRow) => {
    setOpenActions(null);
    void run(async () => {
      await setDefaultOwnerMenu(restaurantSlug, menu.slug);
    });
  };

  const remove = async (menu: OwnerMenuRow) => {
    setOpenActions(null);
    const ok = await confirm({
      title: t("ownerMenusDeleteTitle"),
      message: getUiTemplate("ownerMenusDeleteBody", locale, { name: nameOf(menu) }),
      variant: "danger",
      confirmLabel: t("ownerMenusDelete"),
      cancelLabel: t("ownerMenusCancel"),
    });
    if (!ok) return;
    void run(() => deleteOwnerMenu(restaurantSlug, menu.slug));
  };

  const removeDraft = async (draft: DraftSummary) => {
    const name = draft.menu_name || t("ownerMenusDraftUntitled");
    const ok = await confirm({
      title: t("ownerMenusDraftDeleteTitle"),
      message: getUiTemplate("ownerMenusDraftDeleteBody", locale, { name }),
      variant: "danger",
      confirmLabel: t("ownerMenusDelete"),
      cancelLabel: t("ownerMenusCancel"),
    });
    if (!ok) return;
    setBusy(true);
    try {
      await deleteDraft(draft.id);
      setDrafts((list) => list.filter((d) => d.id !== draft.id));
    } catch (error) {
      await alert({
        title: getUiMessage("dialogErrorTitle", locale),
        message: onboardingErrorMessage(error, uiDictionaryLocale(locale)),
      });
    } finally {
      setBusy(false);
    }
  };

  const menuHref = tenantHref(menuPath(restaurantSlug, FOLLOW_SCHEDULE_SLUG), locale);

  return (
    <main
      dir={isRtl ? "rtl" : "ltr"}
      lang={locale}
      className="mx-auto min-h-[100dvh] max-w-2xl bg-white px-4 pb-16 pt-4"
    >
      {navigating ? (
        <div
          role="status"
          aria-live="polite"
          className="fixed inset-0 z-[100] flex flex-col items-center justify-center gap-3 bg-white/90"
        >
          <span className="h-8 w-8 animate-spin rounded-full border-4 border-zinc-300 border-t-zinc-900" />
          <p className="text-sm font-semibold text-zinc-700">{t("ownerMenusOpening")}</p>
        </div>
      ) : null}
      <a
        href={menuHref}
        className="inline-flex min-h-[44px] items-center gap-1.5 text-sm font-semibold text-zinc-600 hover:text-zinc-900"
      >
        <ArrowLeft className={`h-4 w-4 ${isRtl ? "rotate-180" : ""}`} aria-hidden />
        {t("ownerMenusBack")}
      </a>

      <div className="mt-2 flex items-center justify-between gap-3">
        <h1 className="text-xl font-bold text-zinc-900">{t("ownerMenusPageTitle")}</h1>
        <button
          type="button"
          disabled={!data || busy}
          onClick={() => {
            setNames(EMPTY_NAMES);
            setKind("parallel");
            setDialog({ type: unlocked ? "add" : "locked" });
          }}
          className={`inline-flex min-h-[44px] items-center gap-1.5 rounded-xl px-3 text-sm font-semibold disabled:opacity-60 ${
            unlocked
              ? "bg-zinc-900 text-white hover:bg-zinc-800"
              : "border border-zinc-200 bg-zinc-50 text-zinc-500 hover:bg-zinc-100"
          }`}
        >
          {unlocked ? <Plus className="h-4 w-4" aria-hidden /> : <Lock className="h-4 w-4" aria-hidden />}
          {t("ownerMenusAdd")}
        </button>
      </div>
      <p className="mt-1 text-sm text-zinc-500">{t("ownerMenusPageHint")}</p>
      {data && !unlocked && menus.length > 1 ? (
        <p className="mt-3 rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-800">
          {t("ownerMenusLockedPlanNote")}
        </p>
      ) : null}

      {loadError ? (
        <p className="mt-6 rounded-xl bg-red-50 px-3 py-3 text-sm text-red-700">
          {t("ownerMenusLoadError")}
        </p>
      ) : null}

      <DndContext
        sensors={sensors}
        collisionDetection={closestCenter}
        modifiers={[restrictToVerticalAxis]}
        onDragEnd={onDragEnd}
      >
      <SortableContext items={menus.map((m) => m.id)} strategy={verticalListSortingStrategy}>
      <ul className="mt-4 flex flex-col gap-2">
        {menus.map((menu) => {
          const readOnly = !unlocked && !menu.is_default;
          const actionsOpen = openActions === menu.id;
          return (
            <SortableMenuRow
              key={menu.id}
              id={menu.id}
              className={`rounded-2xl border px-3 py-2 ${
                menu.is_active ? "border-zinc-200 bg-white" : "border-zinc-200 bg-zinc-50"
              }`}
              renderHandle={(handle) => (
              <div className="flex items-center gap-2">
                {unlocked && menus.length > 1 ? (
                  <button
                    type="button"
                    ref={handle.setActivatorNodeRef}
                    disabled={busy}
                    aria-label={t("ownerMenusDragHandle")}
                    className="flex h-11 w-8 shrink-0 cursor-grab touch-none items-center justify-center rounded-lg text-zinc-400 hover:bg-zinc-100 active:cursor-grabbing disabled:opacity-40"
                    {...handle.attributes}
                    {...handle.listeners}
                  >
                    <GripVertical className="h-5 w-5" aria-hidden />
                  </button>
                ) : null}
                <a
                  href={tenantHref(adminMenuHref(restaurantSlug, menu), locale)}
                  className={`min-w-0 flex-1 py-2 ${menu.is_active ? "text-zinc-900" : "text-zinc-500"}`}
                >
                  <span className="block truncate text-sm font-semibold">{nameOf(menu)}</span>
                  <span className="mt-1 flex flex-wrap gap-1">
                    {menu.is_default ? (
                      <span className="rounded-full bg-zinc-900 px-2 py-0.5 text-[10px] font-semibold text-white">
                        {t("ownerMenusDefaultBadge")}
                      </span>
                    ) : null}
                    <span className="rounded-full bg-sky-100 px-2 py-0.5 text-[10px] font-semibold text-sky-700">
                      {menu.kind === "parallel" ? t("ownerMenusKindExtra") : t("ownerMenusKindMain")}
                    </span>
                    {parseSchedule(menu.schedule) ? (
                      <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">
                        {t("schedBadgeHours")}
                      </span>
                    ) : null}
                    {!menu.is_active ? (
                      <span className="rounded-full bg-zinc-200 px-2 py-0.5 text-[10px] font-semibold text-zinc-600">
                        {t("ownerMenusHiddenBadge")}
                      </span>
                    ) : null}
                    {readOnly ? (
                      <span className="inline-flex items-center gap-0.5 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                        <Lock className="h-3 w-3" aria-hidden />
                        {t("ownerMenusLockedBadge")}
                      </span>
                    ) : null}
                  </span>
                </a>
                <button
                  type="button"
                  aria-label={t("ownerMenusActions")}
                  aria-expanded={actionsOpen}
                  onClick={() => setOpenActions(actionsOpen ? null : menu.id)}
                  className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-zinc-600 hover:bg-zinc-100"
                >
                  <MoreHorizontal className="h-5 w-5" aria-hidden />
                </button>
              </div>
              )}
            >
              {actionsOpen ? (
                <div className="mt-1 flex flex-col border-t border-zinc-100 pt-1 text-sm">
                  <ActionLink href={tenantHref(adminMenuHref(restaurantSlug, menu), locale)}>
                    {t("ownerMenusEdit")}
                  </ActionLink>
                  {unlocked ? (
                    <ActionButton
                      disabled={busy || readOnly}
                      onClick={() => {
                        setDialog({ type: "hours", menu });
                        setOpenActions(null);
                      }}
                    >
                      {t("schedHoursAction")}
                    </ActionButton>
                  ) : null}
                  <ActionButton disabled={busy || readOnly} onClick={() => openRename(menu)}>
                    {t("ownerMenusRename")}
                  </ActionButton>
                  <ActionButton
                    disabled={busy || readOnly || (menu.is_default && menu.is_active)}
                    onClick={() => toggleVisible(menu)}
                    hint={menu.is_default && menu.is_active ? t("ownerMenusHideDefaultHint") : undefined}
                  >
                    {menu.is_active ? t("ownerMenusHide") : t("ownerMenusShow")}
                  </ActionButton>
                  {unlocked ? (
                    <>
                      <ActionButton
                        disabled={busy || (data?.can_add ?? false) === false}
                        onClick={() => {
                          setNames(EMPTY_NAMES);
                          setDialog({ type: "duplicate", menu });
                          setOpenActions(null);
                        }}
                        hint={t("ownerMenusDuplicateHint")}
                      >
                        {t("ownerMenusDuplicate")}
                      </ActionButton>
                      <ActionButton
                        disabled={busy || menu.is_default || !menu.is_active || menu.kind === "parallel"}
                        onClick={() => makeDefault(menu)}
                      >
                        {t("ownerMenusMakeDefault")}
                      </ActionButton>
                      <ActionButton
                        danger
                        disabled={busy || menu.is_default}
                        onClick={() => void remove(menu)}
                        hint={menu.is_default ? t("ownerMenusDeleteDefaultHint") : undefined}
                      >
                        {t("ownerMenusDelete")}
                      </ActionButton>
                    </>
                  ) : null}
                </div>
              ) : null}
            </SortableMenuRow>
          );
        })}
      </ul>
      </SortableContext>
      </DndContext>

      {drafts.length > 0 ? (
        <section className="mt-6 rounded-2xl border border-zinc-200 p-3" aria-labelledby="menu-drafts-title">
          <h2 id="menu-drafts-title" className="text-sm font-bold text-zinc-900">
            {t("ownerMenusDraftsTitle")}
          </h2>
          <p className="mt-1 text-xs text-zinc-500">{t("ownerMenusDraftsHint")}</p>
          <ul className="mt-2 flex flex-col gap-2">
            {drafts.map((draft) => (
              <li key={draft.id} className="flex items-center gap-2 rounded-xl bg-zinc-50 px-3 py-1">
                <span className="min-w-0 flex-1 truncate text-sm font-medium text-zinc-800">
                  {draft.menu_name || t("ownerMenusDraftUntitled")}
                </span>
                <a
                  href={`/start/${draft.id}`}
                  className="inline-flex min-h-[44px] items-center px-2 text-sm font-semibold text-zinc-900 underline"
                >
                  {t("ownerMenusDraftContinue")}
                </a>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void removeDraft(draft)}
                  className="inline-flex min-h-[44px] items-center px-2 text-sm font-semibold text-red-700 underline disabled:opacity-50"
                >
                  {t("ownerMenusDraftDelete")}
                </button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {unlocked && data ? (
        <section className="mt-6 rounded-2xl border border-zinc-200 p-3">
          <label htmlFor="menu-timezone" className="block text-sm font-bold text-zinc-900">
            {t("schedTimezoneLabel")}
          </label>
          <p className="mt-1 text-xs text-zinc-500">{t("schedTimezoneHint")}</p>
          <select
            id="menu-timezone"
            value={data.timezone}
            disabled={busy}
            onChange={(event) => {
              const next = event.target.value;
              void run(() => setRestaurantTimezone(restaurantSlug, next));
            }}
            className="mt-2 min-h-[44px] w-full rounded-lg border border-zinc-300 bg-white px-3 text-sm text-zinc-900"
          >
            {timezoneOptions(data.timezone).map((zone) => (
              <option key={zone} value={zone}>
                {zone.replaceAll("_", " ")}
              </option>
            ))}
          </select>
        </section>
      ) : null}

      <Modal open={dialog !== null} onBackdropPointerDown={() => setDialog(null)} ariaLabel={t("ownerMenusAddTitle")}>
        <div dir={isRtl ? "rtl" : "ltr"} lang={locale} className="text-start">
          {dialog?.type === "locked" ? (
            <>
              <h2 className="flex items-center gap-2 text-lg font-bold text-zinc-900">
                <Lock className="h-5 w-5" aria-hidden />
                {t("ownerMenusLockedTitle")}
              </h2>
              <p className="mt-2 text-sm leading-5 text-zinc-600">{t("ownerMenusLockedBody")}</p>
              <button
                type="button"
                onClick={() => setDialog(null)}
                className="mt-5 min-h-[44px] w-full rounded-full bg-zinc-900 text-sm font-semibold text-white"
              >
                {t("ownerMenusLockedClose")}
              </button>
            </>
          ) : dialog?.type === "hours" ? (
            <ScheduleEditor
              menu={{ ...dialog.menu, label: nameOf(dialog.menu) }}
              menus={menus.map((m) => ({ ...m, label: nameOf(m) }))}
              locale={locale}
              busy={busy}
              onSave={(schedule) => saveHours(dialog.menu, schedule)}
              onCancel={() => setDialog(null)}
            />
          ) : dialog ? (
            <>
              <h2 className="text-lg font-bold text-zinc-900">
                {dialog.type === "add"
                  ? t("ownerMenusAddTitle")
                  : dialog.type === "rename"
                    ? t("ownerMenusRenameTitle")
                    : t("ownerMenusDuplicateTitle")}
              </h2>
              {dialog.type === "duplicate" ? (
                <p className="mt-1 text-sm text-zinc-500">{t("ownerMenusDuplicateHint")}</p>
              ) : null}
              {languages.map((code, index) => (
                <label
                  key={code}
                  className={`${index === 0 ? "mt-4" : "mt-3"} block text-sm font-medium text-zinc-700`}
                >
                  {getUiTemplate(
                    code === defaultLanguage ? "ownerMenusNameIn" : "ownerMenusNameInOptional",
                    locale,
                    { language: localeNativeName(code) },
                  )}
                  <input
                    value={names[code] ?? ""}
                    onChange={(event) => setNames({ ...names, [code]: event.target.value })}
                    dir={isRtlLocale(code) ? "rtl" : "ltr"}
                    maxLength={80}
                    className="mt-1 block min-h-[44px] w-full rounded-xl border border-zinc-300 px-3 text-base"
                  />
                </label>
              ))}

              {dialog.type === "add" ? (
                <fieldset className="mt-4">
                  <legend className="text-sm font-medium text-zinc-700">{t("ownerMenusAddKindLabel")}</legend>
                  <div className="mt-2 grid gap-2">
                    <KindCard
                      selected={kind === "rotation"}
                      onSelect={() => setKind("rotation")}
                      title={t("ownerMenusKindRotationTitle")}
                      body={t("ownerMenusKindRotationBody")}
                      note={kind === "rotation" ? t("ownerMenusKindRotationNote") : undefined}
                    />
                    <KindCard
                      selected={kind === "parallel"}
                      onSelect={() => setKind("parallel")}
                      title={t("ownerMenusKindParallelTitle")}
                      body={t("ownerMenusKindParallelBody")}
                    />
                  </div>
                </fieldset>
              ) : null}

              {dialog.type === "add" ? (
                <div className="mt-4 rounded-xl bg-zinc-50 p-3">
                  <button
                    type="button"
                    onClick={addFromPhoto}
                    className="min-h-[44px] w-full rounded-full border border-zinc-300 bg-white text-sm font-semibold text-zinc-800"
                  >
                    {t("ownerMenusFromPhoto")}
                  </button>
                  <p className="mt-1 text-xs text-zinc-500">{t("ownerMenusFromPhotoHint")}</p>
                </div>
              ) : null}

              <div className={`mt-5 flex gap-2 ${isRtl ? "flex-row-reverse" : ""}`}>
                <button
                  type="button"
                  onClick={() => setDialog(null)}
                  className="min-h-[44px] flex-1 rounded-full border border-zinc-300 bg-white text-sm font-semibold text-zinc-800"
                >
                  {t("ownerMenusCancel")}
                </button>
                <button
                  type="button"
                  onClick={submitDialog}
                  className="min-h-[44px] flex-1 rounded-full bg-zinc-900 text-sm font-semibold text-white"
                >
                  {dialog.type === "add"
                    ? t("ownerMenusAddCreate")
                    : dialog.type === "rename"
                      ? t("ownerMenusSave")
                      : t("ownerMenusDuplicate")}
                </button>
              </div>
            </>
          ) : null}
        </div>
      </Modal>
    </main>
  );
}

type DragHandle = {
  setActivatorNodeRef: (element: HTMLElement | null) => void;
  attributes: ReturnType<typeof useSortable>["attributes"];
  listeners: ReturnType<typeof useSortable>["listeners"];
};

/** A list row that can be dragged by its handle (touch, mouse and keyboard). */
function SortableMenuRow({
  id,
  className,
  renderHandle,
  children,
}: {
  id: string;
  className: string;
  renderHandle: (handle: DragHandle) => React.ReactNode;
  children?: React.ReactNode;
}) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } =
    useSortable({ id });
  return (
    <li
      ref={setNodeRef}
      style={{
        transform: CSS.Transform.toString(transform),
        transition,
        opacity: isDragging ? 0.6 : 1,
        position: "relative",
        zIndex: isDragging ? 10 : undefined,
      }}
      className={className}
    >
      {renderHandle({ setActivatorNodeRef, attributes, listeners })}
      {children}
    </li>
  );
}

function ActionLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} className="min-h-[44px] rounded-lg px-2 py-3 text-start font-medium text-zinc-800 hover:bg-zinc-100">
      {children}
    </a>
  );
}

function ActionButton({
  children,
  onClick,
  disabled,
  danger,
  hint,
}: {
  children: React.ReactNode;
  onClick: () => void;
  disabled?: boolean;
  danger?: boolean;
  hint?: string;
}) {
  return (
    <div>
      <button
        type="button"
        onClick={onClick}
        disabled={disabled}
        className={`min-h-[44px] w-full rounded-lg px-2 py-3 text-start font-medium hover:bg-zinc-100 disabled:opacity-40 disabled:hover:bg-transparent ${
          danger ? "text-red-600" : "text-zinc-800"
        }`}
      >
        {children}
      </button>
      {hint && disabled ? <p className="px-2 pb-2 text-xs text-zinc-500">{hint}</p> : null}
    </div>
  );
}

function KindCard({
  selected,
  onSelect,
  title,
  body,
  note,
}: {
  selected: boolean;
  onSelect: () => void;
  title: string;
  body: string;
  note?: string;
}) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      onClick={onSelect}
      className={`rounded-2xl border-2 px-3 py-3 text-start ${
        selected ? "border-zinc-900 bg-zinc-50" : "border-zinc-200 bg-white"
      }`}
    >
      <span className="block text-sm font-bold text-zinc-900">{title}</span>
      <span className="mt-1 block text-xs leading-5 text-zinc-600">{body}</span>
      {note ? <span className="mt-2 block rounded-lg bg-amber-50 px-2 py-1 text-xs text-amber-800">{note}</span> : null}
    </button>
  );
}
