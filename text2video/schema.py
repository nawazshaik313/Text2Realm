"""Scene-plan schema: validation + normalisation of whatever JSON the LLM returns.

Small local models (7-8B) often produce slightly wrong JSON: synonyms for
field names, missing values, unknown icons, too many elements. Everything is
repaired here so the renderer always receives a clean plan.
"""
import os

from .renderer import BACKGROUNDS, ENTRANCES, LOOPS, POSES, resolve_icon
from .renderer.anatomy import default_parts, match_parts, organ_in, resolve_organ

MOODS = ["calm", "upbeat", "inspiring", "suspense", "playful", "none"]
ELEMENT_TYPES = ["title", "text", "bullets", "icon", "character", "flow", "chart", "arrow", "label", "counter", "image", "code", "network",
                 "equation", "graph", "table", "quiz", "shape", "circuit", "anatomy"]
TYPE_ALIASES = {
    "heading": "title", "header": "title", "headline": "title", "subtitle": "text", "paragraph": "text",
    "caption": "label", "tag": "label", "badge": "label", "list": "bullets", "bullet_list": "bullets", "points": "bullets",
    "object": "icon", "emoji": "icon", "symbol": "icon", "picture": "icon", "illustration": "icon",
    "person": "character", "actor": "character", "human": "character", "avatar": "character", "presenter": "character",
    "diagram": "flow", "process": "flow", "steps": "flow", "flowchart": "flow", "timeline": "flow", "cycle": "flow",
    "bar_chart": "chart", "barchart": "chart", "number": "counter", "stat": "counter",
    "statistic": "counter", "photo": "image", "code_block": "code", "snippet": "code", "program": "code",
    "terminal": "code", "codeblock": "code", "neural_network": "network", "nn": "network", "neural_net": "network",
    "formula": "equation", "math": "equation", "latex": "equation", "derivation": "equation", "chemical_equation": "equation",
    "plot": "graph", "function": "graph", "line_chart": "graph", "line_graph": "graph", "function_plot": "graph", "curve": "graph",
    "mcq": "quiz", "question": "quiz", "multiple_choice": "quiz", "geometry": "shape", "triangle": "shape",
    "circuit_diagram": "circuit", "electric_circuit": "circuit", "comparison_table": "table", "grid": "table",
    "perceptron": "network", "mlp": "network", "layers": "network", "graph_network": "network",
    "organ": "anatomy", "anatomy_diagram": "anatomy", "organ_diagram": "anatomy", "body_part": "anatomy", "body_organ": "anatomy",
    "cell_diagram": "anatomy", "biology_diagram": "anatomy", "anatomical_diagram": "anatomy", "labelled_diagram": "anatomy",
}
POSITIONS = {
    "top_left": (0.2, 0.26), "top": (0.5, 0.2), "top_center": (0.5, 0.2), "top_right": (0.8, 0.26),
    "left": (0.24, 0.52), "center": (0.5, 0.52), "middle": (0.5, 0.52), "right": (0.76, 0.52),
    "bottom_left": (0.22, 0.74), "bottom": (0.5, 0.75), "bottom_center": (0.5, 0.75), "bottom_right": (0.78, 0.74),
    "center_left": (0.24, 0.52), "center_right": (0.76, 0.52), "left_center": (0.24, 0.52), "right_center": (0.76, 0.52),
}
SIZES = {"tiny": 0.09, "small": 0.14, "medium": 0.24, "large": 0.36, "huge": 0.46}
DEFAULT_POS = {"title": "top", "text": "bottom", "bullets": "right", "icon": "center", "character": "left",
               "flow": "center", "chart": "center", "label": "bottom", "counter": "center", "image": "center", "code": "center", "network": "center",
               "equation": "center", "graph": "center", "table": "center", "quiz": "center", "shape": "center", "circuit": "center",
               "anatomy": "center"}
DEFAULT_ENTER = {"title": "fade_in", "text": "fade_in", "bullets": "fade_in", "icon": "pop", "character": "slide_left",
                 "flow": "draw", "chart": "draw", "arrow": "draw", "label": "pop", "counter": "pop", "image": "fade_in", "code": "fade_in", "network": "draw",
                 "equation": "fade_in", "graph": "draw", "table": "fade_in", "quiz": "fade_in", "shape": "draw", "circuit": "draw",
                 "anatomy": "fade_in"}
ENTER_ALIASES = {"fade": "fade_in", "fadein": "fade_in", "appear": "fade_in", "zoom": "pop", "zoom_in": "pop",
                 "scale": "grow", "scale_in": "grow", "typewriter": "type", "typing": "type", "write": "type",
                 "slide": "slide_left", "slide_in": "slide_left", "slide_in_left": "slide_left", "from_left": "slide_left",
                 "slide_in_right": "slide_right", "from_right": "slide_right", "from_bottom": "slide_up", "rise": "slide_up",
                 "from_top": "slide_down", "drop": "slide_down", "walk_in": "slide_left", "bounce_in": "pop", "wipe": "draw"}
LOOP_ALIASES = {"rotate": "spin", "spinning": "spin", "rotation": "spin", "wobble": "sway", "swing": "sway",
                "hover": "float", "floating": "float", "beat": "pulse", "heartbeat": "pulse", "glow": "pulse",
                "jump": "bounce", "bouncing": "bounce", "vibrate": "shake"}
MAX_ELEMENTS = 6
BG_ALIASES = {"board": "classroom", "school": "classroom", "laboratory": "lab", "science": "lab", "sea": "ocean",
              "beach": "ocean", "star": "space", "galaxy": "space", "universe": "space", "field": "grass", "park": "grass",
              "jungle": "forest", "street": "city", "town": "city", "hill": "mountains", "cricket": "stadium"}
DIRECTIONS = {"down": (0, 0.22), "downward": (0, 0.22), "downwards": (0, 0.22), "up": (0, -0.22), "upward": (0, -0.22),
              "upwards": (0, -0.22), "left": (-0.16, 0), "right": (0.16, 0), "gravity": (0, 0.22), "weight": (0, 0.22)}


