"use client";

import { motion } from "framer-motion";
import { useMemo } from "react";

import { Badge, IconCheck, ProgressSteps } from "@/components/ui";
import { cn } from "@/lib/cn";
import type { ProgressEvent, Video } from "@/lib/types";

import { stepsFrom } from "./steps";

type SceneState = { planned?: string; voiced: boolean; rendered: boolean; planning: boolean };
const BY: Record<string, string> = { qwen: "Qwen", claude: "Claude", fallback_layout: "Simple layout" };

/** Live pipeline: the five stages, then one tile per scene that fills in as it is planned (and by which model),
 *  voiced and rendered. Everything comes from the same progress events the backend stores. */
export function Pipeline({ video, events }: { video: Video; events: ProgressEvent[] }) {
  const steps = useMemo(() => stepsFrom(events, video), [events, video]);
  const scenes = useMemo(() => {
    let total = 0;
    const s: Record<number, SceneState> = {};
    const at = (i: number) => (s[i] ??= { voiced: false, rendered: false, planning: false });
    for (const e of events) {
      if (typeof e.total === "number" && ["scene", "voice", "render"].includes(e.stage))
        total = Math.max(total, e.total);
      if (typeof e.scenes === "number" && e.stage === "story") total = Math.max(total, e.scenes);
      const i = typeof e.index === "number" ? e.index : -1;
      if (i < 1) continue;
      if (e.stage === "scene") {
        if (e.status === "done") Object.assign(at(i), { planned: e.made_by ?? "qwen", planning: false });
        else at(i).planning = true;
      }
      if (e.stage === "voice") for (let j = 1; j <= i; j++) at(j).voiced = true;
      if (e.stage === "render") for (let j = 1; j <= i; j++) at(j).rendered = true;
    }
    return Array.from({ length: total }, (_, k) => s[k + 1] ?? { voiced: false, rendered: false, planning: false });
  }, [events]);

  return (
    <div className="flex flex-col gap-6">
      <ProgressSteps steps={steps} progress={video.progress} label="Making the video" />
      {scenes.length > 0 && (
        <div>
          <h2 className="mb-2 text-sm font-medium text-muted">Scenes</h2>
          <ol className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
            {scenes.map((s, i) => {
              const parts = [
                { label: "Planned", done: !!s.planned },
                { label: "Voice", done: s.voiced },
                { label: "Rendered", done: s.rendered },
              ];
              const finished = parts.every((p) => p.done);
              return (
                <motion.li
                  key={i}
                  layout
                  initial={{ opacity: 0, scale: 0.96 }}
                  animate={{ opacity: 1, scale: 1 }}
                  className={cn(
                    "flex flex-col gap-2 rounded-2xl p-3 glass-subtle",
                    s.planning && "ring-2 ring-accent/60",
                  )}
                  aria-label={`Scene ${i + 1}: ${parts.map((p) => `${p.label} ${p.done ? "done" : "not yet"}`).join(", ")}${s.planned ? `, planned by ${BY[s.planned] ?? s.planned}` : ""}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium">Scene {i + 1}</span>
                    {finished ? (
                      <IconCheck size={16} className="text-success" />
                    ) : s.planning ? (
                      <span className="text-xs text-accent">planning…</span>
                    ) : null}
                  </div>
                  <div className="flex gap-1" aria-hidden="true">
                    {parts.map((p) => (
                      <span
                        key={p.label}
                        title={p.label}
                        className={cn(
                          "h-1.5 flex-1 rounded-full transition-colors duration-500",
                          p.done ? "bg-accent" : "bg-[var(--grid)]",
                        )}
                      />
                    ))}
                  </div>
                  {s.planned && (
                    <Badge
                      tone={s.planned === "qwen" ? "accent" : s.planned === "claude" ? "warning" : "danger"}
                      className="w-fit"
                    >
                      {BY[s.planned] ?? s.planned}
                    </Badge>
                  )}
                </motion.li>
              );
            })}
          </ol>
        </div>
      )}
    </div>
  );
}
