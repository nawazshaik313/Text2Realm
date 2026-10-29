"""The pipeline hooks added for the web app: Router call records and on_event. Old behaviour must not change."""

import json
import os

from text2video.llm import LLMError
from text2video.pipeline import Settings, run
from text2video.planner import Router

from .conftest import ROOT


class FakeLLM:
    def __init__(self, model, provider, answers):
        self.model, self.provider, self.answers = model, provider, list(answers)
        self.tokens, self.usage, self.last_attempts = [0, 0], [0, 0], 0

    def chat_json(self, system, user, validate=None, retries=2, label=""):
        self.last_attempts = 1
        self.tokens[0] += 100
        self.tokens[1] += 20
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            self.last_attempts = retries + 1
            raise a
        return validate(a) if validate else a


def test_router_records_which_model_answered():
    qwen = FakeLLM("qwen3:8b", "ollama", [{"x": 1}])
    r = Router(qwen, None, log=lambda *_: None)
    assert r.ask("s", "u", None, "scene 1") == {"x": 1}
    assert r.outcomes["scene 1"] == {
        "model": "qwen3:8b",
        "provider": "ollama",
        "outcome": "primary_ok",
        "retries": 0,
        "issues": [],
    }
    call = r.calls[0]
    assert (call["step"], call["ok"], call["fell_back"], call["tokens_in"], call["tokens_out"]) == (
        "scene 1",
        True,
        False,
        100,
        20,
    )


def test_router_records_fallback_to_claude():
    qwen = FakeLLM("qwen3:8b", "ollama", [LLMError("bad json")])
    claude = FakeLLM("claude-x", "claude", [{"ok": True}])
    r = Router(qwen, claude, log=lambda *_: None)
    assert r.ask("s", "u", None, "story") == {"ok": True}
    assert [c["model"] for c in r.calls] == ["qwen3:8b", "claude-x"]
    assert r.calls[0]["ok"] is False and r.calls[1]["fell_back"] is True
    assert r.outcomes["story"]["provider"] == "claude" and r.outcomes["story"]["outcome"] == "fallback"
    assert r.outcomes["story"]["retries"] == 3  # 3 failed Qwen attempts + 1 Claude attempt - 1


def test_run_without_on_event_and_with_it(tmp_path):
    """Render a bundled example plan (no LLM) with silent voice; events cover voice, render, assemble, done."""
    with open(os.path.join(ROOT, "examples", "water_cycle.json")) as f:
        plan = json.load(f)
    plan["scenes"] = plan["scenes"][:2]
    events, coarse = [], []
    folder = tmp_path / "out"
    st = Settings(
        tts_engine="silent",
        width=320,
        height=180,
        fps=8,
        quality="draft",
        music=False,
        workers=1,
        out_dir=str(tmp_path),
        extra={"out_folder": str(folder)},
    )
    res = run(
        plan=plan, settings=st, log=lambda *_: None, on_event=events.append, progress=lambda *a: coarse.append(a[0])
    )
    assert res["folder"] == str(folder) and os.path.isfile(folder / "video.mp4")
    stages = [e["stage"] for e in events]
    assert stages[0] == "story" and events[0]["status"] == "skipped"
    assert stages.count("voice") == 2 and stages.count("render") == 2
    assert {"assemble", "done"} <= set(stages) and stages[-1] == "done"
    assert events[-1]["duration_s"] > 0
    assert {"voice", "render", "done"} <= set(coarse)  # the original progress callback still fires