def _direction(*words):
    """(dx, dy) if any word names a direction ('arrow_down', 'pulls downward', 'gravity' ...), else None."""
    for w in words:
        for tok in _key(w).split("_"):
            if tok in DIRECTIONS:
                return DIRECTIONS[tok]
    return None


def _key(s):
    return str(s or "").strip().lower().replace("-", "_").replace(" ", "_")


def _get(d, *names, default=None):
    for n in names:
        if n in d and d[n] not in (None, ""):
            return d[n]
    return default


def _text(v, limit):
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        v = " ".join(str(x) for x in v)
    s = " ".join(str(v).split())
    return s[:limit].rstrip()


def parse_pos(v, default):
    if isinstance(v, (list, tuple)) and len(v) >= 2:
        try:
            x, y = float(v[0]), float(v[1])
            if x > 1.5 or y > 1.5:  # pixels given -> assume 1280x720
                x, y = x / 1280, y / 720
            return (min(0.95, max(0.05, x)), min(0.9, max(0.08, y)))
        except (TypeError, ValueError):
            pass
    if isinstance(v, dict):
        return parse_pos([v.get("x"), v.get("y")], default)
    k = _key(v)
    if k in POSITIONS:
        return POSITIONS[k]
    if k:
        has = lambda w: w in k
        x = 0.24 if has("left") else 0.76 if has("right") else 0.5
        y = 0.2 if has("top") or has("upper") else 0.75 if has("bottom") or has("lower") else 0.52
        if any(has(w) for w in ("left", "right", "top", "bottom", "upper", "lower", "center", "middle")):
            return (x, y)
    return POSITIONS[default]


def parse_size(v, default="medium"):
    if isinstance(v, (int, float)):
        v = float(v)
        if v > 1:
            v = v / 720
        return min(0.5, max(0.06, v))
    return SIZES.get(_key(v), SIZES[default])


def _num(v):
    try:
        if isinstance(v, str):
            v = v.replace(",", "").replace("%", "").strip()
        return float(v)
    except (TypeError, ValueError):
        return None


def element_type(raw):
    """Canonical type name of a raw element dict (aliases resolved), or '' if unknown."""
    t = _key(_get(raw, "type", "kind", "element")) if isinstance(raw, dict) else ""
    return t if t in ELEMENT_TYPES else TYPE_ALIASES.get(t, t if t in ELEMENT_TYPES else "")


