"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useCallback, useEffect, useState } from "react";

import { Alert } from "@/components/app/Alert";
import { Badge, GlassButton, IconCheck, IconX } from "@/components/ui";
import { api, API_URL, ApiError } from "@/lib/api";
import { PageSpinner } from "@/lib/auth";
import { cn } from "@/lib/cn";

export type Question = { question: string; options: string[]; answer?: number; why?: string };
export type Study = {
  status: "ready" | "pending" | "waiting";
  made_by?: string;
  summary?: string[];
  flashcards?: { front: string; back: string }[];
  quiz?: Question[];
  attempts?: Partial<Record<"pre" | "post", { score: number; answers: (number | null)[] }>>;
};

export function useStudy(id: string) {
  const [study, setStudy] = useState<Study | null>(null);
  const load = useCallback(
    () =>
      api<Study>(`/api/videos/${id}/study`)
        .then(setStudy)
        .catch(() => {}),
    [id],
  );
  useEffect(() => {
    void load();
  }, [load]);
  useEffect(() => {
    // the kit is written right after the video: poll briefly until it is there
    if (!study || study.status === "ready") return;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [study, load]);
  return { study, reload: load };
}

function Quiz({
  id,
  phase,
  questions,
  onDone,
}: {
  id: string;
  phase: "pre" | "post";
  questions: Question[];
  onDone: () => void;
}) {
  const [answers, setAnswers] = useState<(number | null)[]>(() => questions.map(() => null));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api(`/api/videos/${id}/quiz`, { method: "POST", json: { phase, answers } });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save your answers");
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      {questions.map((q, i) => (
        <fieldset key={i} className="flex flex-col gap-2">
          <legend className="mb-1 font-medium">
            {i + 1}. {q.question}
          </legend>
          {q.options.map((o, j) => (
            <label
              key={j}
              className={cn(
                "flex cursor-pointer items-center gap-3 rounded-xl px-3 py-2 text-sm glass-subtle",
                answers[i] === j && "ring-2 ring-accent",
              )}
            >
              <input
                type="radio"
                name={`${phase}-q${i}`}
                checked={answers[i] === j}
                className="accent-[var(--accent)]"
                onChange={() => setAnswers((a) => a.map((x, k) => (k === i ? j : x)))}
              />
              {o}
            </label>
          ))}
        </fieldset>
      ))}
      {error && <Alert>{error}</Alert>}
      <div>
        <GlassButton type="submit" loading={busy} disabled={answers.some((a) => a === null)}>
          {phase === "pre" ? "Save and watch the video" : "Check my answers"}
        </GlassButton>
      </div>
    </form>
  );
}

function Review({ questions, answers }: { questions: Question[]; answers: (number | null)[] }) {
  return (
    <ol className="flex flex-col gap-3">
      {questions.map((q, i) => {
        const ok = answers[i] === q.answer;
        return (
          <li key={i} className="rounded-2xl p-4 text-sm glass-subtle">
            <p className="flex items-start gap-2 font-medium">
              {ok ? (
                <IconCheck className="mt-0.5 shrink-0 text-success" />
              ) : (
                <IconX className="mt-0.5 shrink-0 text-danger" />
              )}
              <span>
                {q.question}
                <span className="sr-only">{ok ? " (correct)" : " (wrong)"}</span>
              </span>
            </p>
            <p className="mt-1 pl-7">
              Answer: <strong>{q.options[q.answer ?? 0]}</strong>
              {!ok && answers[i] != null && <span className="text-muted"> · you chose {q.options[answers[i]!]}</span>}
            </p>
            {q.why && <p className="mt-1 pl-7 text-muted">{q.why}</p>}
          </li>
        );
      })}
    </ol>
  );
}

