"""API, job queue, worker job runner and SSE progress, with the pipeline mocked (no LLM, no rendering)."""

import json
import shutil
from datetime import timedelta

import pytest

from backend.app import jobs
from backend.app.models import User, Video, VideoStatus, utcnow


def create(client, **opts):
    return client.post("/api/videos", data={"options": json.dumps({"topic": "Ohm's law", **opts})})


def test_health_reports_each_dependency(client, monkeypatch):
    from backend.app.routes import health

    monkeypatch.setattr(health, "check_ollama", lambda host, model: {"reachable": False, "model_installed": False})
    body = client.get("/health").json()
    assert body["database"]["ok"] and body["storage"]["ok"]
    assert set(body) >= {"ollama", "ffmpeg", "kokoro", "claude", "jobs", "ok"}
    assert body["ok"] is False  # no model -> not ready, but the endpoint itself works


def test_create_list_get_video(client):
    r = create(client, audience="cbse10", model_mode="qwen_only", gif=True)
    assert r.status_code == 201, r.text
    v = r.json()
    assert v["status"] == "queued" and v["options"]["gif"] is True and v["audience"] == "cbse10"
    assert [x["id"] for x in client.get("/api/videos").json()] == [v["id"]]
    assert client.get(f"/api/videos/{v['id']}").json()["topic"] == "Ohm's law"
    assert client.get(f"/api/videos/{v['id']}/files/video").status_code == 404  # not ready yet


@pytest.mark.parametrize(
    "opts,files,code",
    [
        ({"topic": ""}, None, 422),  # nothing to explain
        ({"voice": "nope"}, None, 422),
        ({"duration": 999}, None, 422),
        ({}, [("files", ("x.exe", b"MZ", "application/octet-stream"))], 422),
    ],
)
def test_create_video_rejects_bad_input(client, opts, files, code):
    r = client.post("/api/videos", data={"options": json.dumps({"topic": "t", **opts})}, files=files)
    assert r.status_code == code


def test_upload_is_stored_under_user_and_video(client, env):
    r = client.post(
        "/api/videos",
        data={"options": json.dumps({"topic": ""})},
        files=[("files", ("../../notes.txt", b"Ohm's law: V = IR", "text/plain"))],
    )
    assert r.status_code == 201, r.text
    v = r.json()
    stored = list((env / "storage").rglob("*notes.txt"))
    assert len(stored) == 1 and stored[0].parent.name == "uploads" and stored[0].parent.parent.name == v["id"]


def test_other_users_video_is_not_visible(client, db):
    other = User(email="b@example.com", name="B")
    db.add(other)
    db.flush()
    theirs = Video(user_id=other.id, topic="secret", status=VideoStatus.DONE, video_path=f"{other.id}/x/video.mp4")
    db.add(theirs)
    db.commit()
    assert client.get(f"/api/videos/{theirs.id}").status_code == 404
    assert client.get(f"/api/videos/{theirs.id}/files/video").status_code == 404
    assert client.get(f"/api/videos/{theirs.id}/events").status_code == 404
    assert client.get("/api/videos").json() == []


def test_claim_is_exclusive_and_oldest_first(client, db):
    a, b = create(client).json()["id"], create(client).json()["id"]
    assert jobs.claim_next(db, "w1") == a
    assert jobs.claim_next(db, "w2") == b
    assert jobs.claim_next(db, "w3") is None
    assert db.get(Video, a).attempts == 1


def test_stale_job_is_retried_then_failed(client, db):
    vid = create(client).json()["id"]
    for expected in ("requeued", "failed"):
        assert jobs.claim_next(db, "w") == vid
        db.get(Video, vid).heartbeat_at = utcnow() - timedelta(hours=1)
        db.commit()
        assert jobs.requeue_stale(db, 60, max_attempts=2) == [(vid, expected)]
    db.expire_all()
    assert db.get(Video, vid).status == "failed"


def test_events_move_status_and_progress_forward(client, db):
    vid = create(client).json()["id"]
    jobs.claim_next(db, "w")
    jobs.record_event(db, vid, {"stage": "scene", "status": "done", "index": 2, "total": 4, "made_by": "qwen"})
    db.expire_all()
    v = db.get(Video, vid)
    assert v.status == "planning" and v.progress == 32 and v.stage_message == "Scene 2/4 planned by Qwen"
    jobs.record_event(db, vid, {"stage": "story", "status": "start"})  # an earlier stage never lowers progress
    db.expire_all()
    assert db.get(Video, vid).progress == 32


