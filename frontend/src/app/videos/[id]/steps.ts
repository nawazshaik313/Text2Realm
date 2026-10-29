import type { Step } from "@/components/ui";
import type { ProgressEvent, Video } from "@/lib/types";

// Pipeline events (text2video on_event) grouped into the five steps the viewer sees.
export const STEP_DEFS = [
  { id: "reading", label: "Reading", stages: ["reading"] },
  { id: "story", label: "Writing the story", stages: ["story", "review"] },
  { id: "scenes", label: "Planning scenes", stages: ["scene"] },
  { id: "voice", label: "Voice", stages: ["voice"] },
  { id: "render", label: "Rendering", stages: ["render", "assemble"] },
];

export function stepsFrom(events: ProgressEvent[], video: Video): Step[] {
  const steps: Step[] = STEP_DEFS.map((d) => ({ id: d.id, label: d.label, status: "pending" }));
  let current = -1;
  for (const e of events) {
    if (e.stage === "done" || e.stage === "finished") {
      steps.forEach((s) => {
        if (s.status !== "skipped") s.status = "done";
      });
      current = steps.length;
      continue;
    }
    const i = STEP_DEFS.findIndex((d) => d.stages.includes(e.stage));
    if (i < 0) continue;
    for (let j = 0; j < i; j++)
      if (steps[j].status === "pending" || steps[j].status === "active") steps[j].status = "done";
    const skipped = e.status === "skipped" && STEP_DEFS[i].stages[0] === e.stage;
    steps[i].status = skipped ? "skipped" : "active";
    if (e.message) steps[i].detail = e.message;
    current = i;
  }
  if (video.status === "done")
    steps.forEach((s) => {
      if (s.status !== "skipped") s.status = "done";
    });
  if (video.status === "failed") {
    const i = Math.max(0, Math.min(current, steps.length - 1));
    steps[i].status = "error";
    steps[i].detail = video.error?.split("\n")[0] ?? "Failed";
  }
  return steps;
}
