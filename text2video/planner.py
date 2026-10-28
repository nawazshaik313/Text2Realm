"""Multi-agent planning with automatic fallback.

  (Condenser) -> Story Agent -> [Reviewer] -> Scene Planning Agent (per scene) -> validated plan

Every agent call goes through Router:
  1. primary model (local Qwen / DeepSeek via Ollama) with JSON repair + retries
  2. quality gate (checks for gaps: missing formula, graph, circuit, quiz, text-only scenes ...)
  3. one self-correction retry with the problems fed back
  4. if still invalid or weak -> fallback model (Claude API), when ANTHROPIC_API_KEY is set
"""
import json
import re
import time

from . import prompts
from .audiences import resolve as resolve_audience, subject_hint, SUBJECTS
from .llm import LLMError
from .schema import normalize_scene, element_type, MOODS, BIO_SUBJECTS, BIO_CUES
from .renderer import ENTRANCES, resolve_icon
from .renderer.anatomy import organ_in
from .renderer.study import CIRCUIT_PARTS

BIG = {"equation", "graph", "table", "quiz", "circuit", "network", "code", "flow", "chart", "anatomy"}


def _fill(template, **kw):
    for k, v in kw.items():
        template = template.replace("{" + k + "}", str(v))
    return template


# ====================================================================== router
class Router:
    def __init__(self, primary, fallback=None, log=print):
        self.primary, self.fallback, self.log = primary, fallback, log
        self.stats = {"primary_ok": 0, "primary_fixed": 0, "fallback": 0, "accepted_with_issues": 0}
        self.events = []
        self.calls = []      # one entry per model call: step, model, seconds, tokens, attempts, issues, fell_back
        self.outcomes = {}   # step -> which model's answer was used, how many retries, remaining issues

    def call(self, llm, system, user, validate, label, quality=None, retries=2, fell_back=False):
        """chat_json + quality gate, recorded in self.calls (also when it fails)."""
        t0, before = time.time(), list(llm.tokens)
        rec = {"step": label, "model": llm.model, "provider": llm.provider, "fell_back": fell_back, "ok": False, "issues": []}
        try:
            obj = llm.chat_json(system, user, validate=validate, retries=retries, label=f"{label} ({llm.model})")
            issues = quality(obj) if quality else []
            rec.update(ok=True, issues=issues)
            return obj, issues
        except Exception as e:
            rec["issues"] = [str(e)[:300]]
            raise
        finally:
            rec.update(seconds=round(time.time() - t0, 2), attempts=llm.last_attempts,
                       tokens_in=llm.tokens[0] - before[0], tokens_out=llm.tokens[1] - before[1])
            self.calls.append(rec)

    def _used(self, label, llm, outcome, issues=()):
        attempts = sum(c.get("attempts", 0) for c in self.calls if c["step"] == label)
        self.outcomes[label] = {"model": llm.model, "provider": llm.provider, "outcome": outcome,
                                "retries": max(0, attempts - 1), "issues": list(issues)}

    def ask(self, system, user, validate, label, quality=None):
        def run(llm, u, fell_back=False):
            return self.call(llm, system, u, validate, label, quality, fell_back=fell_back)

        best = None
        try:
            obj, issues = run(self.primary, user)
            if not issues:
                self.stats["primary_ok"] += 1
                self._used(label, self.primary, "primary_ok")
                return obj
            self.log(f"  [{label}] quality issues: {'; '.join(issues)} -> asking {self.primary.model} to fix")
            best = (obj, issues)
            fix_user = user + "\n\nYour previous answer had these problems:\n- " + "\n- ".join(issues) + \
                "\nReturn a corrected JSON that fixes all of them."
            obj2, issues2 = run(self.primary, fix_user)
            if not issues2:
                self.stats["primary_fixed"] += 1
                self._used(label, self.primary, "primary_fixed", issues)
                return obj2
            best = (obj2, issues2) if len(issues2) <= len(issues) else best
        except LLMError as e:
            self.log(f"  [{label}] {self.primary.model} failed: {e}")
        if self.fallback:
            self.log(f"  [{label}] switching to fallback {self.fallback.model}")
            self.events.append(f"{label}: fallback to {self.fallback.model}")
            try:
                obj, issues = run(self.fallback, user, fell_back=True)
                self.stats["fallback"] += 1
                if issues:
                    self.log(f"  [{label}] fallback still reports: {'; '.join(issues)} (accepted)")
                self._used(label, self.fallback, "fallback", issues)
                return obj
            except LLMError as e:
                self.log(f"  [{label}] fallback failed too: {e}")
        if best:
            self.log(f"  [{label}] accepted with issues: {'; '.join(best[1])}")
            self.stats["accepted_with_issues"] += 1
            self.events.append(f"{label}: accepted with issues {best[1]}")
            self._used(label, self.primary, "accepted_with_issues", best[1])
            return best[0]
        raise LLMError(f"{label}: no model produced a usable answer")

    def usage(self):
        out = {}
        for llm in (self.primary, self.fallback):
            if llm and any(llm.usage):
                out[llm.model] = {"input_tokens": llm.usage[0], "output_tokens": llm.usage[1]}
        return out


