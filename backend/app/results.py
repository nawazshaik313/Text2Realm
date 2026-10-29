"""After a run: copy plan.json ("planning" block) and timeline.json into stories / scenes / llm_usage."""

from sqlalchemy import delete
from sqlalchemy.orm import Session

from .models import LlmUsage, Scene, Story, Video

STORY_KEYS = ("title", "subject", "audience", "mood", "theme", "accent", "topic")


def save_run_records(db: Session, video: Video, plan: dict, timeline: dict) -> None:
    """Idempotent: re-running a video (or re-rendering it later) replaces its rows. Caller commits."""
    for model in (Story, Scene, LlmUsage):
        db.execute(delete(model).where(model.video_id == video.id))
    db.flush()

    planning = plan.get("planning") or {}
    review = planning.get("review") or {}
    db.add(
        Story(
            video_id=video.id,
            story_json={
                **{k: plan.get(k) for k in STORY_KEYS},
                "scenes": [
                    {"narration": s.get("narration", ""), "visual": s.get("visual", "")} for s in plan.get("scenes", [])
                ],
            },
            plan_json=plan,
            reviewer_notes="\n".join(review.get("issues") or []) or None,
        )
    )

    # A plan given by the user (or an older plan.json) has no per-scene planning info: made_by = "plan".
    info = {s.get("index"): s for s in planning.get("scenes") or []}
    timed = timeline.get("scenes") or []
    for i, sc in enumerate(plan.get("scenes", [])):
        meta = info.get(i, {})
        t = timed[i] if i < len(timed) else {}
        db.add(
            Scene(
                video_id=video.id,
                index=i,
                narration=sc.get("narration", ""),
                scene_json={k: v for k, v in (t or sc).items() if k not in ("narration",) and not k.startswith("_")},
                made_by=meta.get("made_by", "plan"),
                model=meta.get("model"),
                outcome=meta.get("outcome"),
                retries=meta.get("retries", 0),
                quality_issues=meta.get("issues") or [],
                start_time=t.get("start_time"),
                duration=t.get("duration"),
            )
        )

    for c in planning.get("calls") or []:
        db.add(
            LlmUsage(
                video_id=video.id,
                model=str(c.get("model", "?"))[:80],
                provider=c.get("provider", "ollama"),
                step=str(c.get("step", "?"))[:40],
                tokens_in=c.get("tokens_in", 0) or 0,
                tokens_out=c.get("tokens_out", 0) or 0,
                seconds=c.get("seconds", 0.0) or 0.0,
                attempts=c.get("attempts", 1) or 1,
                ok=bool(c.get("ok", True)),
                fell_back=bool(c.get("fell_back")),
            )
        )
