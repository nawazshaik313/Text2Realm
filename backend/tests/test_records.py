"""Phase A2: every finished run fills stories / scenes / llm_usage; uploads, cascades and constraints."""

import json

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from backend.app import jobs
from backend.app.models import Feedback, JobEvent, LlmUsage, QuizAttempt, Scene, ShareLink, Story, Upload, User, Video
from backend.app.results import save_run_records

from .test_api_jobs import PLAN, TIMELINE, create, fake_pipeline


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_finished_run_fills_story_scenes_and_usage(client, db, tiny_mp4, monkeypatch):
    from backend import worker

    monkeypatch.setattr("text2video.pipeline.run", fake_pipeline(tiny_mp4, {}))
    vid = create(client).json()["id"]
    jobs.claim_next(db, "w")
    worker.run_job(vid)
    db.expire_all()

    story = db.get(Story, vid)
    assert story.story_json["title"] == "Ohm's Law" and story.story_json["scenes"][0]["visual"] == "a wire"
    assert story.plan_json["planning"]["calls"][0]["step"] == "story"
    scenes = client.get(f"/api/videos/{vid}/scenes").json()
    assert scenes == [
        {
            "index": 0,
            "narration": "Current is the flow of charge.",
            "made_by": "qwen",
            "model": "qwen3:8b",
            "outcome": "primary_fixed",
            "retries": 1,
            "quality_issues": ["no equation"],
            "start_time": 0.0,
            "duration": 2.0,
            "background": "lab",
            "elements": [{"type": "equation", "lines": ["V = IR"]}],
        }
    ]
    usage = client.get(f"/api/videos/{vid}/usage").json()
    assert [(u["step"], u["tokens_in"], u["attempts"], u["fell_back"]) for u in usage] == [
        ("story", 500, 1, False),
        ("scene 1", 300, 2, False),
    ]


def test_saving_twice_replaces_rows(client, db):
    vid = create(client).json()["id"]
    video = db.get(Video, vid)
    for _ in range(2):
        save_run_records(db, video, PLAN, TIMELINE)
        db.commit()
    assert (count(db, Story), count(db, Scene), count(db, LlmUsage)) == (1, 1, 2)


def test_plan_without_planning_block_is_marked_plan(client, db):
    vid = create(client).json()["id"]
    save_run_records(db, db.get(Video, vid), {"title": "x", "scenes": [{"narration": "hi"}]}, {"scenes": []})
    db.commit()
    assert db.scalar(select(Scene.made_by)) == "plan" and count(db, LlmUsage) == 0


def test_uploads_are_recorded(client, db):
    r = client.post(
        "/api/videos",
        data={"options": json.dumps({"topic": ""})},
        files=[("files", ("chapter 11.pdf", b"%PDF-1.4 fake", "application/pdf"))],
    )
    u = db.scalars(select(Upload)).one()
    assert (u.video_id, u.filename, u.mime_type, u.size) == (r.json()["id"], "chapter 11.pdf", "application/pdf", 13)
    assert u.path.endswith("/uploads/00-chapter_11.pdf")


def fill_everything(db, video, user):
    save_run_records(db, video, PLAN, TIMELINE)
    db.add_all(
        [
            Feedback(video_id=video.id, user_id=user.id, rating=5, clarity=4),
            QuizAttempt(video_id=video.id, user_id=user.id, phase="pre", score=0.4, answers_json=[1, 0]),
            ShareLink(video_id=video.id, token="t" * 32),
            Upload(video_id=video.id, filename="a.pdf", size=1, path="x"),
            JobEvent(video_id=video.id, stage="done", data={}),
        ]
    )
    db.commit()


@pytest.mark.parametrize("delete", ["video", "user"])
def test_deleting_a_video_or_user_removes_all_its_rows(client, db, delete):
    vid = create(client).json()["id"]
    video = db.get(Video, vid)
    fill_everything(db, video, video.user)
    db.delete(video if delete == "video" else video.user)
    db.commit()
    for model in (Story, Scene, LlmUsage, Feedback, QuizAttempt, ShareLink, Upload, JobEvent):
        assert count(db, model) == 0, model.__tablename__
    assert count(db, User) == (1 if delete == "video" else 0)


@pytest.mark.parametrize(
    "row",
    [
        lambda v, u: Feedback(video_id=v, user_id=u, rating=6),
        lambda v, u: QuizAttempt(video_id=v, user_id=u, phase="mid", score=1),
    ],
)
def test_database_rejects_out_of_range_values(client, db, row):
    video = db.get(Video, create(client).json()["id"])
    db.add(row(video.id, video.user_id))
    with pytest.raises(IntegrityError):
        db.commit()
