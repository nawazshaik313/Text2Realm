"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Alert } from "@/components/app/Alert";
import { Badge, GlassButton, GlassTextarea, STATUS } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { cn } from "@/lib/cn";
import type { SceneRow, Video } from "@/lib/types";

const err = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);

// ---------------------------------------------------------------- ratings

const SCALES = [
  ["rating", "Overall"],
  ["clarity", "Clear to understand"],
  ["engagement", "Kept my attention"],
  ["accuracy", "Correct and accurate"],
] as const;
type FB = Partial<Record<(typeof SCALES)[number][0], number | null>> & { comment?: string | null };

export function RateTab({ id }: { id: string }) {
  const [fb, setFb] = useState<FB>({});
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api<FB | null>(`/api/videos/${id}/feedback`)
      .then((f) => f && setFb(f))
      .catch(() => {});
  }, [id]);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      setFb(await api<FB>(`/api/videos/${id}/feedback`, { method: "PUT", json: fb }));
      setMsg({ tone: "success", text: "Thanks, saved." });
    } catch (e2) {
      setMsg({ tone: "error", text: err(e2, "Could not save") });
    }
    setBusy(false);
  }
  return (
    <form onSubmit={save} className="flex flex-col gap-5">
      {SCALES.map(([k, label]) => (
        <fieldset key={k} className="flex flex-wrap items-center justify-between gap-3">
          <legend className="float-left text-sm font-medium">{label}</legend>
          <div className="flex gap-1">
            {[1, 2, 3, 4, 5].map((n) => (
              <label
                key={n}
                className={cn(
                  "flex size-10 cursor-pointer items-center justify-center rounded-xl text-sm font-medium focus-within:ring-2 focus-within:ring-ring",
                  fb[k] === n ? "bg-accent text-accent-fg" : "glass-subtle hover:bg-[var(--glass)]",
                )}
              >
                <input
                  type="radio"
                  name={k}
                  className="sr-only"
                  checked={fb[k] === n}
                  onChange={() => setFb((f) => ({ ...f, [k]: n }))}
                />
                {n}
                <span className="sr-only"> out of 5</span>
              </label>
            ))}
          </div>
        </fieldset>
      ))}
      <GlassTextarea
        label="Anything else? (optional)"
        rows={3}
        maxLength={2000}
        value={fb.comment ?? ""}
        onChange={(e) => setFb((f) => ({ ...f, comment: e.target.value }))}
      />
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      <div>
        <GlassButton type="submit" loading={busy} disabled={!fb.rating}>
          Save rating
        </GlassButton>
      </div>
    </form>
  );
}

// ---------------------------------------------------------------- versions

type Version = {
  id: string;
  title: string;
  status: string;
  variant: string | null;
  audience: string;
  created_at: string | null;
};

export function VersionsTab({ video }: { video: Video }) {
  const router = useRouter();
  const [list, setList] = useState<Version[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<Version[]>(`/api/videos/${video.id}/versions`)
      .then(setList)
      .catch(() => setList([]));
  }, [video.id]);
  async function make(kind: "simpler" | "deeper") {
    setBusy(kind);
    setError(null);
    try {
      const v = await api<Video>(`/api/videos/${video.id}/variant`, { method: "POST", json: { kind } });
      router.push(`/videos/${v.id}`);
    } catch (e) {
      setError(err(e, "Could not start"));
      setBusy(null);
    }
  }
  return (
    <div className="flex flex-col gap-5">
      <p className="text-sm text-muted">
        Make the same video for an easier or a more advanced level. Your uploaded notes are reused.
      </p>
      <div className="flex flex-wrap gap-2">
        <GlassButton variant="secondary" loading={busy === "simpler"} disabled={!!busy} onClick={() => make("simpler")}>
          Make a simpler version
        </GlassButton>
        <GlassButton variant="secondary" loading={busy === "deeper"} disabled={!!busy} onClick={() => make("deeper")}>
          Make a deeper version
        </GlassButton>
      </div>
      {error && <Alert>{error}</Alert>}
      {list && list.length > 1 && (
        <ul className="flex flex-col gap-2">
          {list.map((v) => (
            <li
              key={v.id}
              className="flex items-center justify-between gap-3 rounded-2xl px-4 py-2 text-sm glass-subtle"
            >
              <Link
                href={`/videos/${v.id}`}
                aria-current={v.id === video.id ? "page" : undefined}
                className={cn("rounded-md focus-ring hover:underline", v.id === video.id && "font-semibold")}
              >
                {v.variant ? v.variant[0].toUpperCase() + v.variant.slice(1) : "Original"} · {v.audience}
              </Link>
              <Badge tone={STATUS[v.status]?.tone}>{STATUS[v.status]?.label ?? v.status}</Badge>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- share links

type Share = { token: string; url: string; created_at: string | null };

export function ShareTab({ id }: { id: string }) {
  const [links, setLinks] = useState<Share[]>([]);
  const [copied, setCopied] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api<Share[]>(`/api/videos/${id}/shares`)
      .then(setLinks)
      .catch(() => {});
  }, [id]);
  async function create() {
    setBusy(true);
    try {
      const s = await api<Share>(`/api/videos/${id}/shares`, { method: "POST" });
      setLinks((l) => [...l, s]);
    } catch (e) {
      setError(err(e, "Could not create a link"));
    }
    setBusy(false);
  }
  async function revoke(token: string) {
    try {
      await api(`/api/videos/${id}/shares/${token}`, { method: "DELETE" });
      setLinks((l) => l.filter((x) => x.token !== token));
    } catch (e) {
      setError(err(e, "Could not turn the link off"));
    }
  }
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted">
        Anyone with a link can watch the video and read its summary, without an account. They cannot see your notes,
        quiz answers or other videos. Turn a link off at any time.
      </p>
      <div>
        <GlassButton onClick={create} loading={busy}>
          Create a share link
        </GlassButton>
      </div>
      {error && <Alert>{error}</Alert>}
      <ul className="flex flex-col gap-2">
        {links.map((s) => (
          <li key={s.token} className="flex flex-wrap items-center gap-2 rounded-2xl px-4 py-2 glass-subtle">
            <code className="min-w-0 flex-1 truncate text-xs">{s.url}</code>
            <GlassButton
              size="sm"
              variant="secondary"
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(s.url);
                  setCopied(s.token);
                  setTimeout(() => setCopied(null), 1500);
                } catch {}
              }}
            >
              {copied === s.token ? "Copied" : "Copy"}
            </GlassButton>
            <GlassButton size="sm" variant="ghost" onClick={() => revoke(s.token)}>
              Turn off
            </GlassButton>
          </li>
        ))}
      </ul>
    </div>
  );
}

