"use client";

import { Clock, Plus, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";

import {
  PRESET_WINDOWS,
  type Schedule,
  type ScheduleWindow,
  type ScheduledMenu,
  cleanSchedule,
  coversWholeWeek,
  dayRuns,
  minutesOf,
  overlappingMenus,
  parseSchedule,
  resolveAt,
} from "../../../lib/menuSchedule";
import type { Locale } from "../../../types/menu";
import { type UiMessageKey, getUiMessage, getUiTemplate } from "../../../utils/i18n";

export type EditableMenu = ScheduledMenu & { label: string };

type Props = {
  menu: EditableMenu;
  /** All menus of the restaurant (including this one), in list order. */
  menus: EditableMenu[];
  locale: Locale;
  busy: boolean;
  onSave: (schedule: Schedule | null) => void;
  onCancel: () => void;
};

const SUNDAY = new Date(2023, 0, 1);

function dayName(day: number, locale: Locale, style: "long" | "short"): string {
  const date = new Date(SUNDAY.getTime() + day * 86_400_000);
  return date.toLocaleDateString(locale === "he" ? "he-IL" : "en-US", { weekday: style });
}

/** Plain-language sentence for one window, e.g. "Sunday to Thursday, 12:00–17:00". */
function describeWindow(w: ScheduleWindow, locale: Locale): string {
  const t = (key: UiMessageKey, vars: Record<string, string> = {}) =>
    getUiTemplate(key, locale, vars);
  let days: string;
  if (w.days.length === 7) {
    days = getUiMessage("schedEveryDay", locale);
  } else if (w.days.length === 0) {
    days = getUiMessage("schedNoDays", locale);
  } else {
    days = dayRuns(w.days)
      .map(([from, to]) =>
        from === to
          ? dayName(from, locale, "long")
          : to === from + 1
            ? `${dayName(from, locale, "long")}, ${dayName(to, locale, "long")}`
            : t("schedDaysTo", { from: dayName(from, locale, "long"), to: dayName(to, locale, "long") }),
      )
      .join(" · ");
  }
  const hours =
    w.start === w.end
      ? getUiMessage("schedFullDay", locale)
      : `${w.start}–${w.end}${
          minutesOf(w.end) < minutesOf(w.start) ? ` ${getUiMessage("schedNextDay", locale)}` : ""
        }`;
  return `${days}, ${hours}`;
}

export default function ScheduleEditor({ menu, menus, locale, busy, onSave, onCancel }: Props) {
  const t = (key: UiMessageKey) => getUiMessage(key, locale);
  const tt = (key: UiMessageKey, vars: Record<string, string>) => getUiTemplate(key, locale, vars);
  const isRotation = menu.kind === "rotation";

  const initial = parseSchedule(menu.schedule);
  const [useHours, setUseHours] = useState<boolean>(initial !== null);
  const [windows, setWindows] = useState<ScheduleWindow[]>(initial?.windows ?? []);
  const [testDay, setTestDay] = useState(new Date().getDay());
  const [testTime, setTestTime] = useState("12:00");
  const [error, setError] = useState(false);

  const draft: Schedule | null = useMemo(
    () => (useHours ? cleanSchedule({ version: 1, windows }) : null),
    [useHours, windows],
  );

  const others = menus.filter((m) => m.slug !== menu.slug);
  const overlaps = useMemo(
    () => (isRotation && draft ? overlappingMenus(draft, others) : []),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [draft, isRotation, menus],
  );
  const overlapNames = overlaps
    .map((slug) => menus.find((m) => m.slug === slug)?.label ?? slug)
    .join(", ");

  const testMenus = menus.map((m) => (m.slug === menu.slug ? { ...m, schedule: draft } : m));
  const testMinute = minutesOf(testTime);
  const testResult = isRotation
    ? resolveAt(testMenus, testDay, testMinute)
    : null;
  const parallelShown = !draft
    ? true
    : draft.windows.some((w) => resolveAtWindow(w, testDay, testMinute));

  const update = (index: number, patch: Partial<ScheduleWindow>) =>
    setWindows((prev) => prev.map((w, i) => (i === index ? { ...w, ...patch } : w)));

  const toggleDay = (index: number, day: number) => {
    const w = windows[index];
    update(index, {
      days: w.days.includes(day) ? w.days.filter((d) => d !== day) : [...w.days, day],
    });
  };

  const addWindow = (preset?: { start: string; end: string }) => {
    setUseHours(true);
    setWindows((prev) => [
      ...prev,
      { days: [0, 1, 2, 3, 4, 5, 6], start: preset?.start ?? "09:00", end: preset?.end ?? "17:00" },
    ]);
  };

  const save = () => {
    if (useHours && (!draft || draft.windows.length === 0)) {
      setError(true);
      return;
    }
    onSave(draft);
  };

  const noHoursLabel = isRotation ? t("schedModeNeverRotation") : t("schedModeAlwaysParallel");

  return (
    <div className="text-start">
      <h2 className="flex items-center gap-2 text-lg font-bold text-zinc-900">
        <Clock className="h-5 w-5" aria-hidden />
        {tt("schedTitle", { name: menu.label })}
      </h2>
      <p className="mt-2 text-sm leading-5 text-zinc-600">
        {isRotation ? t("schedIntroRotation") : t("schedIntroParallel")}
      </p>

      <section className="mt-4 rounded-2xl border border-zinc-200 p-3">
        <h3 className="text-sm font-bold text-zinc-900">{t("schedStep1")}</h3>
        <div className="mt-2 flex flex-col gap-2">
          {[
            { value: false, label: noHoursLabel },
            { value: true, label: t("schedModeHours") },
          ].map((option) => (
            <label
              key={String(option.value)}
              className={`flex min-h-[44px] cursor-pointer items-center gap-2 rounded-xl border px-3 text-sm ${
                useHours === option.value ? "border-zinc-900 bg-zinc-50 font-semibold" : "border-zinc-200"
              }`}
            >
              <input
                type="radio"
                name="sched-mode"
                checked={useHours === option.value}
                onChange={() => {
                  setUseHours(option.value);
                  setError(false);
                  if (option.value && windows.length === 0) addWindow();
                }}
              />
              {option.label}
            </label>
          ))}
        </div>
      </section>

      {useHours ? (
        <section className="mt-3 rounded-2xl border border-zinc-200 p-3">
          <h3 className="text-sm font-bold text-zinc-900">{t("schedStep2")}</h3>
          <p className="mt-1 text-xs leading-4 text-zinc-500">{t("schedStep2Help")}</p>

          <ul className="mt-3 flex flex-col gap-3">
            {windows.map((w, index) => (
              <li key={index} className="rounded-xl bg-zinc-50 p-3">
                <div className="flex items-start justify-between gap-2">
                  <p className="text-sm font-semibold text-zinc-900">{describeWindow(w, locale)}</p>
                  <button
                    type="button"
                    aria-label={t("schedRemoveWindow")}
                    onClick={() => setWindows((prev) => prev.filter((_, i) => i !== index))}
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-zinc-500 hover:bg-zinc-200"
                  >
                    <Trash2 className="h-4 w-4" aria-hidden />
                  </button>
                </div>
                <div className="mt-2 flex flex-nowrap gap-1" role="group" aria-label={t("schedDaysLabel")}>
                  {[0, 1, 2, 3, 4, 5, 6].map((day) => {
                    const on = w.days.includes(day);
                    return (
                      <button
                        key={day}
                        type="button"
                        aria-pressed={on}
                        onClick={() => toggleDay(index, day)}
                        className={`min-h-[40px] min-w-0 flex-1 rounded-lg text-xs font-semibold ${
                          on ? "bg-zinc-900 text-white" : "bg-white text-zinc-600 ring-1 ring-zinc-200"
                        }`}
                      >
                        {dayName(day, locale, "short")}
                      </button>
                    );
                  })}
                </div>
                <div className="mt-2 flex gap-3">
                  <label className="flex flex-1 flex-col gap-1 text-xs text-zinc-600">
                    {t("schedWindowStart")}
                    <input
                      type="time"
                      value={w.start}
                      onChange={(e) => e.target.value && update(index, { start: e.target.value })}
                      className="min-h-[44px] rounded-lg border border-zinc-300 bg-white px-2 text-sm text-zinc-900"
                    />
                  </label>
                  <label className="flex flex-1 flex-col gap-1 text-xs text-zinc-600">
                    {t("schedWindowEnd")}
                    <input
                      type="time"
                      value={w.end}
                      onChange={(e) => e.target.value && update(index, { end: e.target.value })}
                      className="min-h-[44px] rounded-lg border border-zinc-300 bg-white px-2 text-sm text-zinc-900"
                    />
                  </label>
                </div>
              </li>
            ))}
          </ul>

          <div className="mt-3 flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => addWindow()}
              className="inline-flex min-h-[40px] items-center gap-1 rounded-full border border-zinc-300 px-3 text-sm font-semibold text-zinc-800"
            >
              <Plus className="h-4 w-4" aria-hidden />
              {t("schedAddWindow")}
            </button>
            <span className="text-xs text-zinc-500">{t("schedPresetsLabel")}</span>
            {PRESET_WINDOWS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                onClick={() => addWindow(preset)}
                className="min-h-[40px] rounded-full bg-zinc-100 px-3 text-xs font-semibold text-zinc-700"
              >
                {t(
                  preset.id === "morning"
                    ? "schedPresetMorning"
                    : preset.id === "noon"
                      ? "schedPresetNoon"
                      : "schedPresetEvening",
                )}
              </button>
            ))}
          </div>

          {overlaps.length > 0 ? (
            <p className="mt-3 rounded-xl bg-amber-50 p-3 text-xs leading-5 text-amber-900">
              {tt("schedOverlapWarn", { names: overlapNames })}
            </p>
          ) : null}
          {isRotation && draft && draft.windows.length > 0 && !coversWholeWeek(draft) ? (
            <p className="mt-2 rounded-xl bg-sky-50 p-3 text-xs leading-5 text-sky-900">
              {t("schedGapNote")}
            </p>
          ) : null}
          {error ? (
            <p role="alert" className="mt-2 text-xs font-semibold text-red-700">
              {t("schedErrorNoWindows")}
            </p>
          ) : null}
        </section>
      ) : null}

      <section className="mt-3 rounded-2xl border border-emerald-200 bg-emerald-50 p-3">
        <h3 className="text-sm font-bold text-emerald-900">{t("schedTestTitle")}</h3>
        <div className="mt-2 flex gap-2">
          <select
            value={testDay}
            onChange={(e) => setTestDay(Number(e.target.value))}
            aria-label={t("schedTestDay")}
            className="min-h-[44px] flex-1 rounded-lg border border-emerald-300 bg-white px-2 text-sm"
          >
            {[0, 1, 2, 3, 4, 5, 6].map((day) => (
              <option key={day} value={day}>
                {dayName(day, locale, "long")}
              </option>
            ))}
          </select>
          <input
            type="time"
            value={testTime}
            onChange={(e) => e.target.value && setTestTime(e.target.value)}
            aria-label={t("schedTestTime")}
            className="min-h-[44px] rounded-lg border border-emerald-300 bg-white px-2 text-sm"
          />
        </div>
        <p className="mt-2 text-sm font-semibold text-emerald-900">
          {isRotation
            ? tt("schedTestResult", { name: testResult ? testMenus.find((m) => m.slug === testResult.slug)?.label ?? "" : "—" })
            : parallelShown
              ? t("schedTestTabShown")
              : t("schedTestTabHidden")}
        </p>
      </section>

      <div className="mt-5 flex gap-2">
        <button
          type="button"
          onClick={onCancel}
          className="min-h-[44px] flex-1 rounded-full border border-zinc-300 text-sm font-semibold text-zinc-800"
        >
          {t("ownerMenusCancel")}
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={save}
          className="min-h-[44px] flex-1 rounded-full bg-zinc-900 text-sm font-semibold text-white disabled:opacity-50"
        >
          {t("schedSave")}
        </button>
      </div>
    </div>
  );
}

function resolveAtWindow(w: ScheduleWindow, day: number, minute: number): boolean {
  const start = minutesOf(w.start);
  const end = minutesOf(w.end);
  if (end > start) return w.days.includes(day) && minute >= start && minute < end;
  return (
    (w.days.includes(day) && minute >= start) || (w.days.includes((day + 6) % 7) && minute < end)
  );
}
