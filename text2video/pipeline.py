"""End-to-end pipeline: text -> plan (LLM) -> voice (TTS) -> timeline -> frames -> audio mix -> MP4."""
import json
import os
import re
import time
from dataclasses import dataclass, asdict, field

import numpy as np
import soundfile as sf

from .llm import LLM, LLMError
from .planner import make_plan, Router
from .ingest import load_inputs
from .schema import normalize_plan
from .tts import TTS, SR
from . import music as music_mod
from .interactive import write_player
from .video import render_video, mux, need_ffmpeg, make_gif

LEAD, TAIL, MIN_SCENE = 0.45, 0.85, 3.0


@dataclass
class Settings:
    # LLM (script + scene planning)
    model: str = "qwen3:8b"
    host: str = "http://localhost:11434"
    provider: str = "ollama"            # "ollama" (local), "openai" (LM Studio / llama.cpp), "claude" (Claude API)
    temperature: float = 0.5
    fallback: str = "auto"              # auto = use Claude when ANTHROPIC_API_KEY is set | claude | none
    fallback_model: str = "claude-sonnet-5-5"
    review: str = "auto"                # auto = teacher review by Claude when available | on | off
    duration: int = 0                   # target seconds, 0 = preset for the audience
    scenes: int = 0                     # 0 = auto
    audience: str = "general"           # primary | school | cbse10 | pu | be | college | general | free text
    language: str = "English"
    quiz: str = "auto"                  # auto (from audience) | on | off
    # input documents
    inputs: list = field(default_factory=list)   # PDFs, screenshots, txt, docx, pptx
    ocr: str = "auto"                   # auto | vision | tesseract | claude
    vision_model: str = ""              # e.g. qwen2.5vl:7b (Ollama) for reading screenshots/formulas
    # voice
    tts_engine: str = "auto"            # auto | kokoro | say | silent
    voice: str = "af_heart"
    lang: str = "en-us"
    speed: float = 1.0
    models_dir: str = "models"
    # video
    width: int = 1280
    height: int = 720
    fps: int = 24
    quality: str = "high"               # high (2x supersampling) | draft (fast)
    captions: bool = True
    music: bool = True
    music_volume: float = 0.16
    gif: bool = False
    workers: int = 4
    out_dir: str = "output"
    extra: dict = field(default_factory=dict)


def build_router(st, log=print):
    """Primary = local model; fallback = Claude when a key is available."""
    primary = LLM(st.model, st.host, st.provider, st.temperature, log=log)
    fallback = None
    if st.fallback != "none" and st.provider != "claude":
        if os.environ.get("ANTHROPIC_API_KEY"):
            fallback = LLM(st.fallback_model, provider="claude", temperature=0.4, log=log)
        elif st.fallback == "claude":
            raise LLMError("--fallback claude needs ANTHROPIC_API_KEY to be set")
    try:
        primary.check()
    except LLMError as e:
        if not fallback:
            raise
        log(f"Primary model unavailable ({e}). Using {fallback.model} for everything.")
        primary, fallback = fallback, None
    note = f"  |  fallback: {fallback.model}" if fallback else (
        "" if primary.provider == "claude" else "  |  no fallback (set ANTHROPIC_API_KEY to enable automatic Claude fallback)")
    log(f"Script model: {primary.model}{note}")
    return Router(primary, fallback, log)


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "video"


def caption_chunks(text, start, length, max_words=11):
    """Split narration into subtitle chunks timed by word count."""
    parts = re.split(r"(?<=[.!?;:])\s+|,\s+", text.strip())
    chunks = []
    for p in parts:
        w = p.split()
        while len(w) > max_words:
            chunks.append(" ".join(w[:max_words]))
            w = w[max_words:]
        if w:
            chunks.append(" ".join(w))
    merged = []
    for c in chunks:  # avoid tiny 1-3 word subtitle flashes
        if merged and (len(c.split()) < 4 or len(merged[-1].split()) < 4) and len((merged[-1] + " " + c).split()) <= max_words + 3:
            sep = ", " if (merged[-1] + ", " + c) in text else " "
            merged[-1] = merged[-1] + sep + c
        else:
            merged.append(c)
    chunks = merged
    total = sum(len(c.split()) for c in chunks) or 1
    out, t = [], start
    for c in chunks:
        d = length * len(c.split()) / total
        out.append((round(t, 3), round(t + d, 3), c))
        t += d
    return out


