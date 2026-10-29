"use client";

import { motion } from "framer-motion";

import { cn } from "@/lib/cn";

import { IconAlert, IconCheck, IconSpinner } from "./icons";

export type StepStatus = "pending" | "active" | "done" | "error" | "skipped";
export type Step = { id: string; label: string; detail?: string; status: StepStatus };

type Props = {
  steps: Step[];
  /** 0-100; shows an overall bar above the steps when given. */
  progress?: number;
  label?: string;
  orientation?: "horizontal" | "vertical";
  className?: string;
};

const WORD: Record<StepStatus, string> = {
  pending: "not started",
  active: "in progress",
  done: "done",
  error: "failed",
  skipped: "skipped",
};

function Dot({ status }: { status: StepStatus }) {
  const base = "relative flex size-8 shrink-0 items-center justify-center rounded-full border text-xs font-semibold";
  if (status === "done")
    return (
      <span className={cn(base, "border-transparent bg-success text-white")}>
        <IconCheck size={16} />
      </span>
    );
  if (status === "error")
    return (
      <span className={cn(base, "border-transparent bg-danger text-white")}>
        <IconAlert size={16} />
      </span>
    );
  if (status === "active")
    return (
      <span className={cn(base, "border-accent bg-accent-soft text-accent")}>
        <IconSpinner size={16} />
      </span>
    );
  return (
    <span className={cn(base, "border-edge bg-[var(--glass)] text-subtle", status === "skipped" && "border-dashed")} />
  );
}

/** Pipeline stages with a live overall bar. Screen readers get the bar value and each step's state in words. */
export function ProgressSteps({ steps, progress, label = "Progress", orientation = "horizontal", className }: Props) {
  const vertical = orientation === "vertical";
  return (
    <div className={cn("flex flex-col gap-4", className)}>
      {progress !== undefined && (
        <div className="flex items-center gap-3">
          <div
            role="progressbar"
            aria-label={label}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(progress)}
            className="h-2.5 flex-1 overflow-hidden rounded-full bg-[var(--glass)] ring-1 ring-edge"
          >
            <motion.div
              className="h-full rounded-full bg-gradient-to-r from-accent to-info"
              initial={false}
              animate={{ width: `${Math.max(0, Math.min(100, progress))}%` }}
              transition={{ type: "spring", stiffness: 120, damping: 24 }}
            />
          </div>
          <span className="w-11 text-right text-sm text-muted tabular-nums">{Math.round(progress)}%</span>
        </div>
      )}
      <ol className={cn("flex gap-3", vertical ? "flex-col" : "flex-wrap sm:flex-nowrap")}>
        {steps.map((s, i) => (
          <li
            key={s.id}
            aria-current={s.status === "active" ? "step" : undefined}
            className={cn("flex min-w-0 items-start gap-3", !vertical && "flex-1")}
          >
            <Dot status={s.status} />
            <div className="min-w-0 pt-1">
              <p
                className={cn(
                  "text-sm font-medium",
                  s.status === "pending" || s.status === "skipped" ? "text-muted" : "text-fg",
                )}
              >
                {s.label}
                <span className="sr-only">: {WORD[s.status]}</span>
              </p>
              {s.detail && s.detail !== s.label && (
                <p className="truncate text-xs text-muted" title={s.detail}>
                  {s.detail}
                </p>
              )}
            </div>
            {!vertical && i < steps.length - 1 && (
              <span className="mt-4 hidden h-px flex-1 bg-edge sm:block" aria-hidden="true" />
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}
