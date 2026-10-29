"""What the Create page can offer, the user's own settings (Claude key) and the dashboard numbers."""

from collections import Counter
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from text2video.audiences import AUDIENCES
from text2video.tts import KOKORO_VOICES

from ..config import get_config
from ..db import get_db
from ..deps import current_user
from ..models import LlmUsage, Scene, User, Video, VideoStatus, utcnow
from ..secretbox import decrypt, encrypt
from ..security import as_utc

router = APIRouter(prefix="/api", tags=["account"])

# Narration languages. Kokoro has English and Hindi voices only; other languages are not offered yet
# (there is no Kannada voice, see README).
LANGUAGES = [
    {"value": "English", "label": "English", "voices": [v for v in KOKORO_VOICES if v[0] in "ab"]},
    {"value": "Hindi", "label": "Hindi (हिन्दी)", "voices": ["hf_alpha", "hm_omega"]},
]


def claude_status(user: User) -> dict:
    key = decrypt(user.claude_key_encrypted)
    return {
        "user_key": bool(key),
        "user_key_last4": key[-4:] if key else None,
        "server_key": bool(get_config().anthropic_api_key),
    }


@router.get("/options")
def options(user: User = Depends(current_user)):
    from .videos import MAX_FILES, UPLOAD_TYPES

    cfg = get_config()
    return {
        "audiences": [
            {"value": k, "label": a["label"], "duration": a["duration"], "quiz": a["quiz"]}
            for k, a in AUDIENCES.items()
        ],
        "voices": [
            {
                "value": k,
                "label": label,
                "language": "Hindi" if k[0] == "h" else "English",
                "accent": {"a": "US", "b": "UK", "h": "IN"}.get(k[0], ""),
            }
            for k, label in KOKORO_VOICES.items()
        ],
        "languages": LANGUAGES,
        "upload": {"types": sorted(UPLOAD_TYPES), "max_files": MAX_FILES, "max_mb": cfg.max_upload_mb},
        "claude": claude_status(user),
        "model": cfg.ollama_model,
        "researcher": user.email in {e.strip().lower() for e in cfg.researcher_emails.split(",") if e.strip()},
        "limits": {"videos_per_hour": cfg.videos_per_hour, "max_queued": cfg.max_queued_videos},
    }


class ClaudeKeyIn(BaseModel):
    key: str = Field(min_length=20, max_length=300)


@router.get("/settings")
def get_settings(user: User = Depends(current_user)):
    return {"claude": claude_status(user)}


@router.put("/settings/claude-key")
def set_claude_key(body: ClaudeKeyIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    key = body.key.strip()
    if not key.startswith("sk-ant-"):
        raise HTTPException(
            422, {"message": "That does not look like a Claude API key (it starts with sk-ant-).", "field": "key"}
        )
    user.claude_key_encrypted = encrypt(key)
    db.commit()
    return {"claude": claude_status(user)}


@router.delete("/settings/claude-key")
def delete_claude_key(user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.claude_key_encrypted = None
    db.commit()
    return {"claude": claude_status(user)}


@router.get("/stats")
def stats(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Dashboard numbers for the signed-in user. Computed in Python so it works the same on SQLite and PostgreSQL."""
    videos = db.scalars(select(Video).where(Video.user_id == user.id)).all()
    ids = [v.id for v in videos]
    status = Counter(v.status for v in videos)
    done = [v for v in videos if v.status == VideoStatus.DONE]
    make_times = [
        (as_utc(v.finished_at) - as_utc(v.started_at)).total_seconds() for v in done if v.started_at and v.finished_at
    ]
    made_by = Counter(db.scalars(select(Scene.made_by).where(Scene.video_id.in_(ids))).all()) if ids else Counter()
    calls = db.scalars(select(LlmUsage).where(LlmUsage.video_id.in_(ids))).all() if ids else []
    today = utcnow().date()
    per_day = Counter(as_utc(v.created_at).date() for v in videos if v.created_at)
    return {
        "videos": {
            "total": len(videos),
            "done": status[VideoStatus.DONE],
            "failed": status[VideoStatus.FAILED],
            "queued": status[VideoStatus.QUEUED],
            "active": sum(status[s] for s in VideoStatus.ACTIVE),
        },
        "minutes_made": round(sum(v.duration_s or 0 for v in done) / 60, 1),
        "avg_make_seconds": round(sum(make_times) / len(make_times)) if make_times else None,
        "scenes_by": dict(made_by),
        "llm": {
            "calls": len(calls),
            "tokens_in": sum(c.tokens_in for c in calls),
            "tokens_out": sum(c.tokens_out for c in calls),
            "seconds": round(sum(c.seconds for c in calls), 1),
            "claude_calls": sum(1 for c in calls if c.provider == "claude"),
            "failed_calls": sum(1 for c in calls if not c.ok),
        },
        "per_day": [
            {"date": (today - timedelta(days=i)).isoformat(), "count": per_day[today - timedelta(days=i)]}
            for i in range(13, -1, -1)
        ],
    }