def _srt_time(t):
    h, m = int(t // 3600), int(t % 3600 // 60)
    s = t % 60
    return f"{h:02d}:{m:02d}:{int(s):02d},{int((s % 1) * 1000):03d}"


def run(topic=None, plan=None, settings=None, progress=None, log=print, on_event=None):
    """progress(stage, frac, msg) is the original coarse callback. on_event(dict) is optional and finer: one event
    per stage (reading, story, review, scene i/n with the model that made it, voice i/n, render i/n, assemble, done)."""
    st = settings or Settings()
    t_start = time.time()
    need_ffmpeg()

    def prog(stage, frac, msg=""):
        if progress:
            progress(stage, frac, msg)

    def emit(stage, **data):
        if on_event:
            on_event({"stage": stage, **data})

    # ---------------------------------------------------------------- 1. plan
    name = plan.get("title", "video") if plan is not None else (topic or (os.path.splitext(os.path.basename(st.inputs[0]))[0] if st.inputs else "video"))
    out = st.extra.get("out_folder") or os.path.join(st.out_dir, f"{time.strftime('%Y%m%d-%H%M%S')}-{_slug(name[:40])}")
    assets = os.path.join(out, "assets")
    os.makedirs(os.path.join(out, "audio"), exist_ok=True)
    os.makedirs(assets, exist_ok=True)
    plan_dir = st.extra.get("plan_dir", "")
    if plan is None:
        if not (topic or st.inputs):
            raise ValueError("Give a topic/text, input files (PDF/screenshots) or a plan file.")
        source_text, figures = "", []
        if st.inputs:
            prog("plan", 0.0, "reading documents")
            emit("reading", status="start", files=[os.path.basename(p) for p in st.inputs])
            source_text, figures = load_inputs(st.inputs, assets, st.ocr, st.vision_model, st.host, log)
            emit("reading", status="done", characters=len(source_text), figures=len(figures))
            if not source_text.strip() and not topic:
                raise ValueError("Could not read any text from the input files (install tesseract or set --vision-model).")
        router = build_router(st, log)
        prog("plan", 0.1, "writing the script")
        quiz = None if st.quiz == "auto" else st.quiz == "on"
        plan = make_plan(router, topic or "", st.duration, st.scenes or None, st.audience, st.language,
                         source_text=source_text, figures=figures, review=st.review, quiz=quiz, log=log,
                         on_event=on_event)
    else:
        emit("story", status="skipped", reason="a ready plan was given")
    plan, warnings = normalize_plan(plan)
    for w in warnings:
        log(f"  note: {w}")
    for sc in plan["scenes"]:  # resolve image paths (document figures / screenshots)
        for el in sc["elements"]:
            if el["type"] == "image" and not os.path.isabs(el["path"]):
                for base in (assets, plan_dir, os.getcwd()):
                    cand = os.path.join(base, el["path"]) if base else el["path"]
                    if os.path.exists(cand):
                        el["path"] = os.path.abspath(cand)
                        break
    with open(os.path.join(out, "plan.json"), "w") as f:
        json.dump(plan, f, indent=2, ensure_ascii=False)
    prog("plan", 1.0, f"{len(plan['scenes'])} scenes planned")
    log(f"Plan saved -> {out}/plan.json")

    # ---------------------------------------------------------------- 2. voice
    log(f"Voice: generating narration ({st.tts_engine}, {st.voice}) ...")
    tts = TTS(st.tts_engine, st.voice, st.lang, st.speed, st.models_dir)
    voices = []
    for i, sc in enumerate(plan["scenes"]):
        a = tts.synth(sc["narration"])
        sf.write(os.path.join(out, "audio", f"narration_{i:02d}.wav"), a, SR)
        voices.append(a)
        prog("voice", (i + 1) / len(plan["scenes"]), f"voice {i + 1}/{len(plan['scenes'])}")
        emit("voice", index=i + 1, total=len(plan["scenes"]), engine=tts.engine)

    # ---------------------------------------------------------------- 3. timeline
    t = 0.0
    for i, (sc, a) in enumerate(zip(plan["scenes"], voices)):
        speech = len(a) / SR
        dur = max(MIN_SCENE, LEAD + speech + TAIL)
        dur = round(dur * st.fps) / st.fps
        sc["duration"], sc["start_time"], sc["speech"] = dur, round(t, 3), round(speech, 3)
        sc["_captions"] = caption_chunks(sc["narration"], LEAD, speech) if st.captions else []
        sc["_fade_in"] = 0.45 if i == 0 else 0.25
        sc["_fade_out"] = 0.6 if i == len(plan["scenes"]) - 1 else 0.25
        t += dur
    total = t
    log(f"Timeline: {len(plan['scenes'])} scenes, {total:.1f}s total")

    # ---------------------------------------------------------------- 4. frames
    cfg = dict(W=st.width, H=st.height, fps=st.fps, ss=2 if st.quality == "high" else 1, theme=plan["theme"],
               accent=plan["accent"], captions=st.captions)
    log(f"Render: {int(total * st.fps)} frames at {st.width}x{st.height} using {st.workers} worker(s) ...")
    t0 = time.time()
    def render_progress(stage, frac, msg):
        prog(stage, frac, msg)
        n_sc = len(plan["scenes"])
        emit("render", index=round(frac * n_sc), total=n_sc)

    silent = render_video(plan, cfg, os.path.join(out, "frames"), render_progress if (progress or on_event) else None,
                          st.workers)
    log(f"  frames done in {time.time() - t0:.0f}s")

    # ---------------------------------------------------------------- 5. audio mix
    emit("assemble", status="audio")
    n = int(round(total * SR))
    voice_track = np.zeros(n, np.float32)
    for sc, a in zip(plan["scenes"], voices):
        s = int((sc["start_time"] + LEAD) * SR)
        e = min(n, s + len(a))
        voice_track[s:e] += a[: e - s]
    peak = np.max(np.abs(voice_track)) or 1
    voice_track = voice_track / peak * 0.9
    mixed = voice_track.copy()
    if st.music and plan["mood"] != "none":
        bed = music_mod.generate(plan["mood"], total)[:n]
        talk = (np.abs(voice_track) > 0.02).astype(np.float32)
        k = SR // 4
        talk = np.convolve(talk, np.ones(k, np.float32) / k, "same")
        duck = 1 - 0.6 * np.clip(talk * 4, 0, 1)
        mixed[: len(bed)] += bed * st.music_volume * duck[: len(bed)] * 2.2
    mixed /= max(1.0, float(np.max(np.abs(mixed))) / 0.95)
    audio_path = os.path.join(out, "audio", "final_mix.wav")
    sf.write(audio_path, np.stack([mixed, mixed], 1), SR)

    # ---------------------------------------------------------------- 6. subtitles + mux
    srt = os.path.join(out, "subtitles.srt")
    with open(srt, "w", encoding="utf-8") as f:
        k = 1
        for sc in plan["scenes"]:
            for a, b, txt in caption_chunks(sc["narration"], sc["start_time"] + LEAD, sc["speech"]):
                f.write(f"{k}\n{_srt_time(a)} --> {_srt_time(b)}\n{txt}\n\n")
                k += 1
    final = os.path.join(out, "video.mp4")
    emit("assemble", status="mux")
    mux(silent, audio_path, srt, final)
    gif = None
    if st.gif:
        log("GIF: exporting preview gif ...")
        emit("assemble", status="gif")
        gif = make_gif(final, os.path.join(out, "video.gif"))
    timeline = {k: v for k, v in plan.items() if k != "scenes"}
    timeline["scenes"] = [{k: v for k, v in sc.items() if not k.startswith("_")} for sc in plan["scenes"]]
    timeline["settings"] = asdict(st)
    with open(os.path.join(out, "timeline.json"), "w") as f:
        json.dump(timeline, f, indent=2)
    player = write_player(out, plan, "video.mp4", LEAD)  # interactive quiz: pauses the video and asks the viewer
    if player:
        log(f"Interactive quiz: {player} (open in a browser)")
    prog("done", 1.0, final)
    emit("done", seconds=round(time.time() - t_start, 1), duration_s=round(total, 2))
    log(f"Done in {time.time() - t_start:.0f}s -> {final}")
    res = {"video": final, "plan": os.path.join(out, "plan.json"), "timeline": os.path.join(out, "timeline.json"),
           "subtitles": srt, "folder": out}
    if gif:
        res["gif"] = gif
    if player:
        res["player"] = player
    return res
