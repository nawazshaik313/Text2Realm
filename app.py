"""Streamlit web UI.   Run:  streamlit run app.py"""
import json
import os
import tempfile

import requests
import streamlit as st

from text2video.audiences import AUDIENCES
from text2video.pipeline import Settings, run
from text2video.tts import KOKORO_VOICES

ROOT = os.path.dirname(os.path.abspath(__file__))
st.set_page_config(page_title="Study Video Generator", page_icon="🎬", layout="wide")
st.title("🎬 Study Video Generator")
st.caption("Local Qwen writes the script → quality check → Claude fixes anything weak (optional) → "
           "2D animation engine → Kokoro voice → MP4 / GIF")


@st.cache_data(ttl=30)
def ollama_models(host):
    try:
        return [m["name"] for m in requests.get(f"{host}/api/tags", timeout=3).json().get("models", [])]
    except Exception:
        return []


with st.sidebar:
    st.header("Who is it for?")
    aud = st.selectbox("Audience", list(AUDIENCES), index=list(AUDIENCES).index("cbse10"),
                       format_func=lambda k: AUDIENCES[k]["label"])
    custom_aud = st.text_input("…or describe the audience", placeholder="e.g. Class 9 ICSE students")
    duration = st.slider("Length (seconds, 0 = preset)", 0, 150, 0, 5)
    quiz = st.selectbox("End with a quiz", ["auto", "on", "off"])
    language = st.text_input("Narration language", "English")

    st.header("Script writer")
    host = st.text_input("Ollama host", "http://localhost:11434")
    models = ollama_models(host)
    if models:
        default = next((i for i, m in enumerate(models) if m.startswith("qwen3")), 0)
        model = st.selectbox("Local model", models, index=default)
    else:
        st.warning("Ollama not reachable (`ollama serve`). Claude will be used if a key is given.")
        model = st.text_input("Local model", "qwen3:8b")
    fallback = st.selectbox("If the local model fails", ["auto", "none"],
                            format_func=lambda v: "Use Claude API automatically" if v == "auto" else "Stay local only")
    key = st.text_input("Anthropic API key (optional)", type="password",
                        value="" if not os.environ.get("ANTHROPIC_API_KEY") else "set via environment",
                        help="Only used when the local model gives invalid/weak output, and for the fact check")
    if key and key != "set via environment":
        os.environ["ANTHROPIC_API_KEY"] = key
    review = st.selectbox("Teacher-style fact check", ["auto", "on", "off"])
    vision = st.text_input("Vision model for screenshots (optional)", "", placeholder="qwen2.5vl:7b")

    st.header("Voice & video")
    voice = st.selectbox("Voice", list(KOKORO_VOICES), format_func=lambda v: f"{v} - {KOKORO_VOICES[v]}")
    lang = "hi" if voice.startswith("h") else ("en-gb" if voice.startswith("b") else "en-us")
    speed = st.slider("Voice speed", 0.7, 1.3, 1.0, 0.05)
    res = st.selectbox("Resolution", ["720p", "1080p", "480p"])
    draft = st.checkbox("Draft quality (faster)", False)
    gif = st.checkbox("Also export GIF", False)
    captions = st.checkbox("Subtitles", True)
    music = st.checkbox("Background music", True)

topic = st.text_area("What should the video explain?", height=120,
                     placeholder="e.g. Explain Ohm's law with a numerical example   |   Backpropagation for B.E. AIML")
c1, c2 = st.columns([1, 1])
docs = c1.file_uploader("Study material (optional): PDF, screenshots, photos of notes, DOCX, PPTX, TXT",
                        type=["pdf", "png", "jpg", "jpeg", "webp", "docx", "pptx", "txt", "md"], accept_multiple_files=True)
uploaded = c2.file_uploader("…or render an existing plan.json", type=["json"])
go = st.button("Generate video", type="primary", use_container_width=True)

if go:
    W, H = {"720p": (1280, 720), "1080p": (1920, 1080), "480p": (854, 480)}[res]
    tmp = tempfile.mkdtemp(prefix="t2v_in_")
    paths = []
    for d in docs or []:
        p = os.path.join(tmp, d.name)
        with open(p, "wb") as f:
            f.write(d.getbuffer())
        paths.append(p)
    stg = Settings(model=model, host=host, fallback=fallback, review=review, duration=duration,
                   audience=custom_aud.strip() or aud, language=language, quiz=quiz, inputs=paths, vision_model=vision,
                   voice=voice, lang=lang, speed=speed, width=W, height=H, quality="draft" if draft else "high",
                   captions=captions, music=music, gif=gif, models_dir=os.path.join(ROOT, "models"),
                   out_dir=os.path.join(ROOT, "output"), workers=max(1, min(6, (os.cpu_count() or 2) - 2)))
    plan = json.load(uploaded) if uploaded else None
    if not plan and not topic.strip() and not paths:
        st.error("Type a topic, upload study material, or upload a plan.json")
        st.stop()
    bar = st.progress(0.0, "Starting …")
    logbox = st.empty()
    lines = []

    def log(msg):
        lines.append(msg)
        logbox.code("\n".join(lines[-18:]))

    weights = {"plan": (0.0, 0.4), "voice": (0.4, 0.12), "render": (0.52, 0.43), "done": (0.95, 0.05)}

    def progress(stage, frac, msg):
        a, w = weights.get(stage, (0, 0))
        bar.progress(min(1.0, a + w * frac), f"{stage}: {msg}")

    try:
        st.session_state["result"] = run(topic=topic, plan=plan, settings=stg, progress=progress, log=log)
    except Exception as e:
        st.error(str(e))
        st.stop()
    bar.progress(1.0, "Done")

out = st.session_state.get("result")  # kept across reruns, so answering the quiz doesn't clear the page
if out:
    st.success(f"Saved to {out['folder']}")
    player = out.get("player")
    if player and os.path.getsize(out["video"]) < 60 * 1024 * 1024:  # interactive quiz: the video pauses and asks
        import base64
        import streamlit.components.v1 as components
        from text2video.interactive import player_html
        with open(os.path.join(out["folder"], "quiz.json"), encoding="utf-8") as f:
            qz = json.load(f)
        with open(out["video"], "rb") as f:
            src = "data:video/mp4;base64," + base64.b64encode(f.read()).decode()
        page = player_html(qz["title"], qz["questions"], src)
        components.html(page, height=720, scrolling=True)
        st.download_button("Download interactive quiz video (one HTML file, opens in any browser)", page,
                           file_name="quiz_video.html", mime="text/html", use_container_width=True)
    else:
        st.video(out["video"])
    d1, d2 = st.columns(2)
    with open(out["video"], "rb") as f:
        d1.download_button("Download MP4", f, file_name="video.mp4", mime="video/mp4", use_container_width=True)
    if out.get("gif"):
        with open(out["gif"], "rb") as f:
            d2.download_button("Download GIF", f, file_name="video.gif", mime="image/gif", use_container_width=True)
    with open(out["plan"]) as f:
        plan_json = json.load(f)
    if plan_json.get("planning"):
        with st.expander("Which model planned what (Qwen vs Claude)"):
            st.json(plan_json["planning"])
    with st.expander("Scene plan (edit and re-upload to tweak)"):
        st.json(plan_json)
