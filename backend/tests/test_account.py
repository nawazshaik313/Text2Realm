"""Create-page options, the encrypted Claude key, dashboard stats, delete / retry, profile and account deletion."""

import json
import os

from backend.app.models import User, Video, VideoStatus

from .conftest import PASSWORD
from .test_api_jobs import fake_pipeline

KEY = "sk-ant-api03-" + "x" * 40 + "WXYZ"


def test_options_lists_presets_voices_and_languages(client):
    o = client.get("/api/options").json()
    assert {"cbse10", "pu", "be", "general"} <= {a["value"] for a in o["audiences"]}
    assert {"hf_alpha", "af_heart"} <= {v["value"] for v in o["voices"]}
    hindi = next(lang for lang in o["languages"] if lang["value"] == "Hindi")
    assert hindi["voices"] == ["hf_alpha", "hm_omega"]
    assert ".pdf" in o["upload"]["types"] and o["claude"] == {
        "user_key": False,
        "user_key_last4": None,
        "server_key": False,
    }


def test_claude_key_is_encrypted_and_never_returned(client, db):
    assert client.put("/api/settings/claude-key", json={"key": "not-a-claude-key-at-all-123"}).status_code == 422
    r = client.put("/api/settings/claude-key", json={"key": KEY})
    assert r.json()["claude"] == {"user_key": True, "user_key_last4": "WXYZ", "server_key": False}
    stored = db.query(User).filter_by(email="a@example.com").one().claude_key_encrypted
    assert stored and KEY not in stored and "sk-ant" not in stored
    assert KEY not in client.get("/api/settings").text
    assert client.delete("/api/settings/claude-key").json()["claude"]["user_key"] is False


def test_claude_mode_needs_a_key(client):
    make = lambda: client.post("/api/videos", data={"options": json.dumps({"topic": "t", "model_mode": "qwen_claude"})})
    r = make()
    assert r.status_code == 422 and r.json()["detail"]["field"] == "model_mode"
    client.put("/api/settings/claude-key", json={"key": KEY})
    assert make().status_code == 201


def test_worker_uses_the_users_own_claude_key(client, db, tiny_mp4, monkeypatch):
    from backend import worker
    from backend.app import jobs

    seen = {}

    def run(**kw):
        seen["key"] = os.environ.get("ANTHROPIC_API_KEY")
        return fake_pipeline(tiny_mp4, {})(**kw)

    monkeypatch.setattr("text2video.pipeline.run", run)
    client.put("/api/settings/claude-key", json={"key": KEY})
    vid = client.post("/api/videos", data={"options": json.dumps({"topic": "t", "model_mode": "qwen_claude"})}).json()[
        "id"
    ]
    jobs.claim_next(db, "w")
    worker.run_job(vid)
    assert seen["key"] == KEY
    os.environ.pop("ANTHROPIC_API_KEY", None)
    vid2 = client.post("/api/videos", data={"options": json.dumps({"topic": "t", "model_mode": "qwen_only"})}).json()[
        "id"
    ]
    jobs.claim_next(db, "w")
    worker.run_job(vid2)
    assert seen["key"] is None  # Qwen-only jobs never see any Claude key


def test_stats(client, db, tiny_mp4, monkeypatch):
    from backend import worker
    from backend.app import jobs

    monkeypatch.setattr("text2video.pipeline.run", fake_pipeline(tiny_mp4, {}))
    vid = client.post("/api/videos", data={"options": json.dumps({"topic": "t"})}).json()["id"]
    client.post("/api/videos", data={"options": json.dumps({"topic": "u"})})
    jobs.claim_next(db, "w")
    worker.run_job(vid)
    s = client.get("/api/stats").json()
    assert s["videos"] == {"total": 2, "done": 1, "failed": 0, "queued": 1, "active": 0}
    assert s["scenes_by"] == {"qwen": 1} and s["llm"]["calls"] == 2 and s["llm"]["tokens_in"] == 800
    assert len(s["per_day"]) == 14 and s["per_day"][-1]["count"] == 2


def test_delete_and_retry_video(client, db, env):
    vid = client.post(
        "/api/videos",
        data={"options": json.dumps({"topic": "t"})},
        files=[("files", ("n.txt", b"notes", "text/plain"))],
    ).json()["id"]
    assert client.post(f"/api/videos/{vid}/retry").status_code == 409  # not failed
    v = db.get(Video, vid)
    v.status, v.error, v.attempts = VideoStatus.FAILED, "boom", 2
    db.commit()
    r = client.post(f"/api/videos/{vid}/retry")
    assert r.status_code == 200 and r.json()["status"] == "queued" and r.json()["error"] is None
    db.expire_all()
    v = db.get(Video, vid)
    v.status = VideoStatus.RENDERING
    db.commit()
    assert client.delete(f"/api/videos/{vid}").status_code == 409  # being made
    v.status = VideoStatus.DONE
    db.commit()
    assert client.delete(f"/api/videos/{vid}").json() == {"ok": True}
    assert client.get(f"/api/videos/{vid}").status_code == 404
    assert not list((env / "storage").rglob("n.txt"))


def test_profile_and_delete_account(client, db, env):
    assert client.patch("/auth/me", json={"name": "Nawaz"}).json()["name"] == "Nawaz"
    client.post(
        "/api/videos",
        data={"options": json.dumps({"topic": "t"})},
        files=[("files", ("n.txt", b"notes", "text/plain"))],
    )
    r = client.request("DELETE", "/auth/me", json={"confirm_email": "wrong@example.com", "password": PASSWORD})
    assert r.status_code == 400 and r.json()["detail"]["field"] == "confirm_email"
    r = client.request("DELETE", "/auth/me", json={"confirm_email": "a@example.com", "password": "nope"})
    assert r.status_code == 400 and r.json()["detail"]["field"] == "password"
    r = client.request("DELETE", "/auth/me", json={"confirm_email": "A@example.com", "password": PASSWORD})
    assert r.json() == {"ok": True}
    assert client.get("/auth/me").status_code == 401
    assert db.query(User).count() == 0 and db.query(Video).count() == 0
    assert not list((env / "storage").rglob("n.txt"))