function Flashcards({ cards }: { cards: { front: string; back: string }[] }) {
  const [flipped, setFlipped] = useState<Record<number, boolean>>({});
  return (
    <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {cards.map((c, i) => (
        <li key={i}>
          <button
            type="button"
            aria-pressed={!!flipped[i]}
            onClick={() => setFlipped((f) => ({ ...f, [i]: !f[i] }))}
            className="relative h-36 w-full rounded-2xl p-4 text-left glass focus-ring"
          >
            <span className="sr-only">
              Flashcard {i + 1}. Press to {flipped[i] ? "show the question" : "show the answer"}.
            </span>
            <AnimatePresence mode="wait" initial={false}>
              <motion.span
                key={flipped[i] ? "b" : "f"}
                initial={{ rotateY: 90, opacity: 0 }}
                animate={{ rotateY: 0, opacity: 1 }}
                exit={{ rotateY: -90, opacity: 0 }}
                transition={{ duration: 0.18 }}
                className="flex h-full flex-col justify-center gap-1"
              >
                <span className="text-xs text-muted">{flipped[i] ? "Answer" : "Card " + (i + 1)}</span>
                <span className={cn(flipped[i] ? "text-sm" : "font-semibold")}>{flipped[i] ? c.back : c.front}</span>
              </motion.span>
            </AnimatePresence>
          </button>
        </li>
      ))}
    </ul>
  );
}

export function StudyTab({ id, study, reload }: { id: string; study: Study | null; reload: () => void }) {
  if (!study || study.status !== "ready") {
    return (
      <div className="flex flex-col items-center gap-2 py-6 text-sm text-muted">
        <PageSpinner label="Preparing" />
        Writing the quiz, flashcards and summary…
      </div>
    );
  }
  const quiz = study.quiz ?? [];
  const pre = study.attempts?.pre;
  const post = study.attempts?.post;
  const pct = (s?: number) => (s == null ? "–" : `${Math.round(s * 100)}%`);
  return (
    <div className="flex flex-col gap-8">
      {quiz.length > 0 && (
        <section aria-labelledby="quiz-h" className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 id="quiz-h" className="font-semibold">
              Quiz
            </h3>
            <div className="flex gap-2 text-sm">
              <Badge>Before: {pct(pre?.score)}</Badge>
              <Badge tone={post ? "success" : "neutral"}>After: {pct(post?.score)}</Badge>
              {pre && post && (
                <Badge tone={post.score >= pre.score ? "success" : "warning"}>
                  {post.score >= pre.score ? "+" : ""}
                  {Math.round((post.score - pre.score) * 100)} points
                </Badge>
              )}
            </div>
          </div>
          {!pre && !post && (
            <>
              <p className="text-sm text-muted">
                Answer these before watching. You take the same quiz afterwards, so you can see what you learned.
              </p>
              <Quiz id={id} phase="pre" questions={quiz} onDone={reload} />
            </>
          )}
          {pre && !post && (
            <>
              <p className="text-sm text-muted">
                Watched the video? Take the quiz again. Answers are shown after this.
              </p>
              <Quiz id={id} phase="post" questions={quiz} onDone={reload} />
            </>
          )}
          {!pre && post && null}
          {post && <Review questions={quiz} answers={post.answers} />}
        </section>
      )}
      {!!study.summary?.length && (
        <section aria-labelledby="sum-h" className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 id="sum-h" className="font-semibold">
              Summary
            </h3>
            <GlassButton size="sm" variant="secondary" href={`${API_URL}/api/videos/${id}/summary.pdf`}>
              Download summary PDF
            </GlassButton>
          </div>
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {study.summary.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        </section>
      )}
      {!!study.flashcards?.length && (
        <section aria-labelledby="fc-h" className="flex flex-col gap-3">
          <h3 id="fc-h" className="font-semibold">
            Flashcards
          </h3>
          <Flashcards cards={study.flashcards} />
        </section>
      )}
      {study.made_by === "plan" && (
        <p className="text-xs text-muted">
          The model could not write a study kit this time, so it was built from the video’s own script.
        </p>
      )}
    </div>
  );
}
