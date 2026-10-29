"use client";

import { useState } from "react";

export type Part = { key: string; label: string; value: number; color: string };

/** Part-to-whole as one horizontal stacked bar. Identity is never colour alone: a legend with names, counts and
 *  shares sits under the bar (direct labels), each segment has a tooltip, and the table is the text view. */
export function ShareBar({ parts, title, unit }: { parts: Part[]; title: string; unit: string }) {
  const [hover, setHover] = useState<string | null>(null);
  const total = parts.reduce((a, p) => a + p.value, 0);
  const shown = parts.filter((p) => p.value > 0);
  const pct = (v: number) => (total ? Math.round((v / total) * 100) : 0);
  return (
    <figure className="flex flex-col gap-4">
      <figcaption className="font-semibold">{title}</figcaption>
      {total === 0 ? (
        <p className="text-sm text-muted">Nothing yet.</p>
      ) : (
        <div className="relative flex h-6 gap-[2px]" onMouseLeave={() => setHover(null)}>
          {shown.map((p, i) => (
            <div
              key={p.key}
              tabIndex={0}
              role="img"
              aria-label={`${p.label}: ${p.value} ${unit} (${pct(p.value)}%)`}
              onMouseEnter={() => setHover(p.key)}
              onFocus={() => setHover(p.key)}
              onBlur={() => setHover(null)}
              className="relative h-full focus-ring transition-opacity"
              style={{
                width: `${(p.value / total) * 100}%`,
                minWidth: 6,
                background: p.color,
                borderRadius: `${i === 0 ? 4 : 0}px ${i === shown.length - 1 ? 4 : 0}px ${i === shown.length - 1 ? 4 : 0}px ${i === 0 ? 4 : 0}px`,
                opacity: hover === null || hover === p.key ? 1 : 0.45,
              }}
            >
              {hover === p.key && (
                <div
                  className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-2 -translate-x-1/2 rounded-xl px-3 py-1.5 text-xs whitespace-nowrap glass-strong"
                  aria-hidden="true"
                >
                  {p.label} · <span className="font-semibold">{p.value}</span> {unit} · {pct(p.value)}%
                </div>
              )}
            </div>
          ))}
        </div>
      )}
      <ul className="flex flex-wrap gap-x-5 gap-y-2 text-sm" aria-label="Legend">
        {parts.map((p) => (
          <li key={p.key} className="flex items-center gap-2">
            <span className="size-3 rounded-[3px]" style={{ background: p.color }} aria-hidden="true" />
            <span>{p.label}</span>
            <span className="text-muted tabular-nums">
              {p.value} · {pct(p.value)}%
            </span>
          </li>
        ))}
      </ul>
      <details className="text-sm">
        <summary className="cursor-pointer text-muted">Show as table</summary>
        <table className="mt-2 w-full text-left tabular-nums">
          <thead className="text-xs text-muted">
            <tr>
              <th className="py-1">Made by</th>
              <th className="text-right">{unit}</th>
              <th className="text-right">Share</th>
            </tr>
          </thead>
          <tbody>
            {parts.map((p) => (
              <tr key={p.key} className="border-t border-edge">
                <td className="py-1">{p.label}</td>
                <td className="text-right">{p.value}</td>
                <td className="text-right">{pct(p.value)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