# ====================================================================== validators + quality gates
def validate_story(n_scenes):
    def check(obj):
        scenes = obj.get("scenes")
        if not isinstance(scenes, list) or len(scenes) < 2:
            raise ValueError("'scenes' must be a list with at least 2 scenes")
        clean = []
        for i, s in enumerate(scenes):
            if not isinstance(s, dict):
                raise ValueError(f"scene {i + 1} must be an object with narration and visual")
            nar = str(s.get("narration") or s.get("voiceover") or s.get("text") or "").strip()
            if len(nar.split()) < 4:
                if len(scenes) - 1 >= max(2, n_scenes - 2):  # one empty scene: drop it instead of redoing the story
                    continue
                raise ValueError(f"scene {i + 1} narration is missing or too short")
            clean.append({"narration": nar, "visual": str(s.get("visual") or s.get("description") or "").strip()})
        if abs(len(clean) - n_scenes) > 2:
            raise ValueError(f"expected {n_scenes} scenes but got {len(clean)}")
        mood = str(obj.get("mood", "inspiring")).lower()
        subj = str(obj.get("subject", "general")).lower().replace(" ", "_")
        return {"title": str(obj.get("title") or "Untitled")[:80], "mood": mood if mood in MOODS else "inspiring",
                "subject": subj if subj in SUBJECTS else "general",
                "theme": "light" if str(obj.get("theme", "")).lower() == "light" else "dark",
                "accent": obj.get("accent") if isinstance(obj.get("accent"), str) and obj["accent"].startswith("#") else "#FFB020",
                "scenes": clean}
    return check


def story_quality(words_target, quiz):
    def check(st):
        issues = []
        words = sum(len(s["narration"].split()) for s in st["scenes"])
        if words < words_target * 0.7:
            per = round(words_target / len(st["scenes"]))
            short = [str(i + 1) for i, s in enumerate(st["scenes"]) if len(s["narration"].split()) < per * 0.8]
            issues.append(f"narration is too short ({words} words in total, need about {words_target}). Scenes "
                          f"{', '.join(short)} need 2-3 full sentences of about {per} words each: add the reason, "
                          "an example or what it means")
        if words > words_target * 1.7:
            issues.append(f"narration is too long ({words} words, need about {words_target})")
        for i, s in enumerate(st["scenes"]):
            if len(s["narration"].split()) > 70:
                issues.append(f"scene {i + 1} narration is too long for one scene")
            if not s["visual"]:
                issues.append(f"scene {i + 1} has no visual description")
        nars = [s["narration"].lower() for s in st["scenes"]]
        if len(set(nars)) < len(nars):
            issues.append("some scenes repeat the same narration")
        if quiz and "?" not in st["scenes"][-1]["narration"]:
            issues.append("the last scene must be a quiz question (narration with a question and its answer)")
        return issues
    return check