def normalize_element(raw, warnings):
    if not isinstance(raw, dict):
        warnings.append(f"element is not an object: {raw!r}")
        return None
    t = _key(_get(raw, "type", "kind", "element"))
    if t not in ELEMENT_TYPES:  # real type names win over aliases
        t = TYPE_ALIASES.get(t, t)
    if t not in ELEMENT_TYPES:
        if _get(raw, "name", "icon"):
            t = "icon"
        elif _get(raw, "text", "content"):
            t = "text"
        else:
            warnings.append(f"unknown element type '{t}' dropped")
            return None
    el = {"type": t}
    el["pos"] = parse_pos(_get(raw, "pos", "position", "location", "at"), DEFAULT_POS.get(t, "center"))
    el["size"] = parse_size(_get(raw, "size", "scale"), "medium")
    col = _get(raw, "color", "colour")
    if isinstance(col, str) and col.strip():
        el["color"] = col.strip()
    enter = _key(_get(raw, "enter", "entrance", "animation", "anim", "animate", "effect", default=DEFAULT_ENTER.get(t, "fade_in")))
    enter = ENTER_ALIASES.get(enter, enter)
    el["enter"] = enter if enter in ENTRANCES else DEFAULT_ENTER.get(t, "fade_in")
    loop = _key(_get(raw, "loop", "idle", "repeat", default="none"))
    loop = LOOP_ALIASES.get(loop, loop)
    if loop in LOOPS and loop != "none":
        el["loop"] = loop
    if el["enter"] in LOOPS and el["enter"] != "none":  # LLM put a loop name in "enter"
        el["loop"], el["enter"] = el["enter"], "pop"
    st = _num(_get(raw, "start", "delay", "at_time", default=None))
    if st is not None:
        el["start"] = min(0.85, max(0.0, st if st <= 1 else st / 10))
    mo = _get(raw, "motion", "move", "move_to")
    if mo:
        to = mo.get("to") if isinstance(mo, dict) else mo
        el["motion"] = {"to": parse_pos(to, "center"),
                        "start": min(0.9, max(0.0, _num(mo.get("start")) or 0.25)) if isinstance(mo, dict) else 0.25,
                        "end": min(1.0, max(0.1, _num(mo.get("end")) or 0.85)) if isinstance(mo, dict) else 0.85}
        if el["motion"]["end"] <= el["motion"]["start"]:
            el["motion"]["end"] = min(1.0, el["motion"]["start"] + 0.4)

    if t in ("title", "text", "label"):
        el["text"] = _text(_get(raw, "text", "content", "value", "title", "label"), 90 if t != "text" else 220)
        if not el["text"]:
            warnings.append(f"{t} without text dropped")
            return None
        if t == "title":
            el["pos"] = parse_pos(_get(raw, "pos", "position"), "top")
    elif t == "bullets":
        items = _get(raw, "items", "points", "bullets", "list", "text", default=[])
        if isinstance(items, str):
            items = [s for s in items.replace(";", "\n").split("\n") if s.strip()]
        items = [_text(i.get("text") if isinstance(i, dict) else i, 80) for i in items if i]
        el["items"] = [i for i in items if i][:5]
        if not el["items"]:
            warnings.append("bullets without items dropped")
            return None
    elif t == "icon":
        el["name"] = _key(_get(raw, "name", "icon", "object", "value", "text", default="star"))
        lab = _text(_get(raw, "label", "caption"), 30)
        if lab:
            el["label"] = lab
        organ = resolve_organ(el["name"])
        if organ:  # normalize_scene turns it into an anatomy diagram when the scene is about that organ
            el["_organ"] = organ
            if not resolve_icon(el["name"]):
                return el
        # invented icon name: draw an arrow for directions, else a word label. "arrow_up" is the growth icon, but
        # in study videos the model means a direction (the growth icon is still reachable as "growth")
        if not resolve_icon(el["name"]) or el["name"] in ("arrow_up", "up_arrow"):
            d = _direction(el["name"])
            word = lab or el["name"].replace("_", " ")
            if d or "arrow" in el["name"] or "force" in el["name"] or "vector" in el["name"]:
                d = d or (0.16, 0)
                (x, y), lab_txt = el["pos"], lab or " ".join(w for w in el["name"].split("_") if w not in DIRECTIONS or w in ("gravity", "weight")).replace("arrow", "").strip()
                fake = {"type": "arrow", "from": [x - d[0] / 2, y - d[1] / 2], "to": [x + d[0] / 2, y + d[1] / 2],
                        "text": lab_txt, "color": el.get("color"), "start": raw.get("start")}
                warnings.append(f"icon '{el['name']}' drawn as an arrow")
                return normalize_element({k: v for k, v in fake.items() if v not in (None, "")}, warnings)
            warnings.append(f"unknown icon '{el['name']}' shown as a label")
            return normalize_element({"type": "label", "text": word, "pos": raw.get("pos") or raw.get("position"),
                                      "start": raw.get("start")}, warnings)
    elif t == "character":
        pose = _key(_get(raw, "pose", "action", "gesture", default="stand"))
        el["pose"] = pose if pose in POSES else {"talk": "point", "explain": "point", "happy": "cheer", "celebrate": "cheer",
                                                 "walking": "walk", "running": "run", "waving": "wave", "hello": "wave",
                                                 "thinking": "think", "sitting": "sit", "jumping": "jump",
                                                 "dancing": "dance", "batting": "bat"}.get(pose, "stand")
        face = _key(_get(raw, "facing", "face", "direction", default=""))
        el["facing"] = "left" if face == "left" else "right" if face == "right" else ("left" if el["pos"][0] > 0.6 else "right")
        for f, lim in (("label", 30), ("say", 90)):
            v = _text(_get(raw, f, *(["speech", "dialogue", "text"] if f == "say" else ["name"])), lim)
            if v:
                el[f] = v
        prop = _key(_get(raw, "prop", "holding", "holds", default=""))
        if prop:
            el["prop"] = prop
    elif t == "flow":
        steps = _get(raw, "steps", "items", "nodes", "stages", "points", default=[])
        if isinstance(steps, str):
            steps = [s for s in steps.replace("->", "\n").replace("→", "\n").split("\n") if s.strip()]
        steps = [_text(s.get("text") if isinstance(s, dict) else s, 40) for s in steps]
        el["steps"] = [s for s in steps if s][:6]
        if len(el["steps"]) < 2:
            warnings.append("flow needs >=2 steps, dropped")
            return None
    elif t == "chart":
        labels = _get(raw, "labels", "categories", "x", default=[])
        values = _get(raw, "values", "data", "y", default=[])
        if isinstance(values, dict):
            labels, values = list(values.keys()), list(values.values())
        if values and isinstance(values[0], dict):
            labels = [v.get("label", v.get("name", "")) for v in values]
            values = [v.get("value") for v in values]
        vals = [_num(v) for v in values]
        pairs = [(str(l), v) for l, v in zip(labels or [f"#{i + 1}" for i in range(len(vals))], vals) if v is not None and v >= 0]
        if len(pairs) < 2:
            warnings.append("chart needs >=2 numeric values, dropped")
            return None
        pairs = pairs[:6]
        el["labels"], el["values"] = [p[0][:14] for p in pairs], [p[1] for p in pairs]
        ttl = _text(_get(raw, "title"), 50)
        if ttl:
            el["title"] = ttl
        unit = _text(_get(raw, "unit", "suffix"), 4)
        if unit:
            el["unit"] = unit
    elif t == "arrow":
        el["from"] = parse_pos(_get(raw, "from", "start_pos", "source"), "left")
        el["to"] = parse_pos(_get(raw, "to", "end_pos", "target"), "right")
        lab = _text(_get(raw, "text", "label"), 30)
        if lab:
            el["text"] = lab
        d = _direction(_get(raw, "direction", "dir", default=""), *(lab or "").split())
        if d and not (_get(raw, "from", "start_pos", "source") and _get(raw, "to", "end_pos", "target")):
            x, y = parse_pos(_get(raw, "pos", "position"), "center")  # "gravity pulls down" -> point the arrow down
            el["from"], el["to"] = (x - d[0] / 2, y - d[1] / 2), (x + d[0] / 2, y + d[1] / 2)
    elif t == "counter":
        v = _num(_get(raw, "value", "number", "count", "text"))
        if v is None:
            warnings.append("counter without numeric value dropped")
            return None
        el["value"] = v
        for f, lim in (("prefix", 4), ("suffix", 6), ("label", 40)):
            s = _text(_get(raw, f), lim)
            if s:
                el[f] = s
    elif t == "image":
        el["path"] = str(_get(raw, "path", "src", "file", "image", default=""))
        cap = _text(_get(raw, "caption", "label"), 60)
        if cap:
            el["caption"] = cap
        if not el["path"] or not os.path.exists(el["path"]):  # the model sometimes invents a figure file
            warnings.append(f"image '{el['path']}' not found, dropped")
            return None
    elif t == "equation":
        lines = _get(raw, "lines", "steps", "latex", "equation", "formula", "expression", "text", "content", default=[])
        if isinstance(lines, str):
            lines = [l for l in lines.split("\n") if l.strip()]
        el["lines"] = [str(l).strip()[:140] for l in lines if str(l).strip()][:5]
        if not el["lines"]:
            warnings.append("equation without content dropped")
            return None
        lab = _text(_get(raw, "label", "caption", "name"), 50)
        if lab:
            el["label"] = lab
        if _get(raw, "highlight", "box"):
            el["highlight"] = True
    elif t == "graph":
        from .renderer.study import safe_expr
        curves = _get(raw, "curves", "functions", "series", default=None)
        if curves is None:
            e = _get(raw, "expr", "function", "equation", "y", "formula")
            pts = _get(raw, "points", "data")
            curves = []
            if e:
                curves += [{"expr": x} for x in (e if isinstance(e, list) else [e])]
            if pts:
                curves.append({"points": pts})
        if isinstance(curves, dict):
            curves = [curves]
        good = []
        for cv in curves if isinstance(curves, list) else []:
            if isinstance(cv, str):
                cv = {"expr": cv}
            if not isinstance(cv, dict):
                continue
            item = {}
            ex = cv.get("expr") or cv.get("function") or cv.get("y") or cv.get("equation")
            if ex:
                try:
                    safe_expr(ex)
                    item["expr"] = str(ex)
                except Exception as err:
                    warnings.append(f"graph curve '{ex}' rejected: {err}")
                    continue
            elif cv.get("points"):
                try:
                    item["points"] = [[float(p[0]), float(p[1])] for p in cv["points"]][:60]
                except (TypeError, ValueError, IndexError):
                    continue
                if len(item["points"]) < 2:
                    continue
            else:
                continue
            lab = _text(cv.get("label") or cv.get("name"), 20)
            if lab:
                item["label"] = lab
            good.append(item)
        if not good:
            warnings.append("graph without a valid expression or points dropped")
            return None
        el["curves"] = good[:4]
        xr = _get(raw, "x_range", "domain", "xrange")
        try:
            a, b = float(xr[0]), float(xr[1])
            el["x_range"] = [min(a, b), max(a, b)] if a != b else [-5, 5]
        except (TypeError, ValueError, IndexError):
            el["x_range"] = [-5, 5]
        yr = _get(raw, "y_range", "yrange")
        try:
            el["y_range"] = [float(yr[0]), float(yr[1])]
        except (TypeError, ValueError, IndexError):
            pass
        for f, lim in (("x_label", 16), ("y_label", 16), ("title", 50)):
            v = _text(_get(raw, f), lim)
            if v:
                el[f] = v
    elif t == "table":
        cols = _get(raw, "columns", "headers", "header", "cols", default=[])
        rows = _get(raw, "rows", "data", "cells", default=[])
        if isinstance(rows, list) and rows and isinstance(rows[0], dict):
            cols = cols or list(rows[0].keys())
            rows = [[r.get(k, "") for k in cols] for r in rows]
        if not cols and rows:
            cols, rows = rows[0], rows[1:]
        cols = [_text(c, 22) for c in cols][:6]
        n = len(cols)
        clean = []
        for r in rows if isinstance(rows, list) else []:
            if not isinstance(r, list):
                continue
            r = [_text(x, 26) for x in r][:n] + [""] * max(0, n - len(r))
            clean.append(r)
        if n < 1 or not clean:
            warnings.append("table without columns/rows dropped")
            return None
        el["columns"], el["rows"] = cols, clean[:7]
        hc = _num(_get(raw, "highlight_col", "highlight_column"))
        if hc is not None and 0 <= hc < n:
            el["highlight_col"] = int(hc)
    elif t == "quiz":
        el["question"] = _text(_get(raw, "question", "q", "text", "prompt"), 160)
        opts = _get(raw, "options", "choices", "answers", default=[])
        if isinstance(opts, dict):
            opts = list(opts.values())
        opts = [_text(o.get("text") if isinstance(o, dict) else o, 60) for o in opts][:4]
        opts = [o for o in opts if o]
        if not el["question"] or len(opts) < 2:
            warnings.append("quiz needs a question and 2-4 options, dropped")
            return None
        ans = _get(raw, "answer", "correct", "correct_answer", "answer_index", default=0)
        idx = None
        if isinstance(ans, (int, float)):
            idx = int(ans)
            if idx >= len(opts):
                idx = idx - 1
        elif isinstance(ans, str):
            a = ans.strip()
            if len(a) == 1 and a.upper() in "ABCD":
                idx = "ABCD".index(a.upper())
            elif a.isdigit():
                idx = int(a) - 1 if int(a) >= 1 else 0
            else:
                low = [o.lower() for o in opts]
                idx = low.index(a.lower()) if a.lower() in low else next((i for i, o in enumerate(low) if a.lower() in o or o in a.lower()), 0)
        el["options"] = [o.split(") ", 1)[-1] if len(o) > 3 and o[1:3] in (") ", ". ") else o for o in opts]
        el["answer"] = max(0, min(len(opts) - 1, idx or 0))
        ex = _text(_get(raw, "explanation", "reason", "why"), 140)
        if ex:
            el["explanation"] = ex
    elif t == "shape":
        from .renderer.study import SHAPE_KINDS
        k = _key(_get(raw, "kind", "shape", "name", "figure", default="right_triangle"))
        k = {"right_angled_triangle": "right_triangle", "right_angle_triangle": "right_triangle", "rect": "rectangle",
             "box": "rectangle", "pythagoras": "right_triangle"}.get(k, k)
        el["kind"] = k if k in SHAPE_KINDS else "right_triangle" if "right" in k else "triangle" if "tri" in k else "circle" if "circ" in k else "rectangle"
        labs = _get(raw, "labels", "sides", default={})
        keys = {"right_triangle": "abc", "triangle": "abc", "circle": "r", "rectangle": ["l", "w"], "square": ["l", "w"]}[el["kind"]]
        if isinstance(labs, list):
            labs = {kk: v for kk, v in zip(keys, labs)}
        if isinstance(labs, dict):
            el["labels"] = {str(kk): _text(v, 14) for kk, v in labs.items() if _text(v, 14)}
        verts = _get(raw, "vertices", "points", "corners", default=[])
        if isinstance(verts, str):
            verts = list(verts.replace(",", "").replace(" ", ""))
        el["vertices"] = [_text(v, 3) for v in verts][:4] if isinstance(verts, list) else []
        cap = _text(_get(raw, "caption", "label", "text"), 50)
        if cap:
            el["caption"] = cap
        if _get(raw, "size") is None:
            el["size"] = SIZES["medium"]
    elif t == "anatomy":
        name = _get(raw, "name", "organ", "kind", "subject", "object", "text", default="")
        organ = resolve_organ(name)
        if not organ:
            warnings.append(f"no anatomy diagram for '{name}', shown as a label")
            return normalize_element({"type": "label", "text": str(name) or "diagram", "pos": raw.get("pos")}, warnings) if name else None
        el["name"] = organ
        labs = _get(raw, "labels", "parts", "label")
        if isinstance(labs, str):
            labs = [labs]
        if isinstance(labs, list):  # keep only real part names, in the given order
            names = []
            for lb in labs:
                for m in (match_parts(organ, lb) if isinstance(lb, str) else []):
                    if m not in names:
                        names.append(m)
            if names:
                el["labels"] = names[:8]
        elif labs is False:
            el["labels"] = []
        hl = _get(raw, "highlight", "focus", "emphasis")
        hits = match_parts(organ, hl) if isinstance(hl, str) else []
        if hits:
            el["highlight"] = hits[0]
            if "labels" in el and hits[0] not in el["labels"]:
                el["labels"] = [hits[0]] + el["labels"][:7]
        if _get(raw, "size") is None:
            el["size"] = SIZES["large"]
    elif t == "circuit":
        from .renderer.study import CIRCUIT_PARTS
        alias = {"cell": "battery", "battery_cell": "battery", "power": "battery", "source": "battery", "dc_source": "battery",
                 "lamp": "bulb", "light": "bulb", "light_bulb": "bulb", "key": "switch", "resistance": "resistor", "r": "resistor",
                 "rheostat": "resistor", "a": "ammeter", "v": "voltmeter", "c": "capacitor", "l": "inductor", "coil": "inductor"}
        comps = _get(raw, "components", "parts", "elements", default=["battery", "switch", "bulb", "resistor"])
        if isinstance(comps, str):
            comps = [p for p in comps.replace("->", ",").replace("-", ",").split(",") if p.strip()]
        labels = []
        out = []
        for cp in comps if isinstance(comps, list) else []:
            name = cp.get("type") or cp.get("name") if isinstance(cp, dict) else cp
            k = _key(name)
            k = alias.get(k, k)
            if k not in CIRCUIT_PARTS:
                k = next((p for p in CIRCUIT_PARTS if p in k), None)
            if k:
                out.append(k)
                labels.append(_text(cp.get("label") or cp.get("value"), 14) if isinstance(cp, dict) else "")
        if not out:
            out = ["battery", "switch", "bulb"]
        if "battery" not in out:
            out.insert(0, "battery")
            labels.insert(0, "")
        el["components"] = out[:6]
        lab2 = _get(raw, "labels", "values")
        if isinstance(lab2, list):
            labels = [_text(x, 14) for x in lab2] + labels[len(lab2):]
        el["labels"] = labels[:len(el["components"])]
        closed = _get(raw, "closed", "on", default=True)
        el["closed"] = str(closed).lower() not in ("false", "0", "no", "open", "off")
    elif t == "network":
        ly = _get(raw, "layers", "sizes", "nodes", "structure", default=[3, 4, 2])
        if isinstance(ly, str):
            ly = [p for p in ly.replace("-", ",").replace("x", ",").split(",") if p.strip()]
        ly = [int(_num(v.get("nodes") if isinstance(v, dict) else v) or 0) for v in ly] if isinstance(ly, list) else []
        ly = [min(6, max(1, v)) for v in ly if v > 0][:6]
        el["layers"] = ly if len(ly) >= 2 else [3, 4, 2]
        labs = _get(raw, "labels", "layer_labels", "names", default=[])
        if isinstance(labs, list):
            el["labels"] = [_text(x, 14) for x in labs][:len(el["layers"])]
        mode = _key(_get(raw, "mode", "direction", "flow", default="static"))
        mode = {"backprop": "backward", "backpropagation": "backward", "gradient": "backward", "back": "backward",
                "forward_pass": "forward", "inference": "forward", "train": "both", "training": "both"}.get(mode, mode)
        el["mode"] = mode if mode in ("forward", "backward", "both", "static") else "static"
    elif t == "code":
        code = _get(raw, "code", "content", "text", "source", default="")
        if isinstance(code, list):
            code = "\n".join(str(x) for x in code)
        code = str(code).replace("\t", "    ").strip("\n")
        lines = [l.rstrip()[:70] for l in code.split("\n")][:14]
        if not any(l.strip() for l in lines):
            warnings.append("code without content dropped")
            return None
        el["code"] = "\n".join(lines)
        lang = _text(_get(raw, "language", "lang"), 12)
        if lang:
            el["language"] = lang
    return el


