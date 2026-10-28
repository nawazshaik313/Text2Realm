"""Interactive quiz: a player page that pauses the video at each quiz and lets the viewer answer.

Writes quiz.json and player.html next to video.mp4. The page works offline (open it in any browser);
keep it in the same folder as the video.
"""
import json
import os


def quiz_items(plan, lead=0.0):
    """Every quiz in a timed plan, with the moment the video should pause for it.

    The pause is just after the narration finishes asking the question (estimated from word position) and after the
    options are on screen, but before the video reveals the answer.
    """
    items = []
    for i, sc in enumerate(plan["scenes"]):
        dur, t0 = sc.get("duration"), sc.get("start_time")
        if dur is None or t0 is None:
            continue
        for el in sc["elements"]:
            if el["type"] != "quiz":
                continue
            start = min(el.get("start", 0.0) * dur, max(0.0, dur - 1.2))  # same rule as the renderer
            left = dur - start
            reveal = t0 + start + max(2.6, min(left - 1.8, left * 0.62))
            options_on = t0 + start + 0.6 + len(el["options"]) * 0.35
            words = sc["narration"].split()
            q = next((k for k, w in enumerate(words) if w.rstrip("\"')").endswith("?")), None)
            asked = t0 + lead + sc.get("speech", 0) * (q + 1) / len(words) + 0.3 if q is not None and words else reveal
            items.append({
                "scene": i, "time": round(max(t0 + 0.5, min(max(asked, options_on), reveal - 0.15)), 2),
                "question": el["question"], "options": el["options"], "answer": el["answer"],
                "explanation": el.get("explanation", ""),
            })
    return items


