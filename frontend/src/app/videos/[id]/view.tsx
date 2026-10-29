"use client";

import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { Alert } from "@/components/app/Alert";
import {
  Badge,
  formatDuration,
  GlassButton,
  GlassCard,
  IconPlus,
  Modal,
  STATUS,
  Tabs,
  type Tone,
} from "@/components/ui";
import { api, ApiError, downloadUrl, fileUrl } from "@/lib/api";
import { PageSpinner } from "@/lib/auth";
import { useHydrated } from "@/lib/hydrated";
import type { SceneRow, UsageRow, Video } from "@/lib/types";
import { useVideoEvents } from "@/lib/useVideoEvents";

import { RateTab, SceneEditor, ShareTab, VersionsTab } from "./MoreTabs";
import { Pipeline } from "./Pipeline";
import { StudyTab, useStudy } from "./StudyTab";

const MADE_BY: Record<string, { label: string; tone: Tone }> = {
  qwen: { label: "Qwen", tone: "accent" },
  claude: { label: "Claude", tone: "warning" },
  fallback_layout: { label: "Simple layout", tone: "danger" },
  plan: { label: "Your plan", tone: "neutral" },
};
const OUTCOME: Record<string, string> = {
  primary_ok: "passed the check first time",
  primary_fixed: "fixed on retry",
  fallback: "Claude took over",
  accepted_with_issues: "kept with small issues",
  fallback_layout: "simple layout used",
};

function LiveView({
  video,
  events,
  connected,
}: {
  video: Video;
  events: ReturnType<typeof useVideoEvents>["events"];
  connected: boolean;
}) {
  const logRef = useRef<HTMLOListElement>(null);
  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [events.length]);
  return (
    <GlassCard variant="strong" padding="lg" className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p aria-live="polite" className="font-medium">
          {video.stage_message || "Starting…"}
        </p>
        <span className="text-xs text-muted">{connected ? "Live" : "Reconnecting…"}</span>
      </div>
      <Pipeline video={video} events={events} />
      {video.status === "queued" && (
        <p className="text-sm text-muted">Waiting for the worker. One video is made at a time on this Mac.</p>
      )}
      <div>
        <h2 className="mb-2 text-sm font-medium text-muted">Activity</h2>
        <ol
          ref={logRef}
          className="max-h-56 overflow-y-auto rounded-2xl p-3 font-mono text-xs leading-relaxed glass-subtle"
        >
          {events.length === 0 && <li className="text-muted">No activity yet.</li>}
          {events.map((e, i) => (
            <li key={i}>{e.message ?? e.stage}</li>
          ))}
        </ol>
      </div>
    </GlassCard>
  );
}

