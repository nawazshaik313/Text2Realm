"use client";

import { useEffect, useState } from "react";

import { Alert } from "@/components/app/Alert";
import { DailyBars } from "@/components/charts/DailyBars";
import { ShareBar } from "@/components/charts/ShareBar";
import { StatTile } from "@/components/charts/StatTile";
import { EmptyState, GlassButton, GlassCard, IconPlus, IconVideo, VideoCard } from "@/components/ui";
import { api, API_URL, ApiError, fileUrl } from "@/lib/api";
import { PageSpinner, useAuth } from "@/lib/auth";
import { useHydrated } from "@/lib/hydrated";
import type { Options, Stats, Video } from "@/lib/types";

const compact = (n: number) => (n >= 1000 ? `${(n / 1000).toFixed(n >= 10000 ? 0 : 1)}k` : String(n));
const seconds = (s: number | null) => (s == null ? "–" : s < 90 ? `${s} s` : `${Math.round(s / 60)} min`);

export function DashboardView() {
  const { user } = useAuth();
  const hydrated = useHydrated();
  const [stats, setStats] = useState<Stats | null>(null);
  const [recent, setRecent] = useState<Video[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [researcher, setResearcher] = useState(false);

  useEffect(() => {
    api<Stats>("/api/stats")
      .then(setStats)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load"));
    api<Video[]>("/api/videos")
      .then((v) => setRecent(v.slice(0, 3)))
      .catch(() => {});
    api<Options & { researcher?: boolean }>("/api/options")
      .then((o) => setResearcher(!!o.researcher))
      .catch(() => {});
  }, []);

  if (error)
    return (
      <main id="main" className="mx-auto w-full max-w-6xl px-4 py-10">
        <Alert>{error}</Alert>
      </main>
    );
  if (!stats) return <PageSpinner />;

  const s = stats.scenes_by;
  return (
    <main id="main" className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 py-10">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">
            Hello{user?.name ? `, ${user.name.split(" ")[0]}` : ""}
          </h1>
          <p className="text-muted">Your videos and how they were made.</p>
        </div>
        <GlassButton href="/create" icon={<IconPlus />}>
          New video
        </GlassButton>
      </div>

      {stats.videos.total === 0 ? (
        <EmptyState
          icon={<IconVideo />}
          title="Nothing to show yet"
          description="Make your first video and its numbers appear here."
          action={
            <GlassButton href="/create" icon={<IconPlus />}>
              Create a video
            </GlassButton>
          }
        />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatTile
              label="Videos made"
              value={String(stats.videos.done)}
              sub={
                [
                  stats.videos.active + stats.videos.queued &&
                    `${stats.videos.active + stats.videos.queued} in progress`,
                  stats.videos.failed && `${stats.videos.failed} failed`,
                ]
                  .filter(Boolean)
                  .join(" · ") || "All finished"
              }
            />
            <StatTile label="Minutes of video" value={String(stats.minutes_made)} />
            <StatTile
              label="Average time to make"
              value={seconds(stats.avg_make_seconds)}
              sub="From start to finished video"
            />
            <StatTile
              label="Model tokens"
              value={compact(stats.llm.tokens_in + stats.llm.tokens_out)}
              sub={`${stats.llm.calls} calls · ${stats.llm.claude_calls} to Claude`}
            />
          </div>
          <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
            <GlassCard>{hydrated && <DailyBars days={stats.per_day} title="Videos started, last 14 days" />}</GlassCard>
            <GlassCard>
              <ShareBar
                title="Who made the scenes"
                unit="scenes"
                parts={[
                  { key: "qwen", label: "Qwen (local)", value: s.qwen ?? 0, color: "var(--series-1)" },
                  { key: "claude", label: "Claude (fallback)", value: s.claude ?? 0, color: "var(--series-2)" },
                  {
                    key: "fallback_layout",
                    label: "Simple layout",
                    value: s.fallback_layout ?? 0,
                    color: "var(--series-3)",
                  },
                  { key: "plan", label: "Ready-made plan", value: s.plan ?? 0, color: "var(--series-4)" },
                ]}
              />
              <p className="mt-4 text-xs text-muted">
                {stats.llm.failed_calls
                  ? `${stats.llm.failed_calls} model answers failed the quality check and were redone. `
                  : ""}
                {stats.llm.seconds} s spent writing in total.
              </p>
            </GlassCard>
          </div>
          <GlassCard className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-semibold">Study data</h2>
              <p className="text-sm text-muted">
                Quiz scores before and after, ratings and how each video was made, as CSV. People appear only as a code.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <GlassButton variant="secondary" href={`${API_URL}/api/research/export.csv`}>
                Export my data
              </GlassButton>
              {researcher && (
                <GlassButton href={`${API_URL}/api/research/export.csv?scope=all`}>
                  Export everyone (researcher)
                </GlassButton>
              )}
            </div>
          </GlassCard>
          {recent.length > 0 && (
            <section aria-labelledby="recent" className="flex flex-col gap-3">
              <h2 id="recent" className="font-semibold">
                Recent
              </h2>
              <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
                {recent.map((v) => (
                  <li key={v.id}>
                    <VideoCard href={`/videos/${v.id}`} video={{ ...v, thumbnailUrl: fileUrl(v.files.thumbnail) }} />
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </main>
  );
}
