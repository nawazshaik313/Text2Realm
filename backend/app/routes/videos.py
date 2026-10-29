"""Create videos, list them, stream their progress (SSE) and serve their files to the owner only."""

import asyncio
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ValidationError, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from text2video.tts import KOKORO_VOICES

from ..config import get_config
from ..db import SessionLocal, get_db
from ..deps import current_user, owned_video
from ..jobs import describe
from ..models import JobEvent, LlmUsage, Scene, Upload, User, Video, VideoStatus, new_id, utcnow
from ..storage import get_storage

router = APIRouter(prefix="/api/videos", tags=["videos"])

UPLOAD_TYPES = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".docx", ".pptx", ".txt", ".md"}
MAX_FILES = 10
FILE_KINDS = {  # kind -> (Video attribute or file name, media type, download name)
    "video": ("video_path", "video/mp4", "video.mp4"),
    "gif": ("gif_path", "image/gif", "video.gif"),
    "thumbnail": ("thumbnail_path", "image/jpeg", "thumbnail.jpg"),
    "plan": ("plan_path", "application/json", "plan.json"),
    "srt": ("srt_path", "application/x-subrip", "subtitles.srt"),
    "timeline": ("timeline.json", "application/json", "timeline.json"),
}
TERMINAL = (VideoStatus.DONE, VideoStatus.FAILED)


class VideoOptions(BaseModel):
    topic: str = Field("", max_length=5000)
    audience: str = Field("general", max_length=200)  # preset key (cbse10, pu, be ...) or free text
    language: str = Field("English", max_length=40)
    voice: str = "af_heart"
    duration: int = Field(0, ge=0, le=180)  # seconds, 0 = preset for the audience
    quiz: Literal["auto", "on", "off"] = "auto"
    gif: bool = False
    model_mode: Literal["qwen_only", "qwen_claude"] = "qwen_only"
    resolution: Literal["480", "720", "1080"] = "720"
    draft: bool = False
    captions: bool = True
    music: bool = True

    @model_validator(mode="after")
    def _check(self):
        if self.voice not in KOKORO_VOICES:
            raise ValueError(f"unknown voice '{self.voice}'")
        self.topic, self.audience = self.topic.strip(), self.audience.strip() or "general"
        return self


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).isoformat()


def video_out(v: Video) -> dict:
    files = {
        k: f"/api/videos/{v.id}/files/{k}"
        for k, (attr, _, _) in FILE_KINDS.items()
        if (getattr(v, attr, None) if attr.endswith("_path") else v.status == VideoStatus.DONE)
    }
    return {
        "id": v.id,
        "title": v.title,
        "topic": v.topic,
        "audience": v.audience,
        "subject": v.subject,
        "options": v.options,
        "status": v.status,
        "progress": v.progress,
        "stage_message": v.stage_message,
        "error": v.error,
        "duration_s": v.duration_s,
        "parent_video_id": v.parent_video_id,
        "attempts": v.attempts,
        "created_at": _iso(v.created_at),
        "started_at": _iso(v.started_at),
        "finished_at": _iso(v.finished_at),
        "files": files,
    }


def check_video_quota(db: Session, user: User) -> None:
    """One Mac makes one video at a time: stop a single account from filling the queue."""
    cfg = get_config()
    waiting = (
        db.scalar(
            select(func.count(Video.id)).where(
                Video.user_id == user.id, Video.status.in_((VideoStatus.QUEUED, *VideoStatus.ACTIVE))
            )
        )
        or 0
    )
    if waiting >= cfg.max_queued_videos:
        raise HTTPException(
            429,
            f"You already have {waiting} videos waiting or being made. "
            "Wait for one to finish before starting another.",
        )
    recent = (
        db.scalar(
            select(func.count(Video.id)).where(
                Video.user_id == user.id, Video.created_at >= utcnow() - timedelta(hours=1)
            )
        )
        or 0
    )
    if recent >= cfg.videos_per_hour:
        raise HTTPException(
            429,
            f"You can make {cfg.videos_per_hour} videos per hour. Try again later.",
            headers={"Retry-After": "3600"},
        )