function ScenesTab({ video, scenes, seek }: { video: Video; scenes: SceneRow[] | null; seek: (t: number) => void }) {
  const [editing, setEditing] = useState(false);
  if (!scenes) return <PageSpinner />;
  if (!scenes.length) return <p className="text-sm text-muted">No scene details for this video.</p>;
  if (editing) return <SceneEditor video={video} scenes={scenes} onCancel={() => setEditing(false)} />;
  return (
    <div className="flex flex-col gap-3">
      <div className="flex justify-end">
        <GlassButton size="sm" variant="secondary" onClick={() => setEditing(true)}>
          Edit scenes
        </GlassButton>
      </div>
      <ol className="flex flex-col gap-3">
        {scenes.map((s) => {
          const by = MADE_BY[s.made_by] ?? { label: s.made_by, tone: "neutral" as Tone };
          return (
            <li key={s.index} className="flex flex-col gap-2 rounded-2xl p-4 glass-subtle">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => seek(s.start_time ?? 0)}
                  className="rounded-lg bg-accent-soft px-2 py-0.5 text-xs font-medium text-accent tabular-nums focus-ring"
                  aria-label={`Play from scene ${s.index + 1}`}
                >
                  {formatDuration(s.start_time ?? 0) || "0:00"}
                </button>
                <span className="text-sm font-medium">Scene {s.index + 1}</span>
                <Badge tone={by.tone}>{by.label}</Badge>
                {s.outcome && <span className="text-xs text-muted">{OUTCOME[s.outcome] ?? s.outcome}</span>}
                {s.retries > 0 && (
                  <span className="text-xs text-muted">
                    · {s.retries} retr{s.retries === 1 ? "y" : "ies"}
                  </span>
                )}
              </div>
              <p className="text-sm">{s.narration}</p>
              {s.quality_issues.length > 0 && (
                <details className="text-xs text-muted">
                  <summary className="cursor-pointer">Quality check notes ({s.quality_issues.length})</summary>
                  <ul className="mt-1 list-disc pl-5">
                    {s.quality_issues.map((q) => (
                      <li key={q}>{q}</li>
                    ))}
                  </ul>
                </details>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function UsageTab({ usage }: { usage: UsageRow[] | null }) {
  if (!usage) return <PageSpinner />;
  if (!usage.length)
    return <p className="text-sm text-muted">No model calls were recorded (made from a ready plan).</p>;
  const total = usage.reduce((a, u) => ({ i: a.i + u.tokens_in, o: a.o + u.tokens_out, s: a.s + u.seconds }), {
    i: 0,
    o: 0,
    s: 0,
  });
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">Model calls made while writing this video</caption>
        <thead className="text-xs text-muted">
          <tr>
            <th className="py-2 pr-3">Step</th>
            <th className="pr-3">Model</th>
            <th className="pr-3 text-right">Tokens in</th>
            <th className="pr-3 text-right">Tokens out</th>
            <th className="pr-3 text-right">Seconds</th>
            <th>Result</th>
          </tr>
        </thead>
        <tbody className="tabular-nums">
          {usage.map((u, i) => (
            <tr key={i} className="border-t border-edge">
              <td className="py-2 pr-3">{u.step}</td>
              <td className="pr-3">
                {u.model}
                {u.fell_back && (
                  <Badge tone="warning" className="ml-2">
                    fallback
                  </Badge>
                )}
              </td>
              <td className="pr-3 text-right">{u.tokens_in.toLocaleString()}</td>
              <td className="pr-3 text-right">{u.tokens_out.toLocaleString()}</td>
              <td className="pr-3 text-right">{u.seconds.toFixed(1)}</td>
              <td>
                {u.ok ? (
                  u.attempts > 1 ? (
                    `ok after ${u.attempts} tries`
                  ) : (
                    "ok"
                  )
                ) : (
                  <span className="text-danger">failed</span>
                )}
              </td>
            </tr>
          ))}
          <tr className="border-t border-edge font-medium">
            <td className="py-2 pr-3" colSpan={2}>
              Total
            </td>
            <td className="pr-3 text-right">{total.i.toLocaleString()}</td>
            <td className="pr-3 text-right">{total.o.toLocaleString()}</td>
            <td className="pr-3 text-right">{total.s.toFixed(1)}</td>
            <td />
          </tr>
        </tbody>
      </table>
    </div>
  );
}

export function VideoView() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const hydrated = useHydrated();
  const [video, setVideo] = useState<Video | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [scenes, setScenes] = useState<SceneRow[] | null>(null);
  const [usage, setUsage] = useState<UsageRow[] | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState<"delete" | "retry" | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const player = useRef<HTMLVideoElement>(null);
  const [tab, setTab] = useState("study");
  const { study, reload: reloadStudy } = useStudy(id);

  const load = useCallback(() => {
    api<Video>(`/api/videos/${id}`)
      .then(setVideo)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load the video"));
  }, [id]);
  useEffect(() => {
    load();
  }, [load]);

  const making = !!video && video.status !== "done";
  const { events, connected } = useVideoEvents(id, making && video?.status !== "failed", setVideo, load);

  useEffect(() => {
    if (video?.status !== "done") return;
    api<SceneRow[]>(`/api/videos/${id}/scenes`)
      .then(setScenes)
      .catch(() => setScenes([]));
    api<UsageRow[]>(`/api/videos/${id}/usage`)
      .then(setUsage)
      .catch(() => setUsage([]));
  }, [id, video?.status]);

  if (error)
    return (
      <main id="main" className="mx-auto w-full max-w-5xl px-4 py-10">
        <Alert>{error}</Alert>
      </main>
    );
  if (!video) return <PageSpinner />;

  async function retry() {
    setBusy("retry");
    setActionError(null);
    try {
      setVideo(await api<Video>(`/api/videos/${id}/retry`, { method: "POST" }));
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : "Could not retry");
    }
    setBusy(null);
  }
  async function remove() {
    setBusy("delete");
    try {
      await api(`/api/videos/${id}`, { method: "DELETE" });
      router.push("/library");
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : "Could not delete");
      setConfirmDelete(false);
      setBusy(null);
    }
  }

  const st = STATUS[video.status];
  const downloads = (
    [
      ["video", "Video (MP4)"],
      ["gif", "GIF"],
      ["srt", "Subtitles (SRT)"],
      ["plan", "Plan (JSON)"],
    ] as const
  ).filter(([k]) => video.files[k]);
  return (
    <main id="main" className="mx-auto flex w-full max-w-5xl flex-col gap-6 px-4 py-10">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold tracking-tight text-balance sm:text-3xl">
            {video.title || video.topic || "Untitled video"}
          </h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted">
            <Badge tone={st?.tone} dot pulse={!["done", "failed", "queued"].includes(video.status)}>
              {st?.label ?? video.status}
            </Badge>
            {video.duration_s ? <span>{formatDuration(video.duration_s)}</span> : null}
            <span>{video.audience}</span>
            {hydrated && video.created_at && <span>{new Date(video.created_at).toLocaleString()}</span>}
          </p>
        </div>
        <div className="flex gap-2">
          <GlassButton href="/create" variant="secondary" icon={<IconPlus />}>
            New video
          </GlassButton>
          {!["reading", "planning", "voicing", "rendering"].includes(video.status) && (
            <GlassButton variant="ghost" onClick={() => setConfirmDelete(true)}>
              Delete
            </GlassButton>
          )}
        </div>
      </div>

      {actionError && <Alert>{actionError}</Alert>}

      {video.status === "failed" && (
        <Alert>
          <p className="font-medium">This video could not be made.</p>
          <p className="mt-1 whitespace-pre-wrap">{video.error?.split("\n").slice(-3).join("\n")}</p>
          <div className="mt-3">
            <GlassButton size="sm" onClick={retry} loading={busy === "retry"}>
              Try again
            </GlassButton>
          </div>
        </Alert>
      )}

      {video.status !== "done" ? (
        <LiveView video={video} events={events} connected={connected || video.status === "failed"} />
      ) : (
        <>
          {study?.status === "ready" && !!study.quiz?.length && !study.attempts?.pre && !study.attempts?.post && (
            <Alert tone="info">
              Before you watch: a 5-question quiz shows how much you learn from the video.{" "}
              <button
                type="button"
                className="font-medium underline"
                onClick={() => {
                  setTab("study");
                  document.getElementById("video-tabs")?.scrollIntoView({ behavior: "smooth" });
                }}
              >
                Take it now
              </button>
            </Alert>
          )}
          <GlassCard padding="none" className="overflow-hidden">
            <video
              ref={player}
              controls
              preload="metadata"
              className="aspect-video w-full bg-black"
              src={fileUrl(video.files.video) ?? undefined}
              poster={fileUrl(video.files.thumbnail) ?? undefined}
            >
              Your browser cannot play this video. <a href={downloadUrl(video.files.video) ?? "#"}>Download it</a>.
            </video>
          </GlassCard>
          <GlassCard id="video-tabs" className="scroll-mt-24">
            <Tabs
              label="About this video"
              value={tab}
              onChange={setTab}
              tabs={[
                { id: "study", label: "Study", content: <StudyTab id={id} study={study} reload={reloadStudy} /> },
                {
                  id: "scenes",
                  label: "Scenes",
                  badge: scenes ? <Badge tone="accent">{scenes.length}</Badge> : undefined,
                  content: (
                    <ScenesTab
                      video={video}
                      scenes={scenes}
                      seek={(t) => {
                        if (player.current) {
                          player.current.currentTime = t;
                          void player.current.play();
                        }
                      }}
                    />
                  ),
                },
                { id: "versions", label: "Versions", content: <VersionsTab video={video} /> },
                { id: "share", label: "Share", content: <ShareTab id={id} /> },
                { id: "rate", label: "Rate", content: <RateTab id={id} /> },
                { id: "usage", label: "Model calls", content: <UsageTab usage={usage} /> },
                {
                  id: "downloads",
                  label: "Downloads",
                  content: (
                    <ul className="flex flex-wrap gap-2">
                      {downloads.map(([k, label]) => (
                        <li key={k}>
                          <GlassButton variant="secondary" href={downloadUrl(video.files[k])!}>
                            {label}
                          </GlassButton>
                        </li>
                      ))}
                    </ul>
                  ),
                },
              ]}
            />
          </GlassCard>
        </>
      )}

      <Modal
        open={confirmDelete}
        onClose={() => setConfirmDelete(false)}
        title="Delete this video?"
        description="The video, its files, scenes and quiz results are removed. This cannot be undone."
        footer={
          <>
            <GlassButton variant="ghost" onClick={() => setConfirmDelete(false)}>
              Cancel
            </GlassButton>
            <GlassButton variant="danger" onClick={remove} loading={busy === "delete"}>
              Delete
            </GlassButton>
          </>
        }
      />
    </main>
  );
}