def _spread(elements):
    """Nudge elements that the LLM put in exactly the same spot."""
    seen = {}
    for el in elements:
        if el["type"] in ("arrow",):
            continue
        k = (round(el["pos"][0], 2), round(el["pos"][1], 2))
        n = seen.get(k, 0)
        if n:
            dx = 0.17 * ((n + 1) // 2) * (1 if n % 2 else -1)
            el["pos"] = (min(0.9, max(0.1, el["pos"][0] + dx)), el["pos"][1])
        seen[k] = n + 1


MAIN = {"equation", "graph", "table", "quiz", "circuit", "network", "code", "flow", "chart", "shape", "image", "anatomy"}
DECOR = {"icon", "character", "label", "counter", "arrow"}  # can be dropped when there is no free space
SLOTS = [(0.13, 0.52), (0.87, 0.52), (0.14, 0.27), (0.86, 0.27), (0.15, 0.76), (0.85, 0.76), (0.5, 0.2), (0.5, 0.8)]
AR = 9 / 16  # converts a length in frame heights to frame widths


def _plain_len(s):
    import re
    s = re.sub(r"\\(sin|cos|tan|cot|sec|csc|log|ln|exp|lim|max|min)\b", r"\1", str(s))
    return len(re.sub(r"[{}_^\\ ]", "", re.sub(r"\\[a-zA-Z]+", "x", s))) or 1


def _box(el, pos=None):
    """Rough footprint (x0, y0, x1, y1) in frame fractions, mirroring the sizes used by the renderer."""
    t, s = el["type"], el["size"]
    x, y = pos or el["pos"]
    side = not 0.32 < x < 0.68
    if t == "arrow":
        (ax, ay), (bx, by) = el["from"], el["to"]
        return (min(ax, bx) - 0.02, min(ay, by) - 0.03, max(ax, bx) + 0.02, max(ay, by) + 0.03)
    if t == "quiz":
        return (0.11, y - 0.31, 0.89, y + 0.3)
    if t == "character":
        k = s / 0.24
        x0, y0, x1, y1 = x - 0.06 * k, y - 0.17 * k, x + 0.06 * k, y + 0.16 * k
        if el.get("say"):  # speech bubble above, on the facing side
            bx = x + (0.055 if el.get("facing", "right") == "right" else -0.055) * k
            x0, x1, y0 = min(x0, bx - 0.12), max(x1, bx + 0.12), y - 0.25 * k
        return (x0, y0, x1, y1)
    if t == "graph":
        w, h = (0.42 if side else 0.6) + 0.08, 0.6
    elif t == "circuit":
        w, h = (0.36 if side else 0.46) + 0.1, 0.58
    elif t == "chart":
        w, h = (0.4 if side else 0.56) + 0.05, 0.58
    elif t == "network":
        w, h = (0.38 if side else 0.56) + 0.06, 0.64
    elif t == "anatomy":  # drawing box plus a label column on each side
        sz = 0.56 if side else 0.66
        w, h = sz * AR + (0.4 if el.get("labels", True) else 0.04), sz + 0.02
    elif t == "flow":
        w, h = 0.86, 0.22
    elif t == "table":
        w, h = min(0.46 if side else 0.84, 0.04 + 0.15 * len(el["columns"])), 0.08 * (len(el["rows"]) + 1) + 0.02
    elif t == "code":
        lines = el["code"].split("\n")
        w, h = min(0.6, max(0.3, 0.0135 * max(len(l) for l in lines) + 0.06)), min(0.62, 0.05 * len(lines) + 0.1)
    elif t == "equation":
        px = 0.035 + s * 0.09
        w = min(0.9, max(_plain_len(l) for l in el["lines"]) * px * 0.55 * AR + 0.05)
        h = len(el["lines"]) * px * 1.9 + (0.06 if el.get("label") else 0.03)
    elif t == "shape":
        sz = s * 1.45
        w, h = sz * 1.4 * AR + 0.06, sz + 0.1
    elif t == "image":
        sz = s * 1.6
        w, h = sz * 1.6 * AR + 0.03, sz + (0.1 if el.get("caption") else 0.05)
    elif t == "title":
        px = 0.04 + s * 0.13
        w, h = min(0.86, len(el["text"]) * px * 0.55 * AR + 0.02), px * 2.2
    elif t == "text":
        px, maxw = 0.03 + s * 0.07, 0.4 if side else 0.74
        tw = len(el["text"]) * px * 0.5 * AR
        w, h = min(tw, maxw) + 0.04, (int(tw / maxw) + 1) * px * 1.3 + 0.05
    elif t == "bullets":
        maxw = 0.4 if side else 0.66
        w, h = min(maxw, max(len(i) for i in el["items"]) * 0.042 * 0.5 * AR + 0.07), len(el["items"]) * 0.075 + 0.05
    elif t == "icon":
        w, h = s * AR * 1.1, s * 1.1 + (0.07 if el.get("label") else 0)
    elif t == "label":
        w, h = len(el["text"]) * 0.036 * 0.55 * AR + 0.05, 0.075
    elif t == "counter":
        w, h = (0.3 if side else 0.4), 0.22 if el.get("label") else 0.16
    else:
        w, h = 0.2, 0.2
    if t in MAIN:
        w, h = w * el.get("fit", 1.0), h * el.get("fit", 1.0)
    x = min(0.97 - w / 2, max(0.03 + w / 2, x)) if w < 0.94 else 0.5  # renderers keep wide elements inside the frame
    return (x - w / 2, y - h / 2, x + w / 2, y + h / 2)


def _overlap(a, b):
    """Overlap area as a fraction of the smaller box."""
    ix = min(a[2], b[2]) - max(a[0], b[0])
    iy = min(a[3], b[3]) - max(a[1], b[1])
    if ix <= 0 or iy <= 0:
        return 0.0
    small = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])) or 1e-6
    return ix * iy / small


