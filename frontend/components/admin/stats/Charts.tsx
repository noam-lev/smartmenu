/** Single-series bar charts in one hue; every value is also readable as text. */

const BAR = "#2a78d6";

/** Vertical bars over time. The peak is labelled; each bar names itself on hover and focus. */
export function Columns({ points, label }: { points: { x: string; y: number }[]; label: string }) {
  const max = Math.max(1, ...points.map((p) => p.y));
  return (
    <figure dir="ltr" className="mt-3">
      <p className="text-xs tabular-nums text-zinc-500">{Math.max(0, ...points.map((p) => p.y))}</p>
      <ul aria-label={label} className="flex h-32 items-end gap-0.5 border-b border-zinc-200">
        {points.map((p) => (
          <li key={p.x} tabIndex={0} aria-label={`${p.x}: ${p.y}`} className="group relative flex h-full flex-1 items-end justify-center">
            <span aria-hidden className="block w-full max-w-6 rounded-t group-hover:opacity-70 group-focus:opacity-70"
              style={{ height: `${(p.y / max) * 100}%`, minHeight: p.y ? 2 : 0, background: BAR }} />
            <span aria-hidden className="pointer-events-none absolute -top-5 z-10 hidden whitespace-nowrap rounded bg-zinc-900 px-2 py-1 text-xs text-white group-hover:block group-focus:block">
              {p.x}: {p.y}
            </span>
          </li>
        ))}
      </ul>
      <figcaption className="mt-1 flex justify-between text-xs tabular-nums text-zinc-500">
        <span>{points[0]?.x}</span>
        <span>{points.at(-1)?.x}</span>
      </figcaption>
    </figure>
  );
}

/** Ranked horizontal bars: name, value, and a bar showing its share of the largest. */
export function Bars({ rows }: { rows: { id: string; name: string; value: number; note?: string }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="mt-3 space-y-2">
      {rows.map((r) => (
        <li key={r.id} className="text-sm">
          <div className="flex justify-between gap-3">
            <span className="min-w-0 truncate text-zinc-900">{r.name}</span>
            <span className="shrink-0 tabular-nums text-zinc-600">{r.value}{r.note ? ` · ${r.note}` : ""}</span>
          </div>
          <div className="mt-1 h-2 rounded bg-zinc-100">
            <div className="h-full rounded" style={{ width: `${(r.value / max) * 100}%`, background: BAR }} />
          </div>
        </li>
      ))}
    </ul>
  );
}
