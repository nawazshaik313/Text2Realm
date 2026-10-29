"use client";

import { motion } from "framer-motion";
import { useId, useRef, useState } from "react";

import { cn } from "@/lib/cn";

export type TabItem = { id: string; label: string; badge?: React.ReactNode; content?: React.ReactNode };

type Props = {
  tabs: TabItem[];
  /** Controlled: pass value + onChange. Uncontrolled: defaultValue. */
  value?: string;
  defaultValue?: string;
  onChange?: (id: string) => void;
  label: string;
  className?: string;
};

/** WAI-ARIA tabs: arrow keys / Home / End move between tabs, the panel follows. */
export function Tabs({ tabs, value, defaultValue, onChange, label, className }: Props) {
  const [inner, setInner] = useState(defaultValue ?? tabs[0]?.id);
  const current = value ?? inner;
  const base = useId();
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});

  const select = (id: string, focus = false) => {
    if (value === undefined) setInner(id);
    onChange?.(id);
    if (focus) refs.current[id]?.focus();
  };

  const onKey = (e: React.KeyboardEvent, i: number) => {
    const n = tabs.length;
    const to = { ArrowRight: (i + 1) % n, ArrowLeft: (i - 1 + n) % n, Home: 0, End: n - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    select(tabs[to].id, true);
  };

  const active = tabs.find((t) => t.id === current);
  return (
    <div className={className}>
      <div
        role="tablist"
        aria-label={label}
        className="inline-flex max-w-full gap-1 overflow-x-auto rounded-2xl p-1 glass-subtle"
      >
        {tabs.map((t, i) => {
          const selected = t.id === current;
          return (
            <button
              key={t.id}
              ref={(el) => {
                refs.current[t.id] = el;
              }}
              role="tab"
              id={`${base}-tab-${t.id}`}
              aria-selected={selected}
              aria-controls={`${base}-panel-${t.id}`}
              tabIndex={selected ? 0 : -1}
              onClick={() => select(t.id)}
              onKeyDown={(e) => onKey(e, i)}
              className={cn(
                "relative flex shrink-0 items-center gap-2 rounded-xl px-3.5 py-1.5 text-sm font-medium focus-ring",
                selected ? "text-fg" : "text-muted hover:text-fg",
              )}
            >
              {selected && (
                <motion.span
                  layoutId={`${base}-indicator`}
                  className="absolute inset-0 rounded-xl glass-strong"
                  transition={{ type: "spring", stiffness: 420, damping: 34 }}
                  aria-hidden="true"
                />
              )}
              <span className="relative">{t.label}</span>
              {t.badge && <span className="relative">{t.badge}</span>}
            </button>
          );
        })}
      </div>
      {active?.content !== undefined && (
        <div
          role="tabpanel"
          id={`${base}-panel-${active.id}`}
          aria-labelledby={`${base}-tab-${active.id}`}
          tabIndex={0}
          className="mt-4 rounded-2xl focus-ring"
        >
          {active.content}
        </div>
      )}
    </div>
  );
}