def _inside(b):
    return b[0] >= 0.0 and b[2] <= 1.0 and b[1] >= 0.05 and b[3] <= 0.87  # 0.87+ is the subtitle strip


def _layout(elements, warnings, idx):
    """Resolve collisions so the LLM's layout never puts two things on top of each other."""
    mains = [e for e in elements if e["type"] in MAIN]
    quiz = next((e for e in mains if e["type"] == "quiz"), None)
    if quiz:  # the quiz card uses the whole stage
        if len(elements) > 1:
            warnings.append(f"scene {idx}: quiz shown alone, {len(elements) - 1} other element(s) removed")
        quiz["pos"] = (0.5, 0.52)
        quiz.pop("motion", None)
        return [quiz]
    if len(mains) > 2:
        warnings.append(f"scene {idx}: {len(mains)} main diagrams, kept the first 2")
        for e in mains[2:]:
            elements.remove(e)
        mains = mains[:2]
    if len(mains) == 2 and _overlap(_box(mains[0]), _box(mains[1])) > 0.05:
        a, b = sorted(mains, key=lambda e: e["pos"][0])
        for pa, pb in (((0.27, 0.54), (0.73, 0.54)), ((0.5, 0.3), (0.5, 0.66))):  # side by side, else stacked
            ba, bb = _box(a, pa), _box(b, pb)
            if _overlap(ba, bb) <= 0.05 and _inside(ba) and _inside(bb):
                a["pos"], b["pos"] = pa, pb
                break
        else:  # the two diagrams do not fit together: keep the one the model listed first
            warnings.append(f"scene {idx}: two diagrams do not fit, kept {mains[0]['type']}")
            elements.remove(mains[1])
            mains = mains[:1]
        for e in mains:
            e.pop("motion", None)
    # headers (a title, or a centred text/label near the top) stay on top: diagrams move below them, shrinking if needed
    titles = [e for e in elements if e["type"] == "title" or
              (e["type"] in ("text", "label") and e["pos"][1] <= 0.3 and 0.32 < e["pos"][0] < 0.68 and not e.get("motion"))]
    for tb in map(_box, titles):
        for e in mains:
            _push_below(tb, e)
    placed = [_box(e) for e in mains + titles]
    keep = []
    for el in elements:
        if el["type"] in MAIN or any(el is t for t in titles):
            keep.append(el)
            continue
        box = _box(el)
        if el.get("motion") and el["type"] != "arrow":  # animated on purpose (a ball leaving the bat ...)
            keep.append(el)
            continue
        if el["type"] == "arrow":  # placed last, once everything it could cross is known
            continue
        if all(_overlap(box, p) <= 0.12 for p in placed):
            placed.append(box)
            keep.append(el)
            continue
        best = None
        for slot in SLOTS:
            b = _box(el, slot)
            if not _inside(b):
                continue
            score = max([_overlap(b, p) for p in placed] + [0.0])
            if best is None or score < best[0]:
                best = (score, slot, b)
        if best and (best[0] <= 0.12 or el["type"] not in DECOR):
            el["pos"] = best[1]
            el.pop("motion", None)
            placed.append(best[2])
            keep.append(el)
        else:
            warnings.append(f"scene {idx}: no free space for {el['type']}, removed")
    for e in keep:  # a caption moved to the top centre while placing: diagrams make room below it as well
        if e["type"] in ("text", "label") and not any(e is t for t in titles) and e["pos"][1] <= 0.3 and 0.32 < e["pos"][0] < 0.68:
            for m in mains:
                _push_below(_box(e), m)
    for el in [e for e in elements if e["type"] == "arrow"]:
        others = [e for e in keep if e["type"] != "arrow"]
        if any(_overlap(_box(el), _box(m)) > 0.12 for m in mains):  # one drawn across a diagram only adds clutter
            warnings.append(f"scene {idx}: arrow over a diagram removed")
            continue
        if not _arrow_clear(el, others):
            mid = (el["from"][1] + el["to"][1]) / 2
            for y in (0.36, 0.66, 0.3, 0.8, 0.44, 0.6):  # same arrow, moved to a free row
                dy = y - mid
                moved = dict(el, **{"from": (el["from"][0], el["from"][1] + dy), "to": (el["to"][0], el["to"][1] + dy)})
                b = _box(moved)
                if _inside(b) and b[1] > 0.1 and _arrow_clear(moved, others) and all(_overlap(b, _box(m)) <= 0.12 for m in mains):
                    el["from"], el["to"] = moved["from"], moved["to"]
                    el["pos"] = (el["pos"][0], el["pos"][1] + dy)
                    warnings.append(f"scene {idx}: arrow moved off the text it crossed")
                    break
            else:
                warnings.append(f"scene {idx}: arrow crossing text removed")
                continue
        keep.append(el)
    order = {id(e): k for k, e in enumerate(elements)}
    return sorted(keep, key=lambda e: order[id(e)])  # keep the model's order (it sets when each element appears)


