#!/usr/bin/env python3
"""Command-line entry point.

Examples
  python run.py "Ohm's law" --audience cbse10
  python run.py "Fourier series" --audience be --gif
  python run.py --input chapter11.pdf --audience cbse10                 # make a video from a textbook chapter
  python run.py "Explain this derivation" --input notes.png --audience pu   # from a screenshot / photo of notes
  python run.py --plan examples/cbse10_ohms_law.json                     # render a ready plan (no LLM)
  python run.py "Black holes" --plan-only                                # write plan.json only, edit, then --plan
"""
import argparse
import json
import os
import sys

from text2video.audiences import AUDIENCES
from text2video.pipeline import Settings, run, build_router
from text2video.tts import KOKORO_VOICES

ROOT = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser(description="Local text-to-video generator for students",
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="audiences: " + ", ".join(f"{k} ({v['label']})" for k, v in AUDIENCES.items()))
    ap.add_argument("topic", nargs="?", default="", help="topic, question or paragraph")
    ap.add_argument("--input", "-i", action="append", default=[], help="PDF / screenshot / txt / docx / pptx (repeatable)")
    ap.add_argument("--file", help="read the topic text from a .txt file")
    ap.add_argument("--plan", help="render an existing plan.json (no LLM needed)")
    ap.add_argument("--plan-only", action="store_true", help="only generate plan.json")
    # who it is for
    ap.add_argument("--audience", "-a", default="general", help="preset key or free text, e.g. 'class 9 students'")
    ap.add_argument("--duration", type=int, default=0, help="target seconds (0 = preset for the audience)")
    ap.add_argument("--scenes", type=int, default=0, help="number of scenes (0 = auto)")
    ap.add_argument("--language", default="English", help="narration language for the script")
    ap.add_argument("--quiz", default="auto", choices=["auto", "on", "off"], help="end with an MCQ quiz")
    # models
    ap.add_argument("--model", default=None, help="qwen3:8b / deepseek-r1:8b (Ollama) or a Claude model with --provider claude")
    ap.add_argument("--host", default="http://localhost:11434")
    ap.add_argument("--provider", default="ollama", choices=["ollama", "openai", "claude"])
    ap.add_argument("--fallback", default="auto", choices=["auto", "claude", "none"],
                    help="auto: if the local model fails or gives weak output, use Claude (needs ANTHROPIC_API_KEY)")
    ap.add_argument("--fallback-model", default="claude-sonnet-5-5")
    ap.add_argument("--review", default="auto", choices=["auto", "on", "off"], help="teacher-style fact/gap review of the script")
    ap.add_argument("--ocr", default="auto", choices=["auto", "vision", "tesseract", "claude"])
    ap.add_argument("--vision-model", default="", help="Ollama vision model for screenshots, e.g. qwen2.5vl:7b")
    # voice + video
    ap.add_argument("--tts", default="auto", choices=["auto", "kokoro", "say", "silent"])
    ap.add_argument("--voice", default="af_heart", help="Kokoro voice: " + ", ".join(KOKORO_VOICES))
    ap.add_argument("--lang", default="en-us", help="Kokoro language code (en-us, en-gb, hi ...)")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--resolution", default="720", choices=["480", "720", "1080"])
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--draft", action="store_true", help="faster, lower quality render")
    ap.add_argument("--gif", action="store_true", help="also export video.gif")
    ap.add_argument("--no-captions", action="store_true")
    ap.add_argument("--no-music", action="store_true")
    ap.add_argument("--workers", type=int, default=max(1, min(6, (os.cpu_count() or 2) - 2)))
    ap.add_argument("--out", default=os.path.join(ROOT, "output"))
    a = ap.parse_args()

    if a.model is None:
        a.model = "claude-sonnet-5-5" if a.provider == "claude" else "qwen3:8b"
    topic = a.topic
    if a.file:
        with open(a.file, encoding="utf-8") as f:
            topic = f.read()
    if not topic and not a.plan and not a.input:
        ap.error("give a topic, --input files or --plan")

    W, H = {"480": (854, 480), "720": (1280, 720), "1080": (1920, 1080)}[a.resolution]
    st = Settings(model=a.model, host=a.host, provider=a.provider, fallback=a.fallback, fallback_model=a.fallback_model,
                  review=a.review, duration=a.duration, scenes=a.scenes, audience=a.audience, language=a.language,
                  quiz=a.quiz, inputs=a.input, ocr=a.ocr, vision_model=a.vision_model, tts_engine=a.tts, voice=a.voice,
                  lang=a.lang, speed=a.speed, width=W, height=H, fps=a.fps, quality="draft" if a.draft else "high",
                  captions=not a.no_captions, music=not a.no_music, gif=a.gif, workers=a.workers, out_dir=a.out,
                  models_dir=os.path.join(ROOT, "models"))

    try:
        if a.plan_only:
            from text2video.ingest import load_inputs
            from text2video.planner import make_plan
            os.makedirs(a.out, exist_ok=True)
            src, figs = load_inputs(a.input, os.path.join(a.out, "assets"), a.ocr, a.vision_model, a.host) if a.input else ("", [])
            router = build_router(st)
            plan = make_plan(router, topic, st.duration, st.scenes or None, st.audience, st.language, source_text=src,
                             figures=figs, review=st.review, quiz=None if a.quiz == "auto" else a.quiz == "on")
            path = os.path.join(a.out, "plan.json")
            with open(path, "w") as f:
                json.dump(plan, f, indent=2, ensure_ascii=False)
            print(f"Plan written to {path}. Check it (python preview.py {path}), then: python run.py --plan {path}")
            return
        plan = None
        if a.plan:
            with open(a.plan, encoding="utf-8") as f:
                plan = json.load(f)
            st.extra["plan_dir"] = os.path.dirname(os.path.abspath(a.plan))

        def progress(stage, frac, msg):
            if stage == "render":
                print(f"  [{stage}] {frac * 100:5.1f}%  {msg}")

        res = run(topic=topic, plan=plan, settings=st, progress=progress)
    except Exception as e:
        print(f"\nERROR: {e}", file=sys.stderr)
        sys.exit(1)
    print("\nOutputs:")
    for k, v in res.items():
        print(f"  {k:10s} {v}")


if __name__ == "__main__":
    main()
