"""Database tables. Ids are random hex strings so they cannot be guessed from URLs or storage paths."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def new_id() -> str:
    return uuid.uuid4().hex


def utcnow() -> datetime:
    return datetime.now(UTC)


class VideoStatus:
    QUEUED, READING, PLANNING, VOICING, RENDERING = "queued", "reading", "planning", "voicing", "rendering"
    DONE, FAILED = "done", "failed"
    ACTIVE = (READING, PLANNING, VOICING, RENDERING)
    ALL = (QUEUED, *ACTIVE, DONE, FAILED)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), default="")
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    google_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    avatar_url: Mapped[str | None] = mapped_column(String(1024))
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Bumped by "log out everywhere" and password changes: older access tokens stop working at once.
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    claude_key_encrypted: Mapped[str | None] = mapped_column(Text)  # their own Claude key, Fernet-encrypted

    videos: Mapped[list["Video"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    sessions: Mapped[list["AuthSession"]] = relationship(cascade="all, delete-orphan")
    password_resets: Mapped[list["PasswordReset"]] = relationship(cascade="all, delete-orphan")


class Video(Base):
    __tablename__ = "videos"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    parent_video_id: Mapped[str | None] = mapped_column(ForeignKey("videos.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200), default="")
    topic: Mapped[str] = mapped_column(Text, default="")
    audience: Mapped[str] = mapped_column(String(200), default="general")
    subject: Mapped[str | None] = mapped_column(String(64))
    options: Mapped[dict] = mapped_column(JSON, default=dict)  # voice, length, gif, quiz, model mode ...

    status: Mapped[str] = mapped_column(String(16), default=VideoStatus.QUEUED, index=True)
    progress: Mapped[int] = mapped_column(Integer, default=0)  # 0-100
    stage_message: Mapped[str] = mapped_column(String(300), default="")
    error: Mapped[str | None] = mapped_column(Text)

    duration_s: Mapped[float | None] = mapped_column(Float)
    video_path: Mapped[str | None] = mapped_column(String(512))  # storage keys, never absolute paths
    gif_path: Mapped[str | None] = mapped_column(String(512))
    thumbnail_path: Mapped[str | None] = mapped_column(String(512))
    plan_path: Mapped[str | None] = mapped_column(String(512))
    srt_path: Mapped[str | None] = mapped_column(String(512))

    # job bookkeeping for the worker
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    worker_id: Mapped[str | None] = mapped_column(String(64))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="videos")
    events: Mapped[list["JobEvent"]] = relationship(cascade="all, delete-orphan", order_by="JobEvent.id")
    story: Mapped["Story | None"] = relationship(cascade="all, delete-orphan")
    scenes: Mapped[list["Scene"]] = relationship(cascade="all, delete-orphan", order_by="Scene.index")
    llm_usage: Mapped[list["LlmUsage"]] = relationship(cascade="all, delete-orphan", order_by="LlmUsage.id")
    uploads: Mapped[list["Upload"]] = relationship(cascade="all, delete-orphan", order_by="Upload.id")
    feedback: Mapped[list["Feedback"]] = relationship(cascade="all, delete-orphan")
    quiz_attempts: Mapped[list["QuizAttempt"]] = relationship(cascade="all, delete-orphan")
    share_links: Mapped[list["ShareLink"]] = relationship(cascade="all, delete-orphan")


class JobEvent(Base):
    """Progress events written by the worker and streamed to the browser over Server-Sent Events."""

    __tablename__ = "job_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), index=True)
    stage: Mapped[str] = mapped_column(String(32))
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


def _video_fk():
    return mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), index=True)


class Story(Base):
    """The script the story agent wrote (after review) and the final scene plan."""

    __tablename__ = "stories"

    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), primary_key=True)
    story_json: Mapped[dict] = mapped_column(JSON, default=dict)  # title, subject, mood, scenes: narration + visual
    plan_json: Mapped[dict] = mapped_column(JSON, default=dict)  # full plan.json, including "planning"
    reviewer_notes: Mapped[str | None] = mapped_column(Text)
    study_json: Mapped[dict | None] = mapped_column(JSON)  # quiz, flashcards, summary, made_by


class Scene(Base):
    __tablename__ = "scenes"
    __table_args__ = (UniqueConstraint("video_id", "index"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    video_id: Mapped[str] = _video_fk()
    index: Mapped[int] = mapped_column(Integer)  # 0-based
    narration: Mapped[str] = mapped_column(Text, default="")
    scene_json: Mapped[dict] = mapped_column(JSON, default=dict)  # background + elements, as rendered
    made_by: Mapped[str] = mapped_column(String(20), default="plan")  # qwen | claude | fallback_layout | plan
    model: Mapped[str | None] = mapped_column(String(80))
    # primary_ok | primary_fixed (issues were fixed on retry) | fallback | accepted_with_issues | fallback_layout
    outcome: Mapped[str | None] = mapped_column(String(24))
    retries: Mapped[int] = mapped_column(Integer, default=0)
    quality_issues: Mapped[list] = mapped_column(JSON, default=list)
    start_time: Mapped[float | None] = mapped_column(Float)  # seconds into the video (chapter markers)
    duration: Mapped[float | None] = mapped_column(Float)


class LlmUsage(Base):
    """One row per model call while planning a video."""

    __tablename__ = "llm_usage"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    video_id: Mapped[str] = _video_fk()
    model: Mapped[str] = mapped_column(String(80))
    provider: Mapped[str] = mapped_column(String(20), default="ollama")
    step: Mapped[str] = mapped_column(String(40))  # story, review, scene 3, condense 1 ...
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    seconds: Mapped[float] = mapped_column(Float, default=0.0)
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    fell_back: Mapped[bool] = mapped_column(Boolean, default=False)  # this call was Claude taking over from Qwen


class Upload(Base):
    __tablename__ = "uploads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    video_id: Mapped[str] = _video_fk()
    filename: Mapped[str] = mapped_column(String(255))  # as the user named it
    mime_type: Mapped[str | None] = mapped_column(String(120))
    size: Mapped[int] = mapped_column(Integer)
    path: Mapped[str] = mapped_column(String(512))  # storage key
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Feedback(Base):
    __tablename__ = "feedback"
    __table_args__ = tuple(
        CheckConstraint(f"{c} IS NULL OR ({c} BETWEEN 1 AND 5)", name=f"ck_feedback_{c}")
        for c in ("rating", "clarity", "engagement", "accuracy")
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    video_id: Mapped[str] = _video_fk()
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    rating: Mapped[int | None] = mapped_column(Integer)  # 1-5 each
    clarity: Mapped[int | None] = mapped_column(Integer)
    engagement: Mapped[int | None] = mapped_column(Integer)
    accuracy: Mapped[int | None] = mapped_column(Integer)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"
    __table_args__ = (CheckConstraint("phase IN ('pre', 'post')", name="ck_quiz_attempts_phase"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    video_id: Mapped[str] = _video_fk()
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    phase: Mapped[str] = mapped_column(String(4))  # pre = before watching, post = after
    score: Mapped[float] = mapped_column(Float)  # fraction correct, 0-1
    answers_json: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ShareLink(Base):
    __tablename__ = "share_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    video_id: Mapped[str] = _video_fk()
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuthSession(Base):
    """One signed-in browser. Holds the refresh token (hashed); rotated on every refresh."""

    __tablename__ = "auth_sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    family: Mapped[str] = mapped_column(
        String(32), index=True
    )  # all rotations of one login; a reused old token revokes it
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_agent: Mapped[str] = mapped_column(String(300), default="")
    ip: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # replaced by a newer token
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # logged out


class PasswordReset(Base):
    __tablename__ = "password_resets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RateEvent(Base):
    """Counted actions (failed logins, signups, reset emails) for rate limits shared by every API process."""

    __tablename__ = "rate_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(400), index=True)  # e.g. "login:email:a@b.c", "login:ip:1.2.3.4"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