def validate_scene(idx, narration, visual, allow_quiz=True, subject=None):
    def check(obj):
        raw = dict(obj)
        raw["narration"], raw["visual"] = narration, visual
        els = raw.get("elements")
        if not allow_quiz and isinstance(els, list):  # a stray quiz mid-video would take over the whole scene
            rest = [e for e in els if element_type(e) != "quiz"]
            raw["elements"] = rest or els
        scene, _ = normalize_scene(raw, idx, subject)
        return scene
    return check


KEYWORDS = [  # (words in narration/visual, element types that show it, hint, a document figure may show it instead)
    (("calculate", "solve", "numerical", "worked example"), {"equation", "table", "code"}, "show the calculation steps as an equation element", False),
    (("formula", "equation", "equals", " = ", "derive", "derivation", "law states", "theorem"), {"equation"}, "show the formula as an equation element", False),
    (("graph", "plot", "curve", "slope"), {"graph", "chart"}, "plot it with a graph element", True),
    (("circuit",), {"circuit"}, "draw it with a circuit element", True),
    (("table", "compare", "comparison", "difference between", "versus", " vs "), {"table", "chart", "bullets"}, "use a table to compare", True),
    (("code", "program", "function in python", "python", "java ", "c++", "pseudocode"), {"code"}, "show it with a code element", False),
    (("neural network", "neurons", "layers of the network", "backprop"), {"network"}, "use a network element", True),
    (("step by step", "process", "cycle", "stages", "algorithm"), {"flow", "equation", "code", "bullets", "network", "circuit", "table"}, "use a flow element for the steps", True),
    (("triangle", "circle", "rectangle", "hypotenuse", "radius"), {"shape", "equation"}, "draw the figure with a shape element", True),
]


REPEATABLE = {"equation", "quiz", "anatomy"}  # derivations use several equation scenes in a row, organ topics one diagram


def _main_visual(scene):
    big = [e for e in scene["elements"] if e["type"] in BIG | {"image"}]
    return (big[0]["type"], big[0].get("path", "")) if big else None


_ARITH = re.compile(r"^[\d.\s()+\-*/^]+$")


def _plain_arith(s):
    """LaTeX / Unicode maths -> plain arithmetic where possible (\\frac{a}{b} -> (a)/(b), x² -> x^2 ...)."""
    s = re.sub(r"\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}", r"(\1)/(\2)", str(s))
    s = re.sub(r"\\(times|cdot)", "*", s).replace("\\div", "/").replace("\\left", "").replace("\\right", "")
    s = re.sub(r"\\[,;! ]", " ", s)
    s = re.sub(r"\^\{([^{}]*)\}", r"^(\1)", s)
    return s.replace("²", "^2").replace("³", "^3").replace("×", "*").replace("·", "*").replace("÷", "/").replace("−", "-")


def _arith_value(expr):
    expr = expr.strip()
    if not expr or not _ARITH.match(expr) or not re.search(r"\d", expr) or expr.count("(") != expr.count(")"):
        return None
    try:
        v = eval(expr.replace("^", "**"), {"__builtins__": {}}, {})
        return float(v) if isinstance(v, (int, float)) else None
    except Exception:
        return None


def arithmetic_errors(texts):
    """Find wrong numeric statements such as '(20^2)/(2*10) = 10 m'. Anything with symbols or units on the left
    of '=' is skipped, so only pure number calculations are judged."""
    bad = []
    for t in texts:
        segs = re.split(r"=|≈|\\approx", _plain_arith(t))
        for left, right in zip(segs, segs[1:]):
            lv = _arith_value(left)
            if lv is None or not re.search(r"[+\-*/^]", left.strip().lstrip("-")):
                continue  # not a calculation
            m = re.match(r"\s*([\d.\s()+\-*/^]*\d[\d.)]*)(?![\w.(])", right)
            rv = _arith_value(m.group(1)) if m else None
            if rv is not None and abs(lv - rv) > max(0.03 * abs(lv), 0.051):
                bad.append(f"{left.strip()} = {lv:.4g}, not {m.group(1).strip()}")
    return bad


