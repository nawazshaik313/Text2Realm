"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { Alert } from "@/components/app/Alert";
import {
  FileDropzone,
  GlassButton,
  GlassCard,
  GlassInput,
  GlassSelect,
  GlassTextarea,
  IconSparkles,
} from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { PageSpinner } from "@/lib/auth";
import { cn } from "@/lib/cn";
import type { Options, Video } from "@/lib/types";

const LENGTHS = [
  { value: "0", label: "Automatic (from the audience)" },
  ...[30, 45, 60, 90, 120, 180].map((s) => ({
    value: String(s),
    label: s < 60 ? `${s} seconds` : `${s / 60} minute${s > 60 ? "s" : ""}`,
  })),
];
const MAX_TOPIC = 5000;

type Form = {
  topic: string;
  audience: string;
  customAudience: string;
  language: string;
  voice: string;
  duration: string;
  quiz: "auto" | "on" | "off";
  model_mode: "qwen_only" | "qwen_claude";
  resolution: "480" | "720" | "1080";
  draft: boolean;
  captions: boolean;
  music: boolean;
  gif: boolean;
};

function Toggle({
  label,
  hint,
  checked,
  onChange,
}: {
  label: string;
  hint?: string;
  checked: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <label className="flex cursor-pointer items-start gap-3 rounded-2xl p-2 hover:bg-[var(--glass-subtle)]">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-0.5 size-4 accent-[var(--accent)]"
      />
      <span>
        <span className="block text-sm font-medium">{label}</span>
        {hint && <span className="block text-xs text-muted">{hint}</span>}
      </span>
    </label>
  );
}