def _push_below(tb, e):
    """Move diagram e below the header box tb, shrinking it (not below 60 %) when the space left is too small."""
    mb = _box(e)
    if _overlap(tb, mb) <= 0:
        return
    top, h = tb[3] + 0.01, mb[3] - mb[1]
    if h > 0.87 - top:
        e["fit"] = round(max(0.6, e.get("fit", 1.0) * (0.87 - top) / h), 3)
        h = _box(e)[3] - _box(e)[1]
    e["pos"] = (e["pos"][0], top + h / 2)


def _arrow_clear(el, others):
    """True if the arrow's shaft and caption cross no label, text or picture (it may start or end at an icon)."""
    (ax, ay), (bx, by) = el["from"], el["to"]
    boxes = []
    for o in others:
        x0, y0, x1, y1 = _box(o)
        if o["type"] in ("icon", "character"):  # only the middle of a picture counts
            cx, cy, hw, hh = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 4, (y1 - y0) / 4
            x0, y0, x1, y1 = cx - hw, cy - hh, cx + hw, cy + hh
        boxes.append((x0, y0, x1, y1))
    pts = [(ax + (bx - ax) * k / 20, ay + (by - ay) * k / 20) for k in range(3, 18)]
    if el.get("text"):
        mx, my, half = (ax + bx) / 2, (ay + by) / 2 - 0.04, len(el["text"]) * 0.032 * 0.55 * AR / 2
        pts += [(mx + half * f, my + dy) for f in (-1, -0.5, 0, 0.5, 1) for dy in (-0.015, 0.015)]
    return not any(x0 <= px <= x1 and y0 <= py <= y1 for px, py in pts for x0, y0, x1, y1 in boxes)