def scene_quality(narration, visual, is_quiz_scene, recent=()):
    """`recent` = main visuals of the previous scenes, used to avoid showing the same thing three times in a row."""
    text = f" {narration} {visual} ".lower()

    def check(scene):
        types = [e["type"] for e in scene["elements"]]
        texts = [str(e.get(k, "")) for e in scene["elements"] for k in ("text", "question", "explanation", "say", "label")]
        texts += [l for e in scene["elements"] for l in e.get("lines", [])]
        wrong = arithmetic_errors(texts)
        if wrong:  # small models often get the final division wrong
            return [f"arithmetic mistake: {w}; recalculate it and correct the numbers and the answer" for w in wrong[:3]]
        issues = []
        if is_quiz_scene:  # the question itself may mention formulas or circuits; the quiz card is the visual
            return [] if "quiz" in types else ["this scene must contain a quiz element with the question, options and answer"]
        if all(t in ("text", "label", "title", "bullets") for t in types):
            issues.append("scene has only text; add a visual (icon, character, diagram, equation, graph ...)")
        required = set()
        for words, needed, hint, figure_ok in KEYWORDS:
            if "image" in types and figure_ok:  # a figure from the student's own document may show it
                continue
            if any(w in text for w in words):
                required = needed
                if not needed & set(types):
                    issues.append(f"the narration mentions '{next(w for w in words if w in text).strip()}' but nothing shows it; {hint}")
                break
        big = [t for t in types if t in BIG]
        if len(big) > 2:
            issues.append(f"too many big elements ({', '.join(big)}); keep one main diagram")
        main = _main_visual(scene)
        if main and main[0] not in REPEATABLE | required and len(recent) >= 2 and all(r and r[0] == main[0] for r in recent[-2:]):
            same = "the same figure" if main[0] == "image" and all(r[1] == main[1] for r in recent[-2:]) else f"a {main[0]}"
            issues.append(f"the previous two scenes already showed {same}; show this step with a different visual "
                          "(equation, graph, table, icons with a character ...)")
        icons = [e for e in scene["elements"] if e["type"] == "icon"]
        bad = [e["name"] for e in icons if not resolve_icon(e["name"])]
        if icons and len(bad) == len(icons):
            issues.append(f"unknown icon names {bad}; use names from the icon list")
        return issues
    return check


def _pick_icon(text):
    words = [w.strip(".,!?()'\"").lower() for w in text.split()]
    return next((w for w in words if len(w) > 2 and resolve_icon(w)), "lightbulb")


def with_anatomy(sc, idx, narration, visual, subject):
    """A scene about an organ, cell or DNA that only shows boxes or icons gets the realistic labelled diagram."""
    types = {e["type"] for e in sc["elements"]}
    organ = organ_in(narration)
    if not organ or "anatomy" in types or types & (BIG | {"image"}) - {"flow"}:
        return sc
    if subject not in BIO_SUBJECTS and not any(c in narration.lower() for c in BIO_CUES):
        return sc
    return validate_scene(idx, narration, visual, subject=subject)(
        {"background": sc["background"], "elements": [{"type": "anatomy", "name": organ}] + sc["elements"]})


def fallback_scene(narration, visual, idx):
    icon = _pick_icon(visual + " " + narration)
    raw = {"background": "abstract", "narration": narration, "visual": visual,
           "elements": [{"type": "icon", "name": icon, "pos": "center", "size": "large", "loop": "float"},
                        {"type": "label", "text": " ".join(narration.split()[:4]), "pos": "bottom"}]}
    return normalize_scene(raw, idx)[0]


