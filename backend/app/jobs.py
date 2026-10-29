"""Job queue on top of the videos table.

A job is a video row with status "queued". Workers claim one with a conditional UPDATE (only succeeds if it is
still queued), so two workers never take the same job. This works the same on SQLite and PostgreSQL.
"""

from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .models import JobEvent, Video, VideoStatus, utcnow

# pipeline stage -> (video status, progress range start %, range width %)
STAGES = {
    "reading": (VideoStatus.READING, 0, 5),
    "story": (VideoStatus.PLANNING, 5, 10),
    "review": (VideoStatus.PLANNING, 15, 5),
    "scene": (VideoStatus.PLANNING, 20, 25),
    "voice": (VideoStatus.VOICING, 45, 10),
    "render": (VideoStatus.RENDERING, 55, 37),
    "assemble": (VideoStatus.RENDERING, 92, 7),
    "done": (VideoStatus.RENDERING, 99, 0),  # the worker sets "done" after saving the files
}


def describe(event: dict) -> str:
    """One plain-words line for the progress display."""
    st, s = event.get("stage"), event.get("status")
    if st == "reading":
        return {"condensing": "Summarising your documents"}.get(s, "Reading your documents")
    if st == "story":
        if s == "done":
            return f"Story written: {event.get('title', '')}"
        return "Using your plan" if s == "skipped" else "Writing the story"
    if st == "review":
        return "Teacher review: checking facts and level" if s == "start" else f"Review {s}"
    if st == "scene":
        i, n = event.get("index"), event.get("total")
        if s == "done":
            by = {"qwen": "Qwen", "claude": "Claude", "fallback_layout": "a simple layout"}.get(
                event.get("made_by"), "?"
            )
            return f"Scene {i}/{n} planned by {by}"
        return f"Planning scene {i}/{n}"
    if st == "voice":
        return f"Recording voice {event.get('index')}/{event.get('total')}"
    if st == "render":
        return f"Rendered {event.get('index')}/{event.get('total')} scenes"
    if st == "assemble":
        return {"audio": "Mixing audio", "mux": "Putting the video together", "gif": "Making the GIF"}.get(
            s, "Assembling"
        )
    if st == "done":
        return "Finishing"
    if st == "finished":
        return "Video ready"
    if st == "study":
        return "Quiz, flashcards and summary ready"
    if st in ("error", "retry"):
        return str(event.get("message") or event.get("error") or st)[:300]
    return st or ""


def progress_for(event: dict) -> int | None:
    stage = STAGES.get(event.get("stage"))
    if not stage:
        return None
    _, start, width = stage
    i, n = event.get("index"), event.get("total")
    frac = (i / n) if i is not None and n else (1.0 if event.get("status") in ("done", "skipped") else 0.0)
    return int(start + width * min(1.0, max(0.0, frac)))


def record_event(db: Session, video_id: str, event: dict) -> None:
    """Save an event and move the video's status/progress forward (never backwards)."""
    stage = event.get("stage", "log")
    db.add(JobEvent(video_id=video_id, stage=stage, data=event))
    values = {"heartbeat_at": utcnow()}
    if stage in STAGES:
        values["status"] = STAGES[stage][0]
        values["stage_message"] = describe(event)[:300]
    pct = progress_for(event)
    video = db.get(Video, video_id)
    if video is not None and pct is not None and pct > (video.progress or 0):
        values["progress"] = pct
    db.execute(update(Video).where(Video.id == video_id).values(**values))
    db.commit()


def claim_next(db: Session, worker_id: str) -> str | None:
    """Take the oldest queued job. Returns its id, or None if there is nothing to do."""
    for vid in db.scalars(
        select(Video.id).where(Video.status == VideoStatus.QUEUED).order_by(Video.created_at).limit(5)
    ):
        now = utcnow()
        res = db.execute(
            update(Video)
            .where(Video.id == vid, Video.status == VideoStatus.QUEUED)
            .values(
                status=VideoStatus.READING,
                worker_id=worker_id,
                started_at=now,
                heartbeat_at=now,
                attempts=Video.attempts + 1,
                stage_message="Starting",
                error=None,
            )
        )
        db.commit()
        if res.rowcount == 1:
            return vid
    return None


def heartbeat(db: Session, video_ids) -> None:
    if video_ids:
        db.execute(update(Video).where(Video.id.in_(list(video_ids))).values(heartbeat_at=utcnow()))
        db.commit()


def finish_failed(db: Session, video_id: str, error: str, max_attempts: int, retry: bool = False) -> str:
    """Mark a job failed, or put it back in the queue when it may be retried (e.g. the worker crashed)."""
    video = db.get(Video, video_id)
    if video is None:
        return "missing"
    if retry and video.attempts < max_attempts:
        video.status, video.worker_id, video.stage_message = VideoStatus.QUEUED, None, "Waiting to retry"
        video.progress = 0
        outcome = "requeued"
    else:
        video.status, video.error, video.finished_at = VideoStatus.FAILED, error[:4000], utcnow()
        video.stage_message = "Failed"
        outcome = "failed"
    db.add(
        JobEvent(
            video_id=video_id,
            stage="error" if outcome == "failed" else "retry",
            data={"stage": "error" if outcome == "failed" else "retry", "message": error[:1000]},
        )
    )
    db.commit()
    return outcome


def requeue_stale(db: Session, stale_seconds: int, max_attempts: int) -> list[tuple[str, str]]:
    """Jobs whose worker stopped sending heartbeats (crash, power cut) are retried or failed."""
    cutoff = utcnow() - timedelta(seconds=stale_seconds)
    stale = db.scalars(select(Video.id).where(Video.status.in_(VideoStatus.ACTIVE), Video.heartbeat_at < cutoff)).all()
    return [
        (vid, finish_failed(db, vid, "The worker stopped while making this video.", max_attempts, retry=True))
        for vid in stale
    ]


def release(db: Session, video_id: str) -> None:
    """Put a job back in the queue without using up an attempt (the worker is shutting down cleanly)."""
    db.execute(
        update(Video)
        .where(Video.id == video_id, Video.status.in_(VideoStatus.ACTIVE))
        .values(
            status=VideoStatus.QUEUED,
            worker_id=None,
            progress=0,
            stage_message="Waiting (worker restarted)",
            attempts=Video.attempts - 1,
        )
    )
    db.add(JobEvent(video_id=video_id, stage="retry", data={"stage": "retry", "message": "The worker restarted."}))
    db.commit()