BIO_SUBJECTS = {"biology", "medicine", "health", "zoology", "botany", "physiology", "anatomy", "life_science", "nursing"}
BIO_CUES = ("blood", "organ", "body", "pump", "beat", "breath", "oxygen", "nerve", "tissue", "muscle", "digest", "food",
            "urine", "gene", "inherit", "chamber", "alive", "living", "organism", "plant", "animal", "human", "membrane",
            "nucleus", "biology", "vision", "retina", "excret", "respirat")


def _organs(elements, text, subject, warnings, idx):
    """Organ icons become realistic anatomy diagrams in scenes about that organ; diagram labels follow the narration."""
    low = text.lower()
    bio = subject in BIO_SUBJECTS or any(c in low for c in BIO_CUES)
    out = []
    for el in elements:
        organ = el.pop("_organ", None)
        if el["type"] == "label" and len(el["text"].split()) <= 3 and resolve_organ(el["text"]) and bio:
            organ = resolve_organ(el["text"])  # a word tag like "liver": show the organ itself
            if organ_in(text) != organ:
                organ = None
        if organ and bio and (organ_in(text) == organ or match_parts(organ, text)):
            warnings.append(f"scene {idx}: '{el.get('name') or el.get('text')}' {el['type']} drawn as a labelled {organ} diagram")
            el = {"type": "anatomy", "name": organ, "pos": (0.5, 0.52), "size": SIZES["large"], "enter": "fade_in",
                  **({"start": el["start"]} if "start" in el else {})}
        elif organ and el["type"] == "icon" and not resolve_icon(el["name"]):  # not about the organ: a word label
            el = normalize_element({"type": "label", "text": el.get("label") or el["name"].replace("_", " "),
                                    "pos": el["pos"]}, warnings)
            if not el:
                continue
        out.append(el)
    diagrams = [e for e in out if e["type"] == "anatomy"]
    for e in diagrams[1:]:  # one organ diagram per scene
        out.remove(e)
    if not diagrams:
        return out
    a = diagrams[0]
    said, named = match_parts(a["name"], text), match_parts(a["name"], text, groups=False)
    if said:  # the narration decides which parts are labelled (the model often copies the prompt example)
        a["labels"] = said[:8]
    elif a.get("labels") != []:  # nothing named (hook, summary): the main parts
        a["labels"] = default_parts(a["name"])
    if a.get("highlight") not in named:  # glow only for a part the narration names itself
        a.pop("highlight", None)
    if not a.get("highlight") and 1 <= len(named) <= 2:  # the scene is about one part: make it glow
        a["highlight"] = named[0]
    others = [e for e in out if e["type"] in MAIN and e is not a]
    for f in [e for e in others if e["type"] == "flow"]:  # a flow of organ parts is shown on the diagram itself
        hits = [m for step in f["steps"] for m in match_parts(a["name"], step)]
        if len(hits) * 2 >= len(f["steps"]):
            a["labels"] = list(dict.fromkeys(hits + a["labels"]))[:8]
            out.remove(f)
            others.remove(f)
            warnings.append(f"scene {idx}: flow of {a['name']} parts shown as diagram labels")
    if all(e["type"] in ("flow", "bullets") for e in others):  # the diagram is the main visual
        out.remove(a)
        out.insert(0, a)
    return out


