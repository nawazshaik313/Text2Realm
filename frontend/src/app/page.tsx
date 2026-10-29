import { Badge, GlassButton, GlassCard, IconSparkles, ProgressSteps } from "@/components/ui";

const HOW = [
  {
    n: "1",
    title: "Type a topic or drop your notes",
    text: "A question, a chapter title, or PDFs, slides, photos of the board. Choose the class level and voice.",
  },
  {
    n: "2",
    title: "Watch it being made",
    text: "Qwen writes the story, plans each scene and checks it. Live progress shows every step as it happens.",
  },
  {
    n: "3",
    title: "Learn with it",
    text: "A narrated video with diagrams, captions and an optional quiz. Download it, or share a link.",
  },
];

const FEATURES = [
  ["Runs on your Mac", "Qwen 8B through Ollama and Kokoro voices. No internet needed, nothing leaves the computer."],
  ["Claude only if you want", "Optional fallback when the local model gets a scene wrong. Off by default."],
  ["Made for your syllabus", "Presets for Class 1-12, CBSE, PU, engineering and college, with the right depth."],
  ["Every subject", "Equations, circuits, graphs, code, chemistry, timelines and maps, drawn cleanly."],
  ["Study kit", "Quiz before and after, flashcards and a one-page summary."],
  ["Honest about quality", "Each scene shows which model made it and what the quality check found."],
];

export default function Home() {
  return (
    <main id="main" className="mx-auto flex w-full max-w-6xl flex-col gap-20 px-4 py-12 sm:py-20">
      <section className="grid items-center gap-10 lg:grid-cols-[1.1fr_1fr]">
        <div className="flex flex-col gap-6">
          <Badge tone="accent" className="w-fit">
            <IconSparkles size={14} />
            Local AI, private by design
          </Badge>
          <h1 className="text-4xl font-semibold tracking-tight text-balance sm:text-6xl">
            Turn any topic into a narrated explainer video.
          </h1>
          <p className="max-w-xl text-lg text-pretty text-muted">
            Type a question or drop your notes. In about a minute you get a clear video with diagrams, voice and a quiz,
            made entirely on your own Mac.
          </p>
          <div className="flex flex-wrap gap-3">
            <GlassButton href="/create" size="lg" icon={<IconSparkles />}>
              Make a video
            </GlassButton>
            <GlassButton href="/login" size="lg" variant="secondary">
              Sign in
            </GlassButton>
          </div>
        </div>
        <GlassCard
          variant="strong"
          padding="lg"
          className="flex flex-col gap-5"
          aria-label="Example of a video being made"
        >
          <div className="flex items-center justify-between gap-3">
            <p className="font-semibold">Why is the sky blue?</p>
            <Badge tone="accent" dot pulse>
              Rendering
            </Badge>
          </div>
          <ProgressSteps
            orientation="vertical"
            progress={72}
            label="Example progress"
            steps={[
              { id: "a", label: "Story written", detail: "4 scenes · Class 10 (CBSE)", status: "done" },
              { id: "b", label: "Scenes planned", detail: "4/4 by Qwen, 1 fixed on retry", status: "done" },
              { id: "c", label: "Voice", detail: "Kokoro · US female", status: "done" },
              { id: "d", label: "Rendering", detail: "Scene 3 of 4", status: "active" },
            ]}
          />
        </GlassCard>
      </section>

      <section aria-labelledby="how" className="flex flex-col gap-6">
        <h2 id="how" className="text-2xl font-semibold tracking-tight">
          How it works
        </h2>
        <ol className="grid gap-4 md:grid-cols-3">
          {HOW.map((s) => (
            <li key={s.n}>
              <GlassCard className="h-full">
                <span className="mb-3 flex size-9 items-center justify-center rounded-xl bg-accent-soft font-semibold text-accent">
                  {s.n}
                </span>
                <h3 className="font-semibold">{s.title}</h3>
                <p className="mt-1 text-sm text-muted">{s.text}</p>
              </GlassCard>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="features" className="flex flex-col gap-6">
        <h2 id="features" className="text-2xl font-semibold tracking-tight">
          What you get
        </h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(([t, d]) => (
            <GlassCard key={t} variant="subtle">
              <h3 className="font-semibold">{t}</h3>
              <p className="mt-1 text-sm text-muted">{d}</p>
            </GlassCard>
          ))}
        </div>
      </section>

      <GlassCard
        variant="strong"
        padding="lg"
        className="flex flex-col items-start gap-4 sm:flex-row sm:items-center sm:justify-between"
      >
        <div>
          <h2 className="text-xl font-semibold">Ready for your first video?</h2>
          <p className="text-sm text-muted">Free account, no card, everything stays on this computer.</p>
        </div>
        <GlassButton href="/signup" size="lg">
          Create an account
        </GlassButton>
      </GlassCard>

      <footer className="pb-4 text-center text-xs text-subtle">
        text2video · Qwen via Ollama · Kokoro TTS · FFmpeg
      </footer>
    </main>
  );
}