def _safe_name(name: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", (name or "file").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]).strip("._")
    return base[:100] or "file"


@router.post("", status_code=201)
async def create_video(
    options: str = Form("{}"),
    files: list[UploadFile] = File(default=[]),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Queue a new video. `options` is a JSON object (see VideoOptions); `files` are optional study materials."""
    try:
        opts = VideoOptions.model_validate_json(options)
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False)) from None
    files = [f for f in files if f.filename]
    if not opts.topic and not files:
        raise HTTPException(422, "Type a topic or upload study material")
    if len(files) > MAX_FILES:
        raise HTTPException(422, f"At most {MAX_FILES} files per video")
    limit = get_config().max_upload_mb * 1024 * 1024
    for f in files:
        ext = "." + f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
        if ext not in UPLOAD_TYPES:
            raise HTTPException(422, f"{f.filename}: file type not supported (use PDF, images, DOCX, PPTX or TXT)")
    check_video_quota(db, user)
    if opts.model_mode == "qwen_claude" and not (user.claude_key_encrypted or get_config().anthropic_api_key):
        raise HTTPException(
            422,
            {
                "message": "Claude fallback needs a Claude API key. Add yours in Settings, " "or choose Qwen only.",
                "field": "model_mode",
            },
        )

    vid = new_id()
    prefix = f"{user.id}/{vid}"
    storage = get_storage()
    saved = []
    try:
        total = 0
        for i, f in enumerate(files):
            data = await f.read(limit + 1)
            total += len(data)
            if len(data) > limit or total > limit * 2:
                raise HTTPException(413, f"{f.filename} is too large (limit {get_config().max_upload_mb} MB)")
            key = f"{prefix}/uploads/{i:02d}-{_safe_name(f.filename)}"
            storage.save_bytes(key, data)
            saved.append(
                Upload(video_id=vid, filename=f.filename[:255], mime_type=f.content_type, size=len(data), path=key)
            )
        video = Video(
            id=vid,
            user_id=user.id,
            topic=opts.topic,
            audience=opts.audience,
            title=(opts.topic or (files[0].filename if files else ""))[:120],
            options=opts.model_dump(exclude={"topic", "audience"}),
            status=VideoStatus.QUEUED,
            stage_message="Waiting in the queue",
        )
        db.add(video)
        db.flush()
        db.add_all(saved)
        db.commit()
    except BaseException:
        storage.delete_prefix(prefix)
        raise
    return video_out(video)


@router.get("")
def list_videos(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Video).where(Video.user_id == user.id).order_by(Video.created_at.desc())).all()
    return [video_out(v) for v in rows]


@router.get("/{video_id}")
def get_video(video: Video = Depends(owned_video)):
    return video_out(video)


@router.delete("/{video_id}")
def delete_video(video: Video = Depends(owned_video), db: Session = Depends(get_db)):
    if video.status in VideoStatus.ACTIVE:
        raise HTTPException(409, "This video is being made right now. Wait for it to finish, then delete it.")
    get_storage().delete_prefix(f"{video.user_id}/{video.id}")
    db.delete(video)
    db.commit()
    return {"ok": True}


@router.post("/{video_id}/retry")
def retry_video(video: Video = Depends(owned_video), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Put a failed video back in the queue with the same topic, files and options."""
    if video.status != VideoStatus.FAILED:
        raise HTTPException(409, "Only a failed video can be tried again.")
    check_video_quota(db, user)
    db.execute(delete(JobEvent).where(JobEvent.video_id == video.id))
    video.status, video.progress, video.error, video.attempts = VideoStatus.QUEUED, 0, None, 0
    video.stage_message, video.started_at, video.finished_at, video.worker_id = "Waiting in the queue", None, None, None
    db.commit()
    return video_out(video)


@router.get("/{video_id}/scenes")
def get_scenes(video: Video = Depends(owned_video), db: Session = Depends(get_db)):
    """Scene list with timings (chapter markers) and which model made each scene."""
    rows = db.scalars(select(Scene).where(Scene.video_id == video.id).order_by(Scene.index)).all()
    return [
        {
            "index": s.index,
            "narration": s.narration,
            "made_by": s.made_by,
            "model": s.model,
            "outcome": s.outcome,
            "retries": s.retries,
            "quality_issues": s.quality_issues,
            "start_time": s.start_time,
            "duration": s.duration,
            "background": (s.scene_json or {}).get("background"),
            "elements": (s.scene_json or {}).get("elements", []),
        }
        for s in rows
    ]


@router.get("/{video_id}/usage")
def get_usage(video: Video = Depends(owned_video), db: Session = Depends(get_db)):
    """Every model call made while planning this video."""
    rows = db.scalars(select(LlmUsage).where(LlmUsage.video_id == video.id).order_by(LlmUsage.id)).all()
    return [
        {
            "step": u.step,
            "model": u.model,
            "provider": u.provider,
            "tokens_in": u.tokens_in,
            "tokens_out": u.tokens_out,
            "seconds": u.seconds,
            "attempts": u.attempts,
            "ok": u.ok,
            "fell_back": u.fell_back,
        }
        for u in rows
    ]


@router.get("/{video_id}/files/{kind}")
def get_file(kind: str, download: bool = False, video: Video = Depends(owned_video)):
    if kind not in FILE_KINDS:
        raise HTTPException(404, "Unknown file")
    attr, media, name = FILE_KINDS[kind]
    key = (
        getattr(video, attr)
        if attr.endswith("_path")
        else (f"{video.user_id}/{video.id}/{attr}" if video.status == VideoStatus.DONE else None)
    )
    if not key:
        raise HTTPException(404, "File not ready")
    return get_storage().response(key, name, media, inline=not download)


def _sse(event: str, data, event_id: int | None = None) -> str:
    head = f"id: {event_id}\n" if event_id is not None else ""
    return f"{head}event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def _poll(video_id: str, after: int):
    with SessionLocal() as db:
        rows = db.scalars(
            select(JobEvent).where(JobEvent.video_id == video_id, JobEvent.id > after).order_by(JobEvent.id).limit(200)
        ).all()
        video = db.get(Video, video_id)
        return [(r.id, {**r.data, "message": describe(r.data)}) for r in rows], (video_out(video) if video else None)


@router.get("/{video_id}/events")
async def stream_events(request: Request, video: Video = Depends(owned_video)):
    """Server-Sent Events: `status` (whole video state when it changes), `progress` (one per pipeline event, with
    an id so a reconnecting browser resumes via Last-Event-ID), and `end` when the video is done or failed."""
    video_id = video.id
    try:
        after = int(request.headers.get("last-event-id") or request.query_params.get("after") or 0)
    except ValueError:
        after = 0

    async def gen():
        nonlocal after
        last_status, quiet = None, 0.0
        yield "retry: 2000\n\n"
        while not await request.is_disconnected():
            rows, state = await run_in_threadpool(_poll, video_id, after)
            if state is None:
                yield _sse("end", {"status": "deleted"})
                return
            for eid, data in rows:
                yield _sse("progress", data, eid)
                after = eid
            key = (state["status"], state["progress"], state["stage_message"])
            if key != last_status:
                yield _sse("status", state)
                last_status, quiet = key, 0.0
            if state["status"] in TERMINAL and not rows:
                yield _sse("end", {"status": state["status"]})
                return
            await asyncio.sleep(0.5)
            quiet += 0.5
            if quiet >= 15:  # keeps proxies from closing an idle connection
                yield ": keep-alive\n\n"
                quiet = 0.0

    return StreamingResponse(
        gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
