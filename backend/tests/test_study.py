"""Study kit, pre/post quiz, ratings, simpler/deeper versions, scene edits, share links, PDF and CSV export."""

import csv
import io
import json

import pytest

from backend.app import jobs
from backend.app.models import Story, Video
from backend.app.study import kit_from_plan, validate_kit

from .conftest import new_client
from .test_api_jobs import fake_pipeline

KIT = {
    "quiz": [
        {"question": f"Q{i}?", "options": ["a", "b", "c", "d"], "answer": i % 4, "why": "because"} for i in range(5)
    ],
    "flashcards": [{"front": f"term {i}", "back": f"meaning {i}"} for i in range(6)],
    "summary": ["one.", "two.", "three.", "four."],
}


@pytest.fixture()
def done_video(client, db, tiny_mp4, monkeypatch):
    """A finished video whose study kit came from the model (KIT)."""
    from backend import worker

    monkeypatch.setattr("text2video.pipeline.run", fake_pipeline(tiny_mp4, {}))
    monkeypatch.setattr("backend.app.study.make_study_kit", lambda *a, **k: KIT)
    vid = client.post(
        "/api/videos",
        data={"options": json.dumps({"topic": "Ohm's law"})},
        files=[("files", ("notes.txt", b"V = IR", "text/plain"))],
    ).json()["id"]
    jobs.claim_next(db, "w")
    worker.run_job(vid)
    return vid


def test_validate_kit_explains_problems():
    assert validate_kit(KIT)["quiz"][1]["answer"] == 1
    with pytest.raises(ValueError, match="quiz questions"):
        validate_kit({**KIT, "quiz": [{"question": "x", "options": ["a", "b", "c"], "answer": 7}]})


def test_kit_from_plan_without_model():
    kit = kit_from_plan(
        {
            "scenes": [
                {
                    "narration": "Current flows. It is measured in amperes.",
                    "elements": [
                        {"type": "quiz", "question": "Unit of current?", "options": ["volt", "ampere"], "answer": 1}
                    ],
                }
            ]
        }
    )
    assert (
        kit["quiz"][0]["answer"] == 1
        and kit["summary"] == ["Current flows."]
        and kit["flashcards"][0]["front"] == "Scene 1"
    )


def test_study_kit_and_quiz_hide_answers_until_post(client, done_video):
    s = client.get(f"/api/videos/{done_video}/study").json()
    assert s["status"] == "ready" and s["made_by"] == "model" and len(s["flashcards"]) == 6
    assert "answer" not in s["quiz"][0]
    assert client.post(f"/api/videos/{done_video}/quiz", json={"phase": "pre", "answers": [0]}).status_code == 422
    pre = client.post(f"/api/videos/{done_video}/quiz", json={"phase": "pre", "answers": [0, 0, 0, 0, 0]}).json()
    assert pre == {"phase": "pre", "correct": 2, "total": 5, "score": 0.4}  # key is [0, 1, 2, 3, 0]
    assert "answer" not in client.get(f"/api/videos/{done_video}/study").json()["quiz"][0]
    post = client.post(f"/api/videos/{done_video}/quiz", json={"phase": "post", "answers": [0, 1, 2, 3, 0]}).json()
    assert post["correct"] == 5 and post["quiz"][2]["answer"] == 2
    s = client.get(f"/api/videos/{done_video}/study").json()
    assert s["attempts"]["pre"]["score"] == 0.4 and s["attempts"]["post"]["score"] == 1.0 and "why" in s["quiz"][0]


def test_study_kit_falls_back_to_plan_when_model_fails(client, db, tiny_mp4, monkeypatch):
    from backend import worker

    monkeypatch.setattr("text2video.pipeline.run", fake_pipeline(tiny_mp4, {}))
    vid = client.post("/api/videos", data={"options": json.dumps({"topic": "t"})}).json()["id"]
    jobs.claim_next(db, "w")
    worker.run_job(vid)
    s = client.get(f"/api/videos/{vid}/study").json()
    assert s["made_by"] == "plan" and s["summary"] == ["Current is the flow of charge."]
    assert client.get(f"/api/videos/{vid}").json()["status"] == "done"