def write_player(out_dir, plan, video_name="video.mp4", lead=0.0, video_src=None):
    """Write quiz.json and player.html. Returns the player path, or None when the video has no quiz.

    video_src overrides the <video> source (e.g. a data: URI so the page can be embedded without the file).
    """
    items = quiz_items(plan, lead)
    if not items:
        return None
    with open(os.path.join(out_dir, "quiz.json"), "w", encoding="utf-8") as f:
        json.dump({"title": plan["title"], "questions": items}, f, indent=2, ensure_ascii=False)
    path = os.path.join(out_dir, "player.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(player_html(plan["title"], items, video_src or video_name))
    return path


def player_html(title, items, video_src):
    data = json.dumps({"title": title, "questions": items}, ensure_ascii=False).replace("</", "<\\/")
    esc = (str(title).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    return PLAYER.replace("__TITLE__", esc).replace("__DATA__", data).replace("__VIDEO__", video_src.replace('"', "%22"))


PLAYER = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
  :root { --bg:#f4f5f8; --card:#ffffff; --ink:#1d2030; --muted:#5d6275; --line:#d9dce5; --accent:#f5a524;
          --ok:#22a861; --bad:#e04848; --shade:rgba(12,14,22,.62); }
  @media (prefers-color-scheme: dark) {
    :root { --bg:#12141c; --card:#1d2030; --ink:#eef0f6; --muted:#a3a8bb; --line:#33384b; }
  }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--ink); font:16px/1.45 system-ui,-apple-system,"Segoe UI",Arial,sans-serif; }
  main { max-width:1000px; margin:0 auto; padding:20px 16px 32px; }
  h1 { font-size:1.35rem; margin:0 0 4px; }
  .sub { color:var(--muted); margin:0 0 14px; font-size:.95rem; }
  .stage { position:relative; background:#000; border-radius:12px; overflow:hidden; }
  video { display:block; width:100%; height:auto; }
  .quiz { position:absolute; inset:0; display:none; align-items:center; justify-content:center; padding:16px;
          background:var(--shade); backdrop-filter:blur(3px); }
  .quiz.on { display:flex; }
  .card { width:min(680px,100%); max-height:100%; overflow:auto; background:var(--card); color:var(--ink);
          border-radius:14px; padding:20px; box-shadow:0 12px 40px rgba(0,0,0,.35); }
  .tag { display:inline-block; background:var(--accent); color:#1d2030; font-weight:700; font-size:.75rem;
         letter-spacing:.06em; padding:3px 9px; border-radius:6px; margin-bottom:8px; }
  .q { font-size:1.2rem; font-weight:650; margin:0 0 14px; }
  .opts { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
  @media (max-width:560px) { .opts { grid-template-columns:1fr; } .q { font-size:1.05rem; } .card { padding:14px; } }
  button.opt { display:flex; gap:10px; align-items:center; text-align:left; width:100%; min-height:48px; padding:10px 12px;
               border:2px solid var(--line); border-radius:10px; background:transparent; color:var(--ink);
               font:inherit; cursor:pointer; }
  button.opt:hover:not(:disabled) { border-color:var(--accent); }
  button.opt:focus-visible, .go:focus-visible { outline:3px solid var(--accent); outline-offset:2px; }
  .key { flex:none; width:28px; height:28px; border-radius:50%; display:grid; place-items:center; font-weight:700;
         background:var(--accent); color:#1d2030; font-size:.85rem; }
  button.opt.ok { border-color:var(--ok); background:color-mix(in srgb, var(--ok) 16%, transparent); }
  button.opt.bad { border-color:var(--bad); background:color-mix(in srgb, var(--bad) 14%, transparent); }
  button.opt:disabled { cursor:default; }
  .fb { margin:14px 0 0; display:none; }
  .fb.on { display:block; }
  .verdict { font-weight:700; margin:0 0 4px; }
  .verdict.ok { color:var(--ok); } .verdict.bad { color:var(--bad); }
  .why { color:var(--muted); margin:0 0 12px; }
  .go { font:inherit; font-weight:650; padding:10px 18px; border:0; border-radius:10px; background:var(--accent);
        color:#1d2030; cursor:pointer; }
  .bar { display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap; margin-top:12px; color:var(--muted); font-size:.95rem; }
  .score { font-weight:650; color:var(--ink); }
</style>
</head>
<body>
<main>
  <h1>__TITLE__</h1>
  <p class="sub">The video pauses for each quiz question. Pick an answer to continue.</p>
  <div class="stage">
    <video id="v" controls preload="metadata" playsinline src="__VIDEO__"></video>
    <div class="quiz" id="quiz" role="dialog" aria-modal="true" aria-labelledby="qtext">
      <div class="card">
        <span class="tag" id="qtag">QUIZ</span>
        <p class="q" id="qtext"></p>
        <div class="opts" id="opts"></div>
        <div class="fb" id="fb" aria-live="polite">
          <p class="verdict" id="verdict"></p>
          <p class="why" id="why"></p>
          <button class="go" id="go">Continue the video &#9654;</button>
        </div>
      </div>
    </div>
  </div>
  <div class="bar"><span id="progress"></span><span class="score" id="score"></span></div>
</main>
<script>
const DATA = __DATA__;
const v = document.getElementById("v"), box = document.getElementById("quiz");
const qs = DATA.questions, done = new Array(qs.length).fill(null);
let current = -1;

function updateBar() {
  const answered = done.filter(x => x !== null).length, right = done.filter(x => x === true).length;
  document.getElementById("progress").textContent = qs.length + (qs.length === 1 ? " quiz question" : " quiz questions") +
    " in this video";
  document.getElementById("score").textContent = answered ? "Score: " + right + " / " + answered : "";
}

function show(i) {
  current = i;
  v.pause();
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  const q = qs[i];
  document.getElementById("qtag").textContent = qs.length > 1 ? "QUIZ " + (i + 1) + " / " + qs.length : "QUIZ";
  document.getElementById("qtext").textContent = q.question;
  const opts = document.getElementById("opts");
  opts.innerHTML = "";
  q.options.forEach((o, k) => {
    const b = document.createElement("button");
    b.className = "opt";
    b.innerHTML = '<span class="key">' + "ABCD"[k] + '</span><span></span>';
    b.lastChild.textContent = o;
    b.onclick = () => answer(k);
    opts.appendChild(b);
  });
  document.getElementById("fb").classList.remove("on");
  box.classList.add("on");
  opts.firstChild.focus();
}

function answer(k) {
  const q = qs[current], right = k === q.answer, btns = document.querySelectorAll("button.opt");
  if (done[current] !== null) return;
  done[current] = right;
  btns.forEach((b, j) => { b.disabled = true; if (j === q.answer) b.classList.add("ok"); else if (j === k) b.classList.add("bad"); });
  const verdict = document.getElementById("verdict");
  verdict.textContent = right ? "Correct!" : "Not quite. The answer is " + "ABCD"[q.answer] + ": " + q.options[q.answer];
  verdict.className = "verdict " + (right ? "ok" : "bad");
  document.getElementById("why").textContent = q.explanation || "";
  document.getElementById("fb").classList.add("on");
  document.getElementById("go").focus();
  updateBar();
}

function resume() {
  box.classList.remove("on");
  current = -1;
  v.play();
}

document.getElementById("go").onclick = resume;
document.addEventListener("keydown", e => {
  if (current < 0) return;
  const k = "abcd1234".indexOf(e.key.toLowerCase());
  if (k >= 0 && done[current] === null) { answer(k % 4); e.preventDefault(); }
  else if (e.key === "Enter" && done[current] !== null && document.activeElement.id !== "go") { resume(); e.preventDefault(); }
});

let last = 0;
v.addEventListener("timeupdate", () => {
  const t = v.currentTime;
  if (current < 0 && !v.paused) {
    const i = qs.findIndex((q, j) => done[j] === null && last < q.time + 0.05 && t >= q.time && t < q.time + 4);
    if (i >= 0) show(i);
  }
  last = t;
});
v.addEventListener("seeked", () => { last = v.currentTime; });
v.addEventListener("ended", () => {
  const right = done.filter(x => x === true).length;
  if (done.some(x => x !== null))
    document.getElementById("score").textContent = "Final score: " + right + " / " + qs.length;
});
updateBar();
</script>
</body>
</html>
"""


def main():
    """python -m text2video.interactive output/<run>   -> adds player.html to an already rendered video."""
    import sys
    from .pipeline import LEAD
    folder = sys.argv[1] if len(sys.argv) > 1 else "."
    with open(os.path.join(folder, "timeline.json"), encoding="utf-8") as f:
        timeline = json.load(f)
    path = write_player(folder, timeline, "video.mp4", LEAD)
    print(f"saved {path}" if path else "this video has no quiz")


if __name__ == "__main__":
    main()