// ---------------------------------------------------------------- scene editor

export function SceneEditor({ video, scenes, onCancel }: { video: Video; scenes: SceneRow[]; onCancel: () => void }) {
  const router = useRouter();
  const [text, setText] = useState<Record<number, string>>(() =>
    Object.fromEntries(scenes.map((s) => [s.index, s.narration])),
  );
  const [json, setJson] = useState<Record<number, string>>({});
  const [error, setError] = useState<{ message: string; field?: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const changed = scenes.filter((s) => text[s.index] !== s.narration || json[s.index] !== undefined);

  async function render() {
    const edits = [];
    for (const s of changed) {
      const e: { index: number; narration?: string; elements?: unknown } = { index: s.index };
      if (text[s.index] !== s.narration) e.narration = text[s.index];
      if (json[s.index] !== undefined) {
        try {
          e.elements = JSON.parse(json[s.index]);
        } catch {
          return setError({
            message: `Scene ${s.index + 1}: the elements are not valid JSON.`,
            field: `json-${s.index}`,
          });
        }
      }
      edits.push(e);
    }
    setBusy(true);
    setError(null);
    try {
      const v = await api<Video>(`/api/videos/${video.id}/edit`, { method: "POST", json: { scenes: edits } });
      router.push(`/videos/${v.id}`);
    } catch (e) {
      setError(e instanceof ApiError ? { message: e.message, field: e.field } : { message: "Could not start" });
      setBusy(false);
    }
  }
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted">
        Change what a scene says (and, if you like, its visual elements). A new version is rendered from your edits
        without asking the AI again; the original stays as it is.
      </p>
      {scenes.map((s) => (
        <div key={s.index} className="flex flex-col gap-3 rounded-2xl p-4 glass-subtle">
          <GlassTextarea
            label={`Scene ${s.index + 1} narration`}
            rows={3}
            maxLength={1500}
            value={text[s.index]}
            onChange={(e) => setText((t) => ({ ...t, [s.index]: e.target.value }))}
            error={error?.field === `scene-${s.index}` ? error.message : null}
          />
          <details>
            <summary className="cursor-pointer text-xs text-muted">Visual elements (advanced, JSON)</summary>
            <div className="mt-2">
              <GlassTextarea
                aria-label={`Scene ${s.index + 1} elements JSON`}
                rows={8}
                className="font-mono text-xs"
                value={json[s.index] ?? JSON.stringify(s.elements, null, 2)}
                onChange={(e) => setJson((j) => ({ ...j, [s.index]: e.target.value }))}
                error={error?.field === `json-${s.index}` ? error.message : null}
              />
            </div>
          </details>
        </div>
      ))}
      {error && !error.field && <Alert>{error.message}</Alert>}
      <div className="flex flex-wrap gap-2">
        <GlassButton onClick={render} loading={busy} disabled={changed.length === 0}>
          Render new version{changed.length ? ` (${changed.length} scene${changed.length > 1 ? "s" : ""} changed)` : ""}
        </GlassButton>
        <GlassButton variant="ghost" onClick={onCancel}>
          Cancel
        </GlassButton>
      </div>
    </div>
  );
}
