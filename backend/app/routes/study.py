"""Learning features on a finished video: study kit + pre/post quiz, ratings, new versions (simpler / deeper /
edited scenes), public share links, the summary PDF and the researcher CSV export."""

import csv
import hashlib
import io
import json
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from text2video.audiences import resolve

from .. import ratelimit
from ..config import get_config
from ..db import get_db
from ..deps import current_user, owned_video
from ..models import Feedback, LlmUsage, QuizAttempt, Scene, ShareLink, Story, Upload, User, Video, VideoStatus, new_id
from ..security import as_utc
from ..storage import get_storage
from ..study import public_quiz
from ..summary_pdf import summary_pdf
from .videos import FILE_KINDS, check_video_quota, video_out

router = APIRouter(tags=["study"])

LADDER = ["primary", "school", "cbse10", "pu", "college", "be"]  # simpler <-> deeper
VARIANT_NOTE = {
    "simpler": "Make this a SIMPLER version: easier words, fewer terms, one everyday example per idea, slower pace.",
    "deeper": "Make this a DEEPER version: more precise terms, the key formula or mechanism, one worked example.",
}


def ready(video: Video) -> Video:
    if video.status != VideoStatus.DONE:
        raise HTTPException(409, "The video is not finished yet.")
    return video


def kit_of(db: Session, video: Video) -> dict | None:
    story = db.get(Story, video.id)
    return story.study_json if story else None


# ---------------------------------------------------------------- study kit and quiz


def attempts_of(db, video_id, user_id):
    rows = db.scalars(
        select(QuizAttempt)
        .where(QuizAttempt.video_id == video_id, QuizAttempt.user_id == user_id)
        .order_by(QuizAttempt.id)
    ).all()
    return {r.phase: {"score": r.score, "answers": r.answers_json} for r in rows}  # latest per phase wins


@router.get("/api/videos/{video_id}/study")
def get_study(video: Video = Depends(owned_video), user: User = Depends(current_user), db: Session = Depends(get_db)):
    kit = kit_of(db, video)
    if not kit:
        return {"status": "pending" if video.status == VideoStatus.DONE else "waiting"}
    attempts = attempts_of(db, video.id, user.id)
    return {
        "status": "ready",
        "made_by": kit.get("made_by"),
        "summary": kit.get("summary", []),
        "flashcards": kit.get("flashcards", []),
        "quiz": public_quiz(kit, reveal="post" in attempts),
        "attempts": attempts,
    }


class QuizIn(BaseModel):
    phase: str = Field(pattern="^(pre|post)$")
    answers: list[int | None] = Field(max_length=10)


@router.post("/api/videos/{video_id}/quiz")
def submit_quiz(
    body: QuizIn, video: Video = Depends(owned_video), user: User = Depends(current_user), db: Session = Depends(get_db)
):
    kit = kit_of(db, ready(video))
    quiz = (kit or {}).get("quiz") or []
    if not quiz:
        raise HTTPException(409, "This video has no quiz.")
    if len(body.answers) != len(quiz):
        raise HTTPException(422, f"Answer all {len(quiz)} questions.")
    correct = sum(1 for a, q in zip(body.answers, quiz, strict=True) if a == q["answer"])
    db.add(
        QuizAttempt(
            video_id=video.id, user_id=user.id, phase=body.phase, score=correct / len(quiz), answers_json=body.answers
        )
    )
    db.commit()
    out = {"phase": body.phase, "correct": correct, "total": len(quiz), "score": correct / len(quiz)}
    if body.phase == "post":  # answers are shown only after the second attempt, so the pre-test stays fair
        out["quiz"] = public_quiz(kit, reveal=True)
    return out


class FeedbackIn(BaseModel):
    rating: int | None = Field(None, ge=1, le=5)
    clarity: int | None = Field(None, ge=1, le=5)
    engagement: int | None = Field(None, ge=1, le=5)
    accuracy: int | None = Field(None, ge=1, le=5)
    comment: str | None = Field(None, max_length=2000)


def feedback_out(f: Feedback | None):
    return None if f is None else {k: getattr(f, k) for k in ("rating", "clarity", "engagement", "accuracy", "comment")}