SCENE = {
    "narration": "Current is the flow of charge.",
    "visual": "a wire",
    "background": "lab",
    "elements": [{"type": "equation", "lines": ["V = IR"]}],
}
PLAN = {
    "title": "Ohm's Law",
    "subject": "physics",
    "audience": "cbse10",
    "mood": "calm",
    "scenes": [SCENE],
    "planning": {
        "review": {"status": "off", "issues": []},
        "scenes": [
            {
                "index": 0,
                "made_by": "qwen",
                "model": "qwen3:8b",
                "outcome": "primary_fixed",
                "retries": 1,
                "issues": ["no equation"],
            }
        ],
        "calls": [
            {
                "step": "story",
                "model": "qwen3:8b",
                "provider": "ollama",
                "tokens_in": 500,
                "tokens_out": 200,
                "seconds": 20.5,
                "attempts": 1,
                "ok": True,
                "fell_back": False,
            },
            {
                "step": "scene 1",
                "model": "qwen3:8b",
                "provider": "ollama",
                "tokens_in": 300,
                "tokens_out": 90,
                "seconds": 6.0,
                "attempts": 2,
                "ok": True,
                "fell_back": False,
            },
        ],
    },
}
TIMELINE = {"scenes": [{**SCENE, "duration": 2.0, "start_time": 0.0, "speech": 1.5}]}


def fake_pipeline(tiny_mp4, seen):
    def run(topic=None, plan=None, settings=None, progress=None, log=print, on_event=None):
        seen["settings"] = settings
        folder = settings.extra["out_folder"]
        for e in (
            {"stage": "story", "status": "done", "title": "Ohm's Law"},
            {"stage": "scene", "status": "done", "index": 1, "total": 1, "made_by": "qwen"},
            {"stage": "voice", "index": 1, "total": 1},
            {"stage": "render", "index": 1, "total": 1},
            {"stage": "done", "duration_s": 2.0},
        ):
            on_event(e)
        shutil.copy(tiny_mp4, f"{folder}/video.mp4")
        for name, body in (("plan.json", PLAN), ("timeline.json", TIMELINE)):
            with open(f"{folder}/{name}", "w") as f:
                json.dump(body, f)
        open(f"{folder}/subtitles.srt", "w").close()
        return {
            "video": f"{folder}/video.mp4",
            "plan": f"{folder}/plan.json",
            "timeline": f"{folder}/timeline.json",
            "subtitles": f"{folder}/subtitles.srt",
            "folder": folder,
        }

    return run


def test_job_runs_and_progress_streams_over_sse(client, db, env, tiny_mp4, monkeypatch):
    from backend import worker

    seen = {}
    monkeypatch.setattr("text2video.pipeline.run", fake_pipeline(tiny_mp4, seen))
    monkeypatch.setattr(worker.get_config(), "anthropic_api_key", "sk-test")
    vid = create(client, model_mode="qwen_only", resolution="480", voice="bf_emma").json()["id"]
    assert jobs.claim_next(db, "w") == vid
    worker.run_job(vid)

    st = seen["settings"]
    assert (st.fallback, st.review, st.width, st.lang) == ("none", "off", 854, "en-gb")
    assert "ANTHROPIC_API_KEY" not in __import__("os").environ  # Qwen-only jobs never see the Claude key

    v = client.get(f"/api/videos/{vid}").json()
    assert v["status"] == "done" and v["progress"] == 100 and v["title"] == "Ohm's Law" and v["duration_s"] == 2.0
    assert set(v["files"]) >= {"video", "thumbnail", "plan", "srt"}
    r = client.get(v["files"]["video"])
    assert r.status_code == 200 and r.headers["content-type"] == "video/mp4"
    assert client.get(v["files"]["thumbnail"]).headers["content-type"] == "image/jpeg"

    with client.stream("GET", f"/api/videos/{vid}/events") as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        body = "".join(r.iter_text())
    kinds = [line.split(": ", 1)[1] for line in body.splitlines() if line.startswith("event: ")]
    assert kinds.count("progress") == 7 and kinds[-1] == "end"  # 5 pipeline + finished + study kit
    assert '"made_by": "qwen"' in body
    # resume after the 3rd event: only the later ones are sent again
    with client.stream("GET", f"/api/videos/{vid}/events", headers={"Last-Event-ID": "3"}) as r:
        assert "".join(r.iter_text()).count("event: progress") == 4


def test_failed_job_reports_error(client, db, monkeypatch):
    from backend import worker

    def boom(**kw):
        raise RuntimeError("Cannot reach Ollama")

    monkeypatch.setattr("text2video.pipeline.run", boom)
    vid = create(client).json()["id"]
    jobs.claim_next(db, "w")
    worker.run_job(vid)
    v = client.get(f"/api/videos/{vid}").json()
    assert v["status"] == "failed" and "Cannot reach Ollama" in v["error"]


class DeadProcess:
    exitcode = -9  # killed, e.g. out of memory

    def is_alive(self):
        return False

    def join(self, timeout=None):
        pass


def test_worker_requeues_a_job_whose_process_died(client, db):
    from backend.worker import Worker

    vid = create(client).json()["id"]
    jobs.claim_next(db, "w")
    w = Worker()
    w.running[vid] = DeadProcess()
    w.reap(db)
    db.expire_all()
    v = db.get(Video, vid)
    assert w.running == {} and v.status == "queued" and v.attempts == 1  # will be retried once more


def test_clean_shutdown_returns_job_without_using_an_attempt(client, db):
    vid = create(client).json()["id"]
    jobs.claim_next(db, "w")
    jobs.release(db, vid)
    db.expire_all()
    v = db.get(Video, vid)
    assert (v.status, v.attempts) == ("queued", 0)
