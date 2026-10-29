"use client";

import { useState } from "react";

import {
  Badge,
  EmptyState,
  FileDropzone,
  GlassButton,
  GlassCard,
  GlassInput,
  GlassSelect,
  GlassTextarea,
  IconGoogle,
  IconLibrary,
  IconPlus,
  IconSparkles,
  IconVideo,
  Modal,
  PreferencesMenu,
  ProgressSteps,
  Tabs,
  ThemeToggle,
  VideoCard,
  type Step,
} from "@/components/ui";

const STEPS: Step[] = [
  { id: "read", label: "Reading", detail: "2 files, 14 pages", status: "done" },
  { id: "story", label: "Writing the story", detail: "Qwen3 8B", status: "done" },
  { id: "scenes", label: "Planning scenes", detail: "Scene 3/5 planned by Qwen", status: "active" },
  { id: "voice", label: "Voice", status: "pending" },
  { id: "render", label: "Rendering", status: "pending" },
];

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section aria-labelledby={title} className="flex flex-col gap-4">
      <h2 id={title} className="text-sm font-semibold tracking-wide text-muted uppercase">
        {title}
      </h2>
      {children}
    </section>
  );
}

export function DesignShowcase() {
  const [open, setOpen] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState(38);

  return (
    <main id="main" className="mx-auto flex max-w-6xl flex-col gap-12 px-5 py-10">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">Liquid glass</h1>
          <p className="text-muted">Every component, in every state. Switch theme and accessibility modes below.</p>
        </div>
        <ThemeToggle />
      </header>

      <Section title="Preferences">
        <GlassCard>
          <PreferencesMenu />
        </GlassCard>
      </Section>

      <Section title="Glass cards">
        <div className="grid gap-4 md:grid-cols-3">
          {(["default", "strong", "subtle"] as const).map((v) => (
            <GlassCard key={v} variant={v} interactive={v === "default"}>
              <p className="font-semibold capitalize">{v}</p>
              <p className="text-sm text-muted">
                {v === "default"
                  ? "Hover me: interactive cards lift."
                  : v === "strong"
                    ? "Menus, dialogs, overlays."
                    : "Wells and grouped areas."}
              </p>
            </GlassCard>
          ))}
        </div>
      </Section>

      <Section title="Buttons">
        <GlassCard className="flex flex-wrap items-center gap-3">
          <GlassButton icon={<IconSparkles />}>Primary</GlassButton>
          <GlassButton variant="secondary">Secondary</GlassButton>
          <GlassButton variant="ghost">Ghost</GlassButton>
          <GlassButton variant="danger">Delete</GlassButton>
          <GlassButton size="sm" variant="secondary">
            Small
          </GlassButton>
          <GlassButton size="lg">Large</GlassButton>
          <GlassButton disabled>Disabled</GlassButton>
          <GlassButton
            loading={loading}
            onClick={() => {
              setLoading(true);
              setTimeout(() => setLoading(false), 1500);
            }}
          >
            {loading ? "Saving…" : "Click to load"}
          </GlassButton>
          <GlassButton variant="secondary" icon={<IconGoogle />}>
            Continue with Google
          </GlassButton>
          <GlassButton href="/design" variant="ghost">
            Link button
          </GlassButton>
        </GlassCard>
      </Section>

      <Section title="Form fields">
        <GlassCard className="grid gap-5 md:grid-cols-2">
          <GlassInput label="Email" type="email" placeholder="you@example.com" autoComplete="email" required />
          <GlassInput
            label="Password"
            type="password"
            hint="At least 8 characters, with a letter and a number."
            autoComplete="new-password"
          />
          <GlassInput label="With an error" defaultValue="not-an-email" error="Enter a valid email address." />
          <GlassInput label="Disabled" defaultValue="Cannot edit" disabled />
          <GlassSelect
            label="Audience"
            defaultValue="cbse10"
            options={[
              { value: "general", label: "General" },
              { value: "cbse10", label: "Class 10 (CBSE)", group: "School" },
              { value: "cbse12", label: "Class 12 (CBSE)", group: "School" },
              { value: "be", label: "Engineering (BE)", group: "College" },
            ]}
          />
          <GlassSelect
            label="Voice"
            error="Choose a voice"
            options={[
              { value: "", label: "Choose…" },
              { value: "af_heart", label: "Heart (US)" },
            ]}
          />
          <div className="md:col-span-2">
            <GlassTextarea
              label="Topic or notes"
              placeholder="Explain Ohm's law with a real circuit…"
              hint="Up to 5000 characters."
            />
          </div>
        </GlassCard>
      </Section>

      <Section title="Badges">
        <GlassCard className="flex flex-wrap gap-2">
          <Badge>Neutral</Badge>
          <Badge tone="accent" dot>
            Writing
          </Badge>
          <Badge tone="info" dot pulse>
            Rendering
          </Badge>
          <Badge tone="success" dot>
            Ready
          </Badge>
          <Badge tone="warning">Claude fallback</Badge>
          <Badge tone="danger" dot>
            Failed
          </Badge>
        </GlassCard>
      </Section>

      <Section title="Tabs">
        <GlassCard>
          <Tabs
            label="Video sections"
            tabs={[
              { id: "watch", label: "Watch", content: <p className="text-muted">The video player goes here.</p> },
              {
                id: "scenes",
                label: "Scenes",
                badge: <Badge tone="accent">5</Badge>,
                content: <p className="text-muted">Per-scene editor.</p>,
              },
              { id: "quiz", label: "Quiz", content: <p className="text-muted">Pre and post quiz.</p> },
              { id: "kit", label: "Study kit", content: <p className="text-muted">Flashcards and summary PDF.</p> },
            ]}
          />
        </GlassCard>
      </Section>

      <Section title="Progress steps">
        <GlassCard className="flex flex-col gap-8">
          <ProgressSteps steps={STEPS} progress={progress} label="Making your video" />
          <div className="flex gap-2">
            <GlassButton size="sm" variant="secondary" onClick={() => setProgress((p) => Math.max(0, p - 15))}>
              −15%
            </GlassButton>
            <GlassButton size="sm" variant="secondary" onClick={() => setProgress((p) => Math.min(100, p + 15))}>
              +15%
            </GlassButton>
          </div>
          <ProgressSteps
            orientation="vertical"
            steps={[
              { id: "a", label: "Story", status: "done" },
              { id: "b", label: "Review", status: "skipped", detail: "Qwen only: review is off" },
              { id: "c", label: "Rendering", status: "error", detail: "FFmpeg was not found" },
            ]}
          />
        </GlassCard>
      </Section>

      <Section title="Video cards">
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          <VideoCard
            href="/design"
            video={{
              id: "1",
              title: "How does a rainbow form?",
              status: "done",
              progress: 100,
              duration_s: 34,
              created_at: "2026-10-28T10:00:00Z",
            }}
          />
          <VideoCard
            href="/design"
            video={{
              id: "2",
              title: "Ohm's law with a real circuit",
              status: "rendering",
              progress: 64,
              stage_message: "Rendering scene 3/5",
            }}
          />
          <VideoCard
            href="/design"
            video={{
              id: "3",
              title: "Photosynthesis",
              status: "failed",
              progress: 20,
              stage_message: "Cannot reach Ollama",
            }}
            actions={
              <GlassButton size="sm" variant="secondary">
                Try again
              </GlassButton>
            }
          />
        </div>
      </Section>

      <Section title="File dropzone">
        <GlassCard>
          <FileDropzone
            files={files}
            onFilesChange={setFiles}
            maxFiles={3}
            maxSizeMB={50}
            accept={[".pdf", ".png", ".jpg", ".jpeg", ".webp", ".docx", ".pptx", ".txt", ".md"]}
          />
        </GlassCard>
      </Section>

      <Section title="Modal">
        <GlassCard>
          <GlassButton variant="secondary" onClick={() => setOpen(true)}>
            Open modal
          </GlassButton>
          <Modal
            open={open}
            onClose={() => setOpen(false)}
            title="Delete this video?"
            description="The video, its scenes and its quiz results are removed. This cannot be undone."
            footer={
              <>
                <GlassButton variant="ghost" onClick={() => setOpen(false)}>
                  Cancel
                </GlassButton>
                <GlassButton variant="danger" onClick={() => setOpen(false)}>
                  Delete
                </GlassButton>
              </>
            }
          >
            <p className="text-sm text-muted">Esc, the close button or a click outside closes it. Tab stays inside.</p>
          </Modal>
        </GlassCard>
      </Section>

      <Section title="Empty state">
        <div className="grid gap-5 md:grid-cols-2">
          <EmptyState
            icon={<IconVideo />}
            title="No videos yet"
            description="Type a topic or drop your notes and the first video is ready in about a minute."
            action={<GlassButton icon={<IconPlus />}>Create a video</GlassButton>}
          />
          <EmptyState
            icon={<IconLibrary />}
            title="Nothing matches"
            description="Try another search or clear the filters."
          />
        </div>
      </Section>
    </main>
  );
}