@router.get("/api/videos/{video_id}/feedback")
def get_feedback(
    video: Video = Depends(owned_video), user: User = Depends(current_user), db: Session = Depends(get_db)
):
    return feedback_out(db.scalar(select(Feedback).where(Feedback.video_id == video.id, Feedback.user_id == user.id)))


@router.put("/api/videos/{video_id}/feedback")
def put_feedback(
    body: FeedbackIn,
    video: Video = Depends(owned_video),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """One rating per person and video; saving again replaces it."""
    f = db.scalar(select(Feedback).where(Feedback.video_id == video.id, Feedback.user_id == user.id))
    if f is None:
        f = Feedback(video_id=video.id, user_id=user.id)
        db.add(f)
    for k, v in body.model_dump().items():
        setattr(f, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    return feedback_out(f)


@router.get("/api/videos/{video_id}/summary.pdf")
def get_summary_pdf(video: Video = Depends(owned_video), db: Session = Depends(get_db)):
    kit = kit_of(db, ready(video)) or {}
    scenes = db.scalars(select(Scene.narration).where(Scene.video_id == video.id).order_by(Scene.index)).all()
    data = summary_pdf(video.title, resolve(video.audience)[1]["label"], kit, list(scenes))
    name = "".join(c if c.isalnum() else "-" for c in (video.title or "summary"))[:60].strip("-") or "summary"
    return Response(
        data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}-summary.pdf"'},
    )


# ---------------------------------------------------------------- new versions


def new_version(db: Session, parent: Video, user: User, *, topic: str, audience: str, options: dict) -> Video:
    """A child video (parent_video_id) with the parent's uploaded files copied over."""
    check_video_quota(db, user)
    vid = new_id()
    video = Video(
        id=vid,
        user_id=user.id,
        parent_video_id=parent.id,
        topic=topic,
        audience=audience,
        title=parent.title,
        options=options,
        status=VideoStatus.QUEUED,
        stage_message="Waiting in the queue",
    )
    db.add(video)
    db.flush()
    storage = get_storage()
    for up in db.scalars(select(Upload).where(Upload.video_id == parent.id)).all():
        key = up.path.replace(f"{parent.user_id}/{parent.id}/", f"{user.id}/{vid}/", 1)
        storage.copy_prefix(up.path.rsplit("/", 1)[0], key.rsplit("/", 1)[0])
        db.add(Upload(video_id=vid, filename=up.filename, mime_type=up.mime_type, size=up.size, path=key))
    return video


class VariantIn(BaseModel):
    kind: str = Field(pattern="^(simpler|deeper)$")


@router.post("/api/videos/{video_id}/variant", status_code=201)
def make_variant(
    body: VariantIn,
    video: Video = Depends(owned_video),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Same topic one audience level down (simpler) or up (deeper), with a note to the story writer."""
    key, _ = resolve(ready(video).audience)
    if key in LADDER:
        i = LADDER.index(key) + (-1 if body.kind == "simpler" else 1)
        audience = LADDER[max(0, min(i, len(LADDER) - 1))]
    else:
        audience = "school" if body.kind == "simpler" else "college"
    topic = f"{video.topic}\n\n{VARIANT_NOTE[body.kind]}".strip()[:5000]
    child = new_version(
        db,
        video,
        user,
        topic=topic,
        audience=audience,
        options={**(video.options or {}), "variant": body.kind, "plan_key": None},
    )
    child.title = f"{video.title} ({body.kind})"[:200]
    db.commit()
    return video_out(child)


class SceneEdit(BaseModel):
    index: int = Field(ge=0, le=60)
    narration: str | None = Field(None, max_length=1500)
    elements: list[dict] | None = Field(None, max_length=12)


class EditIn(BaseModel):
    scenes: list[SceneEdit] = Field(min_length=1, max_length=60)


@router.post("/api/videos/{video_id}/edit", status_code=201)
def edit_scenes(
    body: EditIn, video: Video = Depends(owned_video), user: User = Depends(current_user), db: Session = Depends(get_db)
):
    """New version from edited scenes: rendered straight from the edited plan, no model call. The pipeline cleans
    the plan (normalize_plan) exactly as it cleans model output, so hand-edited elements are safe."""
    story = db.get(Story, ready(video).id)
    plan = json.loads(json.dumps(story.plan_json if story else {}))
    scenes = plan.get("scenes") or []
    for e in body.scenes:
        if e.index >= len(scenes):
            raise HTTPException(422, f"Scene {e.index + 1} does not exist.")
        if e.narration is not None:
            if not e.narration.strip():
                raise HTTPException(422, {"message": "Narration cannot be empty.", "field": f"scene-{e.index}"})
            scenes[e.index]["narration"] = e.narration.strip()
        if e.elements is not None:
            scenes[e.index]["elements"] = e.elements
    plan.pop("planning", None)
    child = new_version(db, video, user, topic=video.topic, audience=video.audience, options={})
    key = f"{user.id}/{child.id}/input-plan.json"
    get_storage().save_bytes(key, json.dumps(plan, ensure_ascii=False).encode())
    child.options = {
        **(video.options or {}),
        "variant": "edited",
        "plan_key": key,
        "edited_scenes": sorted(e.index for e in body.scenes),
    }
    child.title = f"{video.title} (edited)"[:200]
    db.commit()
    return video_out(child)


@router.get("/api/videos/{video_id}/versions")
def versions(video: Video = Depends(owned_video), db: Session = Depends(get_db)):
    """The original and every version made from it (one level)."""
    root = db.get(Video, video.parent_video_id) if video.parent_video_id else video
    if root is None or root.user_id != video.user_id:
        root = video
    rows = [root, *db.scalars(select(Video).where(Video.parent_video_id == root.id).order_by(Video.created_at)).all()]
    return [
        {
            "id": v.id,
            "title": v.title,
            "status": v.status,
            "variant": (v.options or {}).get("variant"),
            "audience": v.audience,
            "created_at": as_utc(v.created_at).isoformat() if v.created_at else None,
        }
        for v in rows
    ]


# ---------------------------------------------------------------- share links


def share_out(s: ShareLink):
    return {
        "token": s.token,
        "url": f"{get_config().frontend_origin}/s/{s.token}",
        "revoked": s.revoked,
        "created_at": as_utc(s.created_at).isoformat() if s.created_at else None,
    }


@router.get("/api/videos/{video_id}/shares")
def list_shares(video: Video = Depends(owned_video), db: Session = Depends(get_db)):
    return [
        share_out(s)
        for s in db.scalars(select(ShareLink).where(ShareLink.video_id == video.id, ShareLink.revoked.is_(False))).all()
    ]


@router.post("/api/videos/{video_id}/shares", status_code=201)
def create_share(video: Video = Depends(owned_video), db: Session = Depends(get_db)):
    s = ShareLink(video_id=ready(video).id, token=secrets.token_urlsafe(18))  # 144 random bits, unguessable
    db.add(s)
    db.commit()
    return share_out(s)


@router.delete("/api/videos/{video_id}/shares/{token}")
def revoke_share(token: str, video: Video = Depends(owned_video), db: Session = Depends(get_db)):
    s = db.scalar(select(ShareLink).where(ShareLink.video_id == video.id, ShareLink.token == token))
    if s is None:
        raise HTTPException(404, "Share link not found")
    s.revoked = True
    db.commit()
    return {"ok": True}


def shared_video(token: str, request: Request, db: Session = Depends(get_db)) -> Video:
    ratelimit.check(db, f"share:ip:{ratelimit.client_ip(request)}", 600, timedelta(minutes=10), "Too many requests")
    s = db.scalar(select(ShareLink).where(ShareLink.token == token))
    video = db.get(Video, s.video_id) if s and not s.revoked else None
    if video is None or video.status != VideoStatus.DONE:
        raise HTTPException(404, "This link does not work any more.")
    return video


PUBLIC_KINDS = ("video", "thumbnail", "gif", "srt")


@router.get("/api/public/{token}")
def public_video(token: str, video: Video = Depends(shared_video), db: Session = Depends(get_db)):
    """What anyone with the link sees: the video, its scenes and summary. Never the owner, uploads or quiz answers."""
    kit = kit_of(db, video) or {}
    scenes = db.scalars(select(Scene).where(Scene.video_id == video.id).order_by(Scene.index)).all()
    return {
        "title": video.title,
        "duration_s": video.duration_s,
        "audience": resolve(video.audience)[1]["label"],
        "files": {k: f"/api/public/{token}/files/{k}" for k in PUBLIC_KINDS if getattr(video, FILE_KINDS[k][0])},
        "scenes": [{"index": s.index, "narration": s.narration, "start_time": s.start_time} for s in scenes],
        "summary": kit.get("summary", []),
        "flashcards": kit.get("flashcards", []),
    }


@router.get("/api/public/{token}/files/{kind}")
def public_file(kind: str, video: Video = Depends(shared_video)):
    if kind not in PUBLIC_KINDS or not getattr(video, FILE_KINDS[kind][0]):
        raise HTTPException(404, "Not found")
    attr, media, name = FILE_KINDS[kind]
    return get_storage().response(getattr(video, attr), name, media, inline=True)


# ---------------------------------------------------------------- researcher export

CSV_COLUMNS = [
    "video_id",
    "participant",
    "created_at",
    "audience",
    "language",
    "model_mode",
    "variant",
    "duration_s",
    "make_seconds",
    "scenes",
    "scenes_qwen",
    "scenes_claude",
    "scenes_fallback",
    "tokens_in",
    "tokens_out",
    "llm_calls",
    "pre_score",
    "post_score",
    "gain",
    "rating",
    "clarity",
    "engagement",
    "accuracy",
    "comment",
]


def is_researcher(user: User) -> bool:
    allowed = {e.strip().lower() for e in get_config().researcher_emails.split(",") if e.strip()}
    return user.email in allowed


@router.get("/api/research/export.csv")
def export_csv(scope: str = "mine", user: User = Depends(current_user), db: Session = Depends(get_db)):
    """One row per finished video. scope=all (researchers listed in RESEARCHER_EMAILS) covers every user;
    participants appear only as a stable pseudonym (hash), never by name or email."""
    if scope == "all" and not is_researcher(user):
        raise HTTPException(403, "Only researchers (RESEARCHER_EMAILS) can export everyone's data.")
    q = select(Video).where(Video.status == VideoStatus.DONE).order_by(Video.created_at)
    if scope != "all":
        q = q.where(Video.user_id == user.id)
    videos = db.scalars(q).all()
    salt = get_config().signing_key

    def pseudonym(uid):
        return "P-" + hashlib.sha256(f"{salt}:{uid}".encode()).hexdigest()[:10]

    buf = io.StringIO()
    w = csv.DictWriter(buf, CSV_COLUMNS)
    w.writeheader()
    for v in videos:
        scenes = db.scalars(select(Scene.made_by).where(Scene.video_id == v.id)).all()
        calls = db.scalars(select(LlmUsage).where(LlmUsage.video_id == v.id)).all()
        att = attempts_of(db, v.id, v.user_id)
        fb = db.scalar(select(Feedback).where(Feedback.video_id == v.id, Feedback.user_id == v.user_id))
        pre, post = att.get("pre", {}).get("score"), att.get("post", {}).get("score")
        o = v.options or {}
        w.writerow(
            {
                "video_id": v.id,
                "participant": pseudonym(v.user_id),
                "created_at": as_utc(v.created_at).isoformat(),
                "audience": v.audience,
                "language": o.get("language"),
                "model_mode": o.get("model_mode"),
                "variant": o.get("variant") or "",
                "duration_s": v.duration_s,
                "make_seconds": (
                    round((as_utc(v.finished_at) - as_utc(v.started_at)).total_seconds())
                    if v.started_at and v.finished_at
                    else ""
                ),
                "scenes": len(scenes),
                "scenes_qwen": scenes.count("qwen"),
                "scenes_claude": scenes.count("claude"),
                "scenes_fallback": scenes.count("fallback_layout"),
                "tokens_in": sum(c.tokens_in for c in calls),
                "tokens_out": sum(c.tokens_out for c in calls),
                "llm_calls": len(calls),
                "pre_score": "" if pre is None else round(pre, 3),
                "post_score": "" if post is None else round(post, 3),
                "gain": "" if pre is None or post is None else round(post - pre, 3),
                **(
                    {k: getattr(fb, k) for k in ("rating", "clarity", "engagement", "accuracy", "comment")}
                    if fb
                    else {}
                ),
            }
        )
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="text2video-study.csv"'},
    )