def normalize_scene(raw, idx=0, subject=None):
    """Returns (scene, warnings). Raises ValueError if the scene is unusable."""
    w = []
    if not isinstance(raw, dict):
        raise ValueError("scene must be a JSON object")
    narration = _text(_get(raw, "narration", "voiceover", "voice_over", "script", "text", "speech"), 400)
    bg = _key(_get(raw, "background", "bg", "setting", default="plain"))
    if bg not in BACKGROUNDS:
        guess = next((b for b in BACKGROUNDS if b in bg), None) or next(
            (v for k, v in BG_ALIASES.items() if k in bg), None)
        w.append(f"scene {idx}: unknown background '{bg}' -> {guess or 'plain'}")
        bg = guess or "plain"
    elems_raw = _get(raw, "elements", "objects", "items", "visuals", default=[])
    if isinstance(elems_raw, dict):
        elems_raw = [elems_raw]
    elements = []
    for e in elems_raw if isinstance(elems_raw, list) else []:
        el = normalize_element(e, w)
        if el:
            elements.append(el)
    if len(elements) > MAX_ELEMENTS:
        w.append(f"scene {idx}: {len(elements)} elements, kept first {MAX_ELEMENTS}")
        elements = elements[:MAX_ELEMENTS]
    if not elements:
        raise ValueError("scene has no valid elements; include at least one element such as an icon or title")
    titles = [e for e in elements if e["type"] == "title"]
    for extra in titles[1:]:
        extra["type"] = "text"
    eqs = [e for e in elements if e["type"] == "equation"]
    if len(eqs) > 1:  # steps of one calculation split over several equations -> one derivation, line by line
        eqs[0]["lines"] = [l for e in eqs for l in e["lines"]][:5]
        eqs[0]["highlight"] = eqs[0].get("highlight") or any(e.get("highlight") for e in eqs)
        elements = [e for e in elements if e not in eqs[1:]]
    elements = _organs(elements, narration + " " + _text(_get(raw, "visual", "description"), 300), subject, w, idx)
    _spread(elements)
    elements = _layout(elements, w, idx)
    n = len(elements)
    for i, el in enumerate(elements):
        if "start" not in el:
            el["start"] = round(0.03 + i * min(0.16, 0.55 / max(1, n)), 3)
    return {"narration": narration, "visual": _text(_get(raw, "visual", "description", "visual_description"), 300),
            "background": bg, "elements": elements}, w


def normalize_plan(plan):
    """Validate a full plan. Returns (plan, warnings)."""
    warnings = []
    if not isinstance(plan, dict) or not isinstance(plan.get("scenes"), list) or not plan["scenes"]:
        raise ValueError("plan must contain a non-empty 'scenes' list")
    out = {
        "title": _text(plan.get("title") or "Untitled", 80),
        "subject": _key(plan.get("subject")) or "general",
        "audience": _key(plan.get("audience")) or "general",
        "mood": _key(plan.get("mood")) if _key(plan.get("mood")) in MOODS else "inspiring",
        "theme": "light" if _key(plan.get("theme")) == "light" else "dark",
        "accent": plan.get("accent") if isinstance(plan.get("accent"), str) else "#FFB020",
        "scenes": [],
    }
    if isinstance(plan.get("planning"), dict):
        out["planning"] = plan["planning"]
    for i, sc in enumerate(plan["scenes"]):
        try:
            s, w = normalize_scene(sc, i, out["subject"])
            warnings += w
            if not s["narration"]:
                warnings.append(f"scene {i}: empty narration")
            out["scenes"].append(s)
        except ValueError as e:
            warnings.append(f"scene {i} dropped: {e}")
    if not out["scenes"]:
        raise ValueError("no usable scenes in plan")
    return out, warnings