def test_feedback_is_one_per_user_and_validated(client, done_video):
    assert client.get(f"/api/videos/{done_video}/feedback").json() is None
    assert client.put(f"/api/videos/{done_video}/feedback", json={"rating": 6}).status_code == 422
    client.put(f"/api/videos/{done_video}/feedback", json={"rating": 4, "clarity": 5, "comment": " nice "})
    r = client.put(f"/api/videos/{done_video}/feedback", json={"rating": 5, "clarity": 5, "comment": "great"}).json()
    assert r["rating"] == 5 and r["comment"] == "great"


def test_variants_copy_uploads_and_shift_audience(client, db, env, done_video):
    db.get(Video, done_video).audience = "cbse10"
    db.commit()
    simpler = client.post(f"/api/videos/{done_video}/variant", json={"kind": "simpler"}).json()
    deeper = client.post(f"/api/videos/{done_video}/variant", json={"kind": "deeper"}).json()
    assert (simpler["audience"], deeper["audience"]) == ("school", "pu")
    assert simpler["parent_video_id"] == done_video and "SIMPLER" in simpler["topic"]
    assert len(list((env / "storage").rglob("*notes.txt"))) == 3
    ids = [v["id"] for v in client.get(f"/api/videos/{simpler['id']}/versions").json()]
    assert ids == [done_video, simpler["id"], deeper["id"]]


def test_edit_scene_renders_new_version_without_model(client, db, tiny_mp4, monkeypatch, done_video):
    from backend import worker

    seen = {}

    def run(topic=None, plan=None, **kw):
        seen["topic"], seen["plan"] = topic, plan
        return fake_pipeline(tiny_mp4, {})(topic=topic, plan=plan, **kw)

    monkeypatch.setattr("text2video.pipeline.run", run)
    assert (
        client.post(f"/api/videos/{done_video}/edit", json={"scenes": [{"index": 9, "narration": "x"}]}).status_code
        == 422
    )
    r = client.post(f"/api/videos/{done_video}/edit", json={"scenes": [{"index": 0, "narration": "Edited words."}]})
    assert r.status_code == 201
    child = r.json()["id"]
    jobs.claim_next(db, "w")
    worker.run_job(child)
    assert seen["topic"] is None and seen["plan"]["scenes"][0]["narration"] == "Edited words."
    assert "planning" not in seen["plan"]
    assert db.get(Story, child).study_json["made_by"] == "copied"


def test_share_link_public_view_and_revoke(app, client, done_video):
    link = client.post(f"/api/videos/{done_video}/shares").json()
    assert link["url"].endswith(link["token"])
    with new_client(app) as stranger:
        pub = stranger.get(f"/api/public/{link['token']}").json()
        assert pub["title"] == "Ohm's Law" and "quiz" not in pub and "email" not in json.dumps(pub)
        assert stranger.get(pub["files"]["video"]).headers["content-type"] == "video/mp4"
        assert stranger.get(f"/api/videos/{done_video}").status_code == 401
        assert client.delete(f"/api/videos/{done_video}/shares/{link['token']}").json() == {"ok": True}
        assert stranger.get(f"/api/public/{link['token']}").status_code == 404
        assert stranger.get(f"/api/public/{link['token']}/files/video").status_code == 404
    assert client.get(f"/api/videos/{done_video}/shares").json() == []


def test_summary_pdf(client, done_video):
    r = client.get(f"/api/videos/{done_video}/summary.pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and "attachment" in r.headers["content-disposition"]


def test_csv_export_mine_and_researcher_scope(client, done_video, monkeypatch):
    client.post(f"/api/videos/{done_video}/quiz", json={"phase": "pre", "answers": [0, 0, 0, 0, 0]})
    client.post(f"/api/videos/{done_video}/quiz", json={"phase": "post", "answers": [0, 1, 2, 3, 0]})
    client.put(f"/api/videos/{done_video}/feedback", json={"rating": 4})
    rows = list(csv.DictReader(io.StringIO(client.get("/api/research/export.csv").text)))
    assert len(rows) == 1 and rows[0]["gain"] == "0.6" and rows[0]["rating"] == "4" and rows[0]["scenes_qwen"] == "1"
    assert (
        rows[0]["participant"].startswith("P-") and "a@example.com" not in client.get("/api/research/export.csv").text
    )
    assert client.get("/api/research/export.csv?scope=all").status_code == 403
    from backend.app.config import get_config

    monkeypatch.setattr(get_config(), "researcher_emails", "A@example.com")
    assert client.get("/api/research/export.csv?scope=all").status_code == 200