# ====================================================================== document condensing
def condense(router, text, log=print, chunk=5000, max_chunks=10):
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) <= 7000:
        return text
    parts = [text[i:i + chunk] for i in range(0, len(text), chunk)]
    if len(parts) > max_chunks:  # sample evenly through a long chapter
        step = len(parts) / max_chunks
        parts = [parts[int(i * step)] for i in range(max_chunks)]
    log(f"Condenser: summarising {len(parts)} parts of the document ...")
    notes = []
    for i, p in enumerate(parts):
        def v(o):
            if not isinstance(o, dict) or not any(o.get(k) for k in ("key_points", "formulas", "definitions", "examples")):
                raise ValueError("return key_points / formulas / definitions / examples lists")
            return o
        o = router.ask(prompts.CONDENSE_SYSTEM, _fill(prompts.CONDENSE_USER, idx=i + 1, total=len(parts), text=p), v, f"condense {i + 1}")
        for k in ("definitions", "formulas", "key_points", "examples"):
            for item in o.get(k, []) or []:
                notes.append(f"- {k[:-1] if k.endswith('s') else k}: {item}")
    out = "\n".join(dict.fromkeys(notes))
    return out[:9000]


# ====================================================================== main entry
def make_plan(router, topic, duration=0, n_scenes=None, audience="general", language="English", source_text="",
              figures=None, review="auto", quiz=None, log=print, on_event=None):
    """on_event(dict) is optional; it receives one event per stage/scene for live progress displays."""
    def emit(stage, **data):
        if on_event:
            on_event({"stage": stage, **data})

    aud_key, aud = resolve_audience(audience)
    duration = duration or aud["duration"]
    quiz = aud["quiz"] if quiz is None else quiz
    n_scenes = n_scenes or max(3, min(12, round(duration / 9)))
    words = int(duration * 2.3)
    figures = figures or []
    source = ""
    if source_text.strip():
        emit("reading", status="condensing")
        material = condense(router, source_text, log)
        source = ("SOURCE MATERIAL from the student's document (base the video on this content and keep its facts, "
                  "formulas and terms):\n\"\"\"\n" + material[:9000] + "\n\"\"\"\n")
        if not topic.strip():
            topic = "Make a clear explainer video of the main ideas in this material."

    log(f"Story agent: {n_scenes} scenes, ~{words} words, audience = {aud['label']}")
    emit("story", status="start", scenes=n_scenes, words=words, audience=aud["label"])
    system = _fill(prompts.STORY_SYSTEM, n_scenes=n_scenes, words=words, per_scene=max(14, round(words / n_scenes)),
                   audience_guide=aud["guide"], language=language,
                   subjects=prompts.subjects_list(), quiz_rule=prompts.QUIZ_RULE if quiz else "")
    user = _fill(prompts.STORY_USER, topic=topic.strip(), duration=duration, source=source)
    story = router.ask(system, user, validate_story(n_scenes), "story", story_quality(words, quiz))
    log(f"  title: {story['title']}  |  subject: {story['subject']}  |  {len(story['scenes'])} scenes")
    emit("story", status="done", title=story["title"], subject=story["subject"], scenes=len(story["scenes"]),
         **router.outcomes.get("story", {}))

    # optional teacher review by the strong model (fact / level / gap check)
    reviewer = router.fallback if review == "auto" else (router.fallback or router.primary) if review == "on" else None
    review_info = {"model": reviewer.model if reviewer else None, "issues": [], "status": "off"}
    if reviewer:
        log(f"Reviewer ({reviewer.model}): checking facts, gaps and level ...")
        emit("review", status="start", model=reviewer.model)
        try:
            def v(o):
                sc = o.get("scenes")
                if not isinstance(sc, list) or len(sc) != len(story["scenes"]):
                    raise ValueError(f"'scenes' must contain all {len(story['scenes'])} scenes")
                for s in sc:
                    if not isinstance(s, dict) or len(str(s.get("narration", "")).split()) < 4:
                        raise ValueError("every scene needs narration and visual")
                return o
            rv, _ = router.call(reviewer, prompts.REVIEW_SYSTEM,
                                _fill(prompts.REVIEW_USER, audience=aud["label"], topic=topic[:500],
                                      script=json.dumps(story["scenes"], ensure_ascii=False)),
                                v, "review", retries=1, fell_back=reviewer is router.fallback)
            if rv.get("issues"):
                for it in rv["issues"][:8]:
                    log(f"  fixed: {it}")
            story["scenes"] = [{"narration": str(s["narration"]).strip(), "visual": str(s.get("visual", "")).strip()} for s in rv["scenes"]]
            router.events.append(f"review: {len(rv.get('issues') or [])} issue(s) fixed by {reviewer.model}")
            review_info.update(status="done", issues=[str(i) for i in (rv.get("issues") or [])[:20]])
        except Exception as e:
            log(f"  review skipped: {e}")
            review_info.update(status="skipped", issues=[str(e)[:300]])
        emit("review", **review_info)

    fig_text = ""
    if figures:
        fig_text = "AVAILABLE FIGURES from the student's document (use an image element with this exact path when a scene " \
                   "matches the figure; use each figure in at most two scenes):\n" + "\n".join(f"- {f['file']}: page {f['page']} {f['caption']}".strip() for f in figures[:12]) + "\n"
    scene_sys = prompts.scene_system(ENTRANCES, CIRCUIT_PARTS)
    scenes, prev_bg = [], "none"
    scene_info = []
    total = len(story["scenes"])
    for i, s in enumerate(story["scenes"]):
        log(f"Scene agent: scene {i + 1}/{total} ...")
        emit("scene", status="start", index=i + 1, total=total)
        is_quiz = quiz and i == total - 1
        user = _fill(prompts.SCENE_USER, title=story["title"], audience=aud["label"], subject=story["subject"],
                     subject_hint=subject_hint(story["subject"]), idx=i + 1, total=total,
                     narration=s["narration"].replace('"', "'"), visual=s["visual"].replace('"', "'"),
                     prev_bg=prev_bg, figures=fig_text)
        try:
            sc = router.ask(scene_sys, user, validate_scene(i, s["narration"], s["visual"], is_quiz, story["subject"]), f"scene {i + 1}",
                            scene_quality(s["narration"], s["visual"], is_quiz, [_main_visual(x) for x in scenes]))
            used = router.outcomes.get(f"scene {i + 1}", {})
            info = {"made_by": "claude" if used.get("provider") == "claude" else "qwen", "model": used.get("model"),
                    "outcome": used.get("outcome"), "retries": used.get("retries", 0), "issues": used.get("issues", [])}
        except Exception as e:
            log(f"  scene {i + 1}: simple fallback layout ({e})")
            sc = fallback_scene(s["narration"], s["visual"], i)
            info = {"made_by": "fallback_layout", "model": None, "outcome": "fallback_layout",
                    "retries": max(0, sum(c.get("attempts", 0) for c in router.calls if c["step"] == f"scene {i + 1}") - 1),
                    "issues": [str(e)[:300]]}
        if not is_quiz:
            sc = with_anatomy(sc, i, s["narration"], s["visual"], story["subject"])
        if all(e["type"] in ("text", "label", "title", "bullets") for e in sc["elements"]):  # text only: add a picture
            sc = validate_scene(i, s["narration"], s["visual"])({"background": sc["background"], "elements": sc["elements"] + [
                {"type": "icon", "name": _pick_icon(s["visual"] + " " + s["narration"]), "pos": "right", "size": "medium"}]})
        scenes.append(sc)
        prev_bg = sc["background"]
        scene_info.append({"index": i, **info})
        emit("scene", status="done", index=i + 1, total=total, **info)

    log(f"Planning summary: {router.stats}")
    if router.usage():
        log(f"  API usage: {router.usage()}")
    return {"title": story["title"], "subject": story["subject"], "audience": aud_key, "mood": story["mood"],
            "theme": story["theme"], "accent": story["accent"], "topic": topic, "scenes": scenes,
            "planning": {"stats": router.stats, "events": router.events, "usage": router.usage(),
                         "primary": router.primary.model, "fallback": router.fallback.model if router.fallback else None,
                         "story": router.outcomes.get("story"), "review": review_info, "scenes": scene_info,
                         "calls": router.calls}}
