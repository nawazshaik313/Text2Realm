"use client";

import { useState } from "react";

type Day = { date: string; count: number };

const fmt = (d: string, long = false) =>
  new Date(d + "T12:00:00").toLocaleDateString(
    undefined,
    long ? { weekday: "short", day: "numeric", month: "short" } : { day: "numeric" },
  );

/** Single-series column chart (videos per day). Hover or focus a column for its value; the table is the text view. */
export function DailyBars({ days, title }: { days: Day[]; title: string }) {
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(1, ...days.map((d) => d.count));
  const top = max <= 4 ? max : Math.ceil(max / 2) * 2;
  return (
    <figure className="flex flex-col gap-3">
      <figcaption className="font-semibold">{title}</figcaption>
      <div className="relative flex h-44 gap-3">
        <div
          className="flex flex-col justify-between pb-6 text-right text-xs text-muted tabular-nums"
          aria-hidden="true"
        >
          <span>{top}</span>
          <span>0</span>
        </div>
        <div
          className="relative flex flex-1 items-end gap-[2px] border-b border-[var(--grid)] pb-0"
          onMouseLeave={() => setHover(null)}
        >
          <span className="absolute inset-x-0 top-0 border-t border-dashed border-[var(--grid)]" aria-hidden="true" />
          {days.map((d, i) => (
            <div
              key={d.date}
              tabIndex={0}
              role="img"
              aria-label={`${fmt(d.date, true)}: ${d.count} video${d.count === 1 ? "" : "s"}`}
              onMouseEnter={() => setHover(i)}
              onFocus={() => setHover(i)}
              onBlur={() => setHover(null)}
              className="group relative flex h-full flex-1 flex-col justify-end rounded-sm focus-ring"
            >
              <div
                className="w-full rounded-t-[4px] bg-[var(--series-1)] transition-opacity"
                style={{
                  height: `${(d.count / top) * 100}%`,
                  minHeight: d.count ? 3 : 0,
                  opacity: hover === null || hover === i ? 1 : 0.45,
                }}
              />
              <span
                className="absolute -bottom-6 left-1/2 -translate-x-1/2 text-[10px] text-muted tabular-nums"
                aria-hidden="true"
              >
                {(days.length - 1 - i) % 3 === 0 ? fmt(d.date) : "" /* every third day, counted back from today */}
              </span>
              {hover === i && (
                <div
                  className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-2 -translate-x-1/2 rounded-xl px-3 py-1.5 text-xs whitespace-nowrap glass-strong"
                  aria-hidden="true"
                >
                  <span className="text-muted">{fmt(d.date, true)}</span> ·{" "}
                  <span className="font-semibold">{d.count}</span> video{d.count === 1 ? "" : "s"}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
      <details className="mt-4 text-sm">
        <summary className="cursor-pointer text-muted">Show as table</summary>
        <table className="mt-2 w-full text-left tabular-nums">
          <thead className="text-xs text-muted">
            <tr>
              <th className="py-1">Day</th>
              <th className="text-right">Videos</th>
            </tr>
          </thead>
          <tbody>
            {days.map((d) => (
              <tr key={d.date} className="border-t border-edge">
                <td className="py-1">{fmt(d.date, true)}</td>
                <td className="text-right">{d.count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
