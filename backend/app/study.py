"""Study kit for a finished video: a 5-question quiz (used before and after watching), flashcards and a short
summary. Written by the same local model right after the video; if that fails, built from the plan itself."""

import re

SYSTEM = """You write study material for a short educational video. Answer with JSON only:
{"quiz": [{"question": "...", "options": ["...", "...", "...", "..."], "answer": 0, "why": "..."}],
 "flashcards": [{"front": "...", "back": "..."}],
 "summary": ["...", "..."]}
Rules: exactly 5 quiz questions, each with 4 short options and the index (0-3) of the one correct option;
"why" is one sentence explaining the answer. Questions test understanding of THIS video, not trivia, and
can be answered from the narration. 6 flashcards: a key term or question on the front, a one-sentence answer
on the back. 4-6 summary points, each one sentence. Use the narration language for everything."""

USER = """Video title: {title}
Audience: {audience}
Language: {language}
Narration, scene by scene:
{narration}"""


def _s(x, n):
    return re.sub(r"\s+", " ", str(x or "")).strip()[:n]


def validate_kit(obj: dict) -> dict:
    """Raise ValueError with a reason the model can fix; return the cleaned kit."""
    if not isinstance(obj, dict):
        raise ValueError("answer must be a JSON object")
    quiz = []
    for q in obj.get("quiz") or []:
        opts = [_s(o, 120) for o in (q.get("options") or []) if _s(o, 120)][:4]
        ans = q.get("answer")
        if not _s(q.get("question"), 300) or len(opts) < 3 or not isinstance(ans, int) or not 0 <= ans < len(opts):
            continue
        quiz.append({"question": _s(q["question"], 300), "options": opts, "answer": ans, "why": _s(q.get("why"), 300)})
    cards = [
        {"front": _s(c.get("front"), 160), "back": _s(c.get("back"), 300)}
        for c in obj.get("flashcards") or []
        if isinstance(c, dict) and _s(c.get("front"), 160) and _s(c.get("back"), 300)
    ]
    summary = [_s(p, 300) for p in obj.get("summary") or [] if _s(p, 300)]
    problems = []
    if len(quiz) < 3:
        problems.append(f"need 5 valid quiz questions (4 options, answer index), got {len(quiz)}")
    if len(cards) < 4:
        problems.append(f"need 6 flashcards with front and back, got {len(cards)}")
    if len(summary) < 3:
        problems.append(f"need 4-6 summary points, got {len(summary)}")
    if problems:
        raise ValueError("; ".join(problems))
    return {"quiz": quiz[:6], "flashcards": cards[:8], "summary": summary[:6]}


def kit_from_plan(plan: dict) -> dict:
    """No model needed: quiz cards already in the plan, one flashcard and summary point per scene."""
    quiz = []
    for sc in plan.get("scenes", []):
        for e in sc.get("elements", []):
            if e.get("type") == "quiz" and e.get("question") and len(e.get("options") or []) >= 2:
                ans = e.get("answer", 0)
                quiz.append(
                    {
                        "question": e["question"],
                        "options": e["options"],
                        "why": "",
                        "answer": ans if isinstance(ans, int) and 0 <= ans < len(e["options"]) else 0,
                    }
                )
    narr = [_s(sc.get("narration"), 400) for sc in plan.get("scenes", []) if _s(sc.get("narration"), 400)]
    first = [re.split(r"(?<=[.!?।])\s", n)[0] for n in narr]
    cards = [{"front": f"Scene {i + 1}", "back": n} for i, n in enumerate(narr[:8])]
    return {"quiz": quiz, "flashcards": cards, "summary": first[:6]}


def make_study_kit(router, plan: dict, language: str, audience: str) -> dict:
    narration = "\n".join(f"{i + 1}. {_s(sc.get('narration'), 600)}" for i, sc in enumerate(plan.get("scenes", [])))
    user = USER.format(title=plan.get("title", ""), audience=audience, language=language, narration=narration)
    return router.ask(SYSTEM, user, validate_kit, "study kit")


def public_quiz(kit: dict, reveal: bool) -> list[dict]:
    """Questions for the browser. Answers and explanations only after the post-quiz."""
    return [
        {
            "question": q["question"],
            "options": q["options"],
            **({"answer": q["answer"], "why": q.get("why", "")} if reveal else {}),
        }
        for q in kit.get("quiz", [])
    ]
