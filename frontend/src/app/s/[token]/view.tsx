"use client";

import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Alert } from "@/components/app/Alert";
import { formatDuration, GlassButton, GlassCard } from "@/components/ui";
import { api, ApiError, fileUrl } from "@/lib/api";
import { PageSpinner } from "@/lib/auth";

type Shared = {
  title: string;
  duration_s: number | null;
  audience: string;
  files: Partial<Record<"video" | "thumbnail" | "gif" | "srt", string>>;
  scenes: { index: number; narration: string; start_time: number | null }[];
  summary: string[];
};

/** What someone sees from a share link: no account needed, nothing private. */
export function SharedView() {
  const { token } = useParams<{ token: string }>();
  const [data, setData] = useState<Shared | null>(null);
  const [error, setError] = useState<string | null>(null);
  const player = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    api<Shared>(`/api/public/${token}`)
      .then(setData)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load"));
  }, [token]);
  if (error)
    return (
      <main id="main" className="mx-auto w-full max-w-xl px-4 py-16">
        <Alert>{error}</Alert>
      </main>
    );
  if (!data) return <PageSpinner />;
  return (
    <main id="main" className="mx-auto flex w-full max-w-4xl flex-col gap-6 px-4 py-10">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">{data.title}</h1>
        <p className="text-sm text-muted">
          {data.audience}
          {data.duration_s ? ` · ${formatDuration(data.duration_s)}` : ""}
        </p>
      </div>
      <GlassCard padding="none" className="overflow-hidden">
        <video
          ref={player}
          controls
          preload="metadata"
          className="aspect-video w-full bg-black"
          src={fileUrl(data.files.video) ?? undefined}
          poster={fileUrl(data.files.thumbnail) ?? undefined}
        />
      </GlassCard>
      {data.summary.length > 0 && (
        <GlassCard>
          <h2 className="mb-2 font-semibold">Key points</h2>
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {data.summary.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        </GlassCard>
      )}
      <GlassCard>
        <h2 className="mb-2 font-semibold">Chapters</h2>
        <ol className="flex flex-col gap-2 text-sm">
          {data.scenes.map((s) => (
            <li key={s.index} className="flex gap-3">
              <button
                type="button"
                className="h-fit rounded-lg bg-accent-soft px-2 py-0.5 text-xs font-medium text-accent tabular-nums focus-ring"
                onClick={() => {
                  if (player.current) {
                    player.current.currentTime = s.start_time ?? 0;
                    void player.current.play();
                  }
                }}
                aria-label={`Play from chapter ${s.index + 1}`}
              >
                {formatDuration(s.start_time ?? 0) || "0:00"}
              </button>
              <span>{s.narration}</span>
            </li>
          ))}
        </ol>
      </GlassCard>
      <p className="text-center text-sm text-muted">
        Made with text2video.{" "}
        <GlassButton href="/signup" size="sm" variant="ghost">
          Make your own
        </GlassButton>
      </p>
    </main>
  );
}
