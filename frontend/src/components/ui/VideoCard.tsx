"use client";

import Link from "next/link";
import { useState } from "react";

import { cn } from "@/lib/cn";
import { useHydrated } from "@/lib/hydrated";

import { Badge, type Tone } from "./Badge";
import { GlassCard } from "./GlassCard";
import { IconClock, IconPlay, IconVideo } from "./icons";

export type VideoSummary = {
  id: string;
  title: string;
  status: string;
  progress: number;
  stage_message?: string;
  duration_s?: number | null;
  created_at?: string | null;
  audience?: string;
  thumbnailUrl?: string | null;
};

export const STATUS: Record<string, { label: string; tone: Tone }> = {
  queued: { label: "Waiting", tone: "neutral" },
  reading: { label: "Reading", tone: "info" },
  planning: { label: "Writing", tone: "accent" },
  voicing: { label: "Voicing", tone: "accent" },
  rendering: { label: "Rendering", tone: "accent" },
  done: { label: "Ready", tone: "success" },
  failed: { label: "Failed", tone: "danger" },
};

export function formatDuration(s?: number | null) {
  if (!s) return "";
  const m = Math.floor(s / 60);
  return `${m}:${String(Math.round(s % 60)).padStart(2, "0")}`;
}

export function VideoCard({ video, href, actions }: { video: VideoSummary; href: string; actions?: React.ReactNode }) {
  const st = STATUS[video.status] ?? { label: video.status, tone: "neutral" as Tone };
  const busy = !["done", "failed", "queued"].includes(video.status);
  const [broken, setBroken] = useState(false);
  const hydrated = useHydrated(); // dates use the viewer's locale and time zone: format them only in the browser
  return (
    <GlassCard padding="none" interactive className="group relative overflow-hidden">
      <div className="relative aspect-video overflow-hidden rounded-t-glass bg-[var(--glass-subtle)]">
        {video.thumbnailUrl && !broken ? (
          // eslint-disable-next-line @next/next/no-img-element -- served by the API with the login cookie
          <img
            src={video.thumbnailUrl}
            alt=""
            onError={() => setBroken(true)}
            className="size-full object-cover transition duration-300 group-hover:scale-[1.03]"
          />
        ) : (
          <div className="flex size-full items-center justify-center text-subtle">
            <IconVideo size={36} />
          </div>
        )}
        {video.status === "done" && (
          <span
            className="absolute inset-0 flex items-center justify-center opacity-0 transition group-hover:opacity-100"
            aria-hidden="true"
          >
            <span className="flex size-12 items-center justify-center rounded-full text-fg glass-strong">
              <IconPlay />
            </span>
          </span>
        )}
        {video.duration_s ? (
          <span className="absolute right-2 bottom-2 rounded-lg bg-black/65 px-1.5 py-0.5 text-xs text-white tabular-nums">
            {formatDuration(video.duration_s)}
          </span>
        ) : null}
        {busy && (
          <div className="absolute inset-x-0 bottom-0 h-1 bg-black/20" aria-hidden="true">
            <div className="h-full bg-accent transition-[width] duration-500" style={{ width: `${video.progress}%` }} />
          </div>
        )}
      </div>
      <div className="flex flex-col gap-2 p-4">
        <div className="flex items-start justify-between gap-3">
          <h3 className="line-clamp-2 leading-snug font-semibold">
            {/* the whole card is clickable through this link (after:inset-0); other buttons sit above it */}
            <Link href={href} className="rounded-md focus-ring after:absolute after:inset-0 after:content-['']">
              {video.title || "Untitled video"}
            </Link>
          </h3>
          <Badge tone={st.tone} dot pulse={busy}>
            {st.label}
          </Badge>
        </div>
        <p className={cn("flex items-center gap-1.5 text-xs text-muted")}>
          <IconClock size={14} />
          {busy || video.status === "queued" || video.status === "failed"
            ? video.stage_message || st.label
            : video.created_at && hydrated
              ? new Date(video.created_at).toLocaleDateString(undefined, {
                  day: "numeric",
                  month: "short",
                  year: "numeric",
                })
              : ""}
        </p>
        {actions && <div className="relative z-10 flex gap-2 pt-1">{actions}</div>}
      </div>
    </GlassCard>
  );
}
