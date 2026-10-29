"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { Alert } from "@/components/app/Alert";
import {
  EmptyState,
  GlassButton,
  GlassInput,
  IconLibrary,
  IconPlus,
  IconVideo,
  Tabs,
  VideoCard,
} from "@/components/ui";
import { api, ApiError, fileUrl } from "@/lib/api";
import { PageSpinner } from "@/lib/auth";
import type { Video } from "@/lib/types";

const FILTERS = [
  { id: "all", label: "All", match: () => true },
  { id: "ready", label: "Ready", match: (v: Video) => v.status === "done" },
  { id: "progress", label: "In progress", match: (v: Video) => !["done", "failed"].includes(v.status) },
  { id: "failed", label: "Failed", match: (v: Video) => v.status === "failed" },
];

export function LibraryView() {
  const [videos, setVideos] = useState<Video[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");

  const load = useCallback(() => {
    api<Video[]>("/api/videos")
      .then((v) => {
        setVideos(v);
        setError(null);
      })
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load your videos"));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // keep cards of videos being made up to date
  const busy = videos?.some((v) => !["done", "failed"].includes(v.status));
  useEffect(() => {
    if (!busy) return;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [busy, load]);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    const match = FILTERS.find((x) => x.id === filter)!.match;
    return (videos ?? []).filter((v) => match(v) && (!q || `${v.title} ${v.topic}`.toLowerCase().includes(q)));
  }, [videos, query, filter]);

  if (error && !videos)
    return (
      <main id="main" className="mx-auto w-full max-w-6xl px-4 py-10">
        <Alert>{error}</Alert>
      </main>
    );
  if (!videos) return <PageSpinner />;

  return (
    <main id="main" className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 py-10">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">Library</h1>
          <p className="text-muted">
            {videos.length} video{videos.length === 1 ? "" : "s"}
          </p>
        </div>
        <GlassButton href="/create" icon={<IconPlus />}>
          New video
        </GlassButton>
      </div>
      {videos.length === 0 ? (
        <EmptyState
          icon={<IconVideo />}
          title="No videos yet"
          description="Type a topic or drop your notes, and your first video is ready in about a minute."
          action={
            <GlassButton href="/create" icon={<IconPlus />}>
              Create a video
            </GlassButton>
          }
        />
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Tabs
              label="Filter videos"
              value={filter}
              onChange={setFilter}
              tabs={FILTERS.map((x) => ({ id: x.id, label: x.label }))}
            />
            <div className="w-full sm:w-72">
              <GlassInput
                aria-label="Search videos"
                type="search"
                placeholder="Search…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
          </div>
          {shown.length === 0 ? (
            <EmptyState icon={<IconLibrary />} title="Nothing matches" description="Try another search or filter." />
          ) : (
            <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {shown.map((v) => (
                <li key={v.id}>
                  <VideoCard href={`/videos/${v.id}`} video={{ ...v, thumbnailUrl: fileUrl(v.files.thumbnail) }} />
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </main>
  );
}