export function CreateForm() {
  const router = useRouter();
  const [opts, setOpts] = useState<Options | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [f, setF] = useState<Form>({
    topic: "",
    audience: "general",
    customAudience: "",
    language: "English",
    voice: "af_heart",
    duration: "0",
    quiz: "auto",
    model_mode: "qwen_only",
    resolution: "720",
    draft: false,
    captions: true,
    music: true,
    gif: false,
  });
  const [error, setError] = useState<{ message: string; field?: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const set = <K extends keyof Form>(k: K, v: Form[K]) => setF((old) => ({ ...old, [k]: v }));

  useEffect(() => {
    api<Options>("/api/options")
      .then(setOpts)
      .catch((e) => setLoadError(e instanceof ApiError ? e.message : "Could not load options"));
  }, []);

  const voices = useMemo(() => {
    const allowed = opts?.languages.find((l) => l.value === f.language)?.voices ?? [];
    return (opts?.voices ?? []).filter((v) => allowed.includes(v.value));
  }, [opts, f.language]);
  const claudeReady = !!opts && (opts.claude.user_key || opts.claude.server_key);

  if (loadError)
    return (
      <main id="main" className="mx-auto w-full max-w-3xl px-4 py-10">
        <Alert>{loadError}</Alert>
      </main>
    );
  if (!opts) return <PageSpinner />;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!f.topic.trim() && files.length === 0)
      return setError({ message: "Type a topic or add study material.", field: "topic" });
    setBusy(true);
    setError(null);
    const body = new FormData();
    body.append(
      "options",
      JSON.stringify({
        topic: f.topic,
        audience: f.audience === "custom" ? f.customAudience || "general" : f.audience,
        language: f.language,
        voice: f.voice,
        duration: Number(f.duration),
        quiz: f.quiz,
        model_mode: f.model_mode,
        resolution: f.resolution,
        draft: f.draft,
        captions: f.captions,
        music: f.music,
        gif: f.gif,
      }),
    );
    files.forEach((file) => body.append("files", file));
    try {
      const v = await api<Video>("/api/videos", { method: "POST", body });
      router.push(`/videos/${v.id}`);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? { message: err.message, field: err.field }
          : { message: "Could not start the video." },
      );
      setBusy(false);
    }
  }

  const fieldErr = (k: string) => (error?.field === k ? error.message : null);
  const audience = opts.audiences.find((a) => a.value === f.audience);
  return (
    <main id="main" className="mx-auto w-full max-w-4xl px-4 py-10">
      <h1 className="text-3xl font-semibold tracking-tight">Create a video</h1>
      <p className="mt-1 text-muted">Type a topic, add your notes, or both. Made locally with {opts.model}.</p>
      <form onSubmit={submit} className="mt-8 flex flex-col gap-6" noValidate>
        {error && !["topic", "model_mode"].includes(error.field ?? "") && <Alert>{error.message}</Alert>}
        <GlassCard className="flex flex-col gap-5">
          <GlassTextarea
            label="What should the video explain?"
            rows={4}
            maxLength={MAX_TOPIC}
            value={f.topic}
            placeholder="e.g. Why do we see a rainbow after rain?  ·  Ohm's law with a worked example  ·  How does a binary search work?"
            onChange={(e) => set("topic", e.target.value)}
            error={fieldErr("topic")}
            hint={`${f.topic.length} / ${MAX_TOPIC}. With notes added, this can be a focus such as "only chapter 3".`}
          />
          <FileDropzone
            files={files}
            onFilesChange={setFiles}
            accept={opts.upload.types}
            maxFiles={opts.upload.max_files}
            maxSizeMB={opts.upload.max_mb}
            label="Study material (optional)"
            disabled={busy}
          />
        </GlassCard>

        <GlassCard className="grid gap-5 sm:grid-cols-2">
          <GlassSelect
            label="Audience"
            value={f.audience}
            onChange={(e) => set("audience", e.target.value)}
            options={[
              ...opts.audiences.map((a) => ({ value: a.value, label: a.label })),
              { value: "custom", label: "Something else…" },
            ]}
            hint={
              audience ? `About ${audience.duration} s by default${audience.quiz ? ", with a quiz" : ""}.` : undefined
            }
          />
          {f.audience === "custom" ? (
            <GlassInput
              label="Describe the audience"
              placeholder="e.g. Class 9 students in Karnataka"
              maxLength={200}
              value={f.customAudience}
              onChange={(e) => set("customAudience", e.target.value)}
            />
          ) : (
            <GlassSelect
              label="Length"
              value={f.duration}
              onChange={(e) => set("duration", e.target.value)}
              options={LENGTHS}
            />
          )}
          <GlassSelect
            label="Narration language"
            value={f.language}
            onChange={(e) => {
              const lang = e.target.value;
              const first = opts.languages.find((l) => l.value === lang)?.voices[0] ?? "af_heart";
              setF((o) => ({ ...o, language: lang, voice: first }));
            }}
            options={opts.languages.map((l) => ({ value: l.value, label: l.label }))}
            hint={
              f.language === "Hindi"
                ? "Narration in Hindi; on-screen labels may stay in English."
                : "Kannada has no voice yet."
            }
          />
          <GlassSelect
            label="Voice"
            value={f.voice}
            onChange={(e) => set("voice", e.target.value)}
            options={voices.map((v) => ({ value: v.value, label: `${v.label}${v.accent ? ` · ${v.accent}` : ""}` }))}
          />
          {f.audience === "custom" && (
            <GlassSelect
              label="Length"
              value={f.duration}
              onChange={(e) => set("duration", e.target.value)}
              options={LENGTHS}
            />
          )}
          <GlassSelect
            label="Quiz at the end"
            value={f.quiz}
            onChange={(e) => set("quiz", e.target.value as Form["quiz"])}
            options={[
              { value: "auto", label: "Automatic (from the audience)" },
              { value: "on", label: "Yes" },
              { value: "off", label: "No" },
            ]}
          />
        </GlassCard>

        <GlassCard className="flex flex-col gap-3">
          <fieldset className="flex flex-col gap-3">
            <legend className="mb-2 text-sm font-medium">Which AI writes the video</legend>
            {(
              [
                ["qwen_only", "Qwen only", `Offline, private, free. ${opts.model} on this Mac.`, true],
                [
                  "qwen_claude",
                  "Qwen, with Claude as backup",
                  claudeReady
                    ? "Claude reviews the story and redoes a scene only if Qwen gets it wrong. Needs internet."
                    : "Needs a Claude API key.",
                  claudeReady,
                ],
              ] as const
            ).map(([value, label, text, enabled]) => (
              <label
                key={value}
                className={cn(
                  "flex cursor-pointer items-start gap-3 rounded-2xl p-4 glass-subtle",
                  f.model_mode === value && "ring-2 ring-accent",
                  !enabled && "cursor-not-allowed opacity-60",
                )}
              >
                <input
                  type="radio"
                  name="model_mode"
                  value={value}
                  checked={f.model_mode === value}
                  disabled={!enabled}
                  onChange={() => set("model_mode", value)}
                  className="mt-1 accent-[var(--accent)]"
                />
                <span>
                  <span className="block font-medium">{label}</span>
                  <span className="block text-sm text-muted">{text}</span>
                  {!enabled && (
                    <Link href="/settings#claude" className="text-sm text-accent hover:underline">
                      Add your key in Settings
                    </Link>
                  )}
                </span>
              </label>
            ))}
          </fieldset>
          {fieldErr("model_mode") && <Alert>{fieldErr("model_mode")}</Alert>}
        </GlassCard>

        <details className="group rounded-glass p-5 glass">
          <summary className="cursor-pointer rounded-xl text-sm font-medium focus-ring">More options</summary>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <GlassSelect
              label="Resolution"
              value={f.resolution}
              onChange={(e) => set("resolution", e.target.value as Form["resolution"])}
              options={[
                { value: "480", label: "480p (fastest)" },
                { value: "720", label: "720p" },
                { value: "1080", label: "1080p (slowest)" },
              ]}
            />
            <div className="flex flex-col">
              <Toggle
                label="Draft quality"
                hint="Fewer frames per second: about twice as fast."
                checked={f.draft}
                onChange={(v) => set("draft", v)}
              />
              <Toggle label="Captions" checked={f.captions} onChange={(v) => set("captions", v)} />
              <Toggle label="Background music" checked={f.music} onChange={(v) => set("music", v)} />
              <Toggle
                label="Also make a GIF"
                hint="For slides and chats; takes a little longer."
                checked={f.gif}
                onChange={(v) => set("gif", v)}
              />
            </div>
          </div>
        </details>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-muted">
            Up to {opts.limits.max_queued} videos waiting at once · {opts.limits.videos_per_hour} per hour.
          </p>
          <GlassButton type="submit" size="lg" loading={busy} icon={<IconSparkles />}>
            {busy ? "Starting…" : "Make the video"}
          </GlassButton>
        </div>
      </form>
    </main>
  );
}
