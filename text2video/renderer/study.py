"""Study-specific elements: equation, graph, table, quiz, shape (geometry), circuit.

These close the gaps for maths, physics, chemistry, electrical and exam-style content.
"""
import ast
import io
import math

import numpy as np
from PIL import Image

from .canvas import rgb, rgba, shade, get_font

PALETTE = [(52, 120, 246), (46, 170, 90), (244, 140, 40), (230, 57, 70), (140, 82, 220), (20, 170, 160)]


def _ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _fit_x(x, half_w, W, margin=0.03):
    lo, hi = W * margin + half_w, W * (1 - margin) - half_w
    return x if lo > hi else min(hi, max(lo, x))


def _side(el):
    return not 0.32 < el["pos"][0] < 0.68


def _panel(c, ctx, box, r=18):
    if ctx["panels"]:
        c.rrect(box, r, fill=ctx["panel"])


# ====================================================================== equation
_EQ_CACHE = {}


def _mathtext_image(tex, px, color):
    """Render LaTeX-like maths with matplotlib mathtext (no LaTeX install needed)."""
    key = (tex, int(px), color)
    if key in _EQ_CACHE:
        return _EQ_CACHE[key]
    im = None
    try:
        from matplotlib.mathtext import math_to_image
        from matplotlib.font_manager import FontProperties
        s = tex.strip()
        if "$" not in s:
            s = f"${s}$"
        buf = io.BytesIO()
        math_to_image(s, buf, prop=FontProperties(size=px, family="DejaVu Sans"), dpi=72, format="png", color="black")
        buf.seek(0)
        g = Image.open(buf).convert("RGBA")
        g.load()
        # build alpha from darkness so the background is transparent, then tint with the wanted colour
        bg = Image.new("RGBA", g.size, (255, 255, 255, 255))
        bg.alpha_composite(g)
        alpha = bg.convert("L").point(lambda v: 255 - v)
        im = Image.new("RGBA", g.size, tuple(color) + (255,))
        im.putalpha(alpha)
    except Exception:
        im = None
    _EQ_CACHE[key] = im
    return im


def _plain_math(tex):
    """Fallback when mathtext can't parse: make it readable as plain text."""
    rep = {r"\times": "×", r"\cdot": "·", r"\rightarrow": "→", r"\to": "→", r"\pi": "π", r"\theta": "θ",
           r"\alpha": "α", r"\beta": "β", r"\lambda": "λ", r"\Delta": "Δ", r"\sum": "Σ", r"\sqrt": "√",
           r"\leq": "≤", r"\geq": "≥", r"\neq": "≠", r"\approx": "≈", r"\infty": "∞", r"\mu": "μ", r"\Omega": "Ω",
           r"\partial": "∂", r"\frac": "", "{": "", "}": "", "$": "", "\\": ""}
    for k, v in rep.items():
        tex = tex.replace(k, v)
    return tex.replace("^2", "²").replace("^3", "³")


def draw_equation(c, el, st, ctx):
    W, H = ctx["W"], ctx["H"]
    lines = el["lines"]
    px = H * (0.035 + el["size"] * 0.09) * st["scale"]
    col = rgb(el.get("color"), ctx["text"])
    imgs = []
    for ln in lines:
        im = _mathtext_image(ln, px * c.ss, col)
        imgs.append(im)
    heights = [(im.height / c.ss if im else px * 1.2) + px * 0.55 for im in imgs]
    widths = [(im.width / c.ss if im else c.tlen(_plain_math(ln), px)) for im, ln in zip(imgs, lines)]
    total_h = sum(heights)
    maxw = max(widths) if widths else 100
    cx = _fit_x(st["x"], maxw / 2 + px, W)
    pad = px * 0.7
    _panel(c, ctx, [cx - maxw / 2 - pad, st["y"] - total_h / 2 - pad * 0.6, cx + maxw / 2 + pad, st["y"] + total_h / 2 + pad * 0.3], px * 0.4)
    y = st["y"] - total_h / 2
    per = el.get("_line_gap", 1.1)
    for k, (im, ln, h) in enumerate(zip(imgs, lines, heights)):
        u = _ease((st["t"] - k * per) / 0.5) if len(lines) > 1 else 1.0
        if u <= 0:
            break
        cy = y + h / 2
        if im is not None:
            if u < 1:
                im = im.copy()
                im.putalpha(im.getchannel("A").point(lambda v: int(v * u)))
            c.paste_native(im, (cx, cy))
        else:
            c.text((cx, cy), _plain_math(ln), px, rgba(col, 255 * u), anchor="mm")
        if el.get("highlight") and k == len(lines) - 1 and u >= 1:
            bw = (im.width / c.ss if im else widths[k]) + px * 0.6
            c.rrect([cx - bw / 2, cy - h / 2 + px * 0.1, cx + bw / 2, cy + h / 2 - px * 0.15], px * 0.25,
                    outline=ctx["accent"], w=3)
        y += h
    if el.get("label"):
        c.text((cx, st["y"] + total_h / 2 + px * 0.6), el["label"], 0.03 * H, ctx["text"], bold=False, anchor="mm",
               stroke=ctx["stroke"], stroke_fill=ctx["stroke_fill"])


# ====================================================================== graph
SAFE_FUNCS = {n: getattr(np, n) for n in ("sin", "cos", "tan", "exp", "log", "sqrt", "abs", "arcsin", "arccos",
                                          "arctan", "sinh", "cosh", "tanh", "log10", "log2", "floor", "ceil", "sign")}
SAFE_FUNCS.update({"pi": np.pi, "e": np.e, "ln": np.log, "asin": np.arcsin, "acos": np.arccos, "atan": np.arctan})


def safe_expr(expr):
    """Compile a maths expression in x, allowing only numpy maths functions."""
    s = str(expr).replace("^", "**").replace("y=", "").replace("y =", "").replace("f(x)=", "").replace("f(x) =", "").strip()
    tree = ast.parse(s, mode="eval")
    allowed = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Call, ast.Name, ast.Load, ast.Constant, ast.Add, ast.Sub,
               ast.Mult, ast.Div, ast.Pow, ast.Mod, ast.FloorDiv, ast.USub, ast.UAdd)
    for node in ast.walk(tree):
        if not isinstance(node, allowed):
            raise ValueError(f"'{type(node).__name__}' not allowed in graph expression")
        if isinstance(node, ast.Name) and node.id not in SAFE_FUNCS and node.id != "x":
            raise ValueError(f"name '{node.id}' not allowed in graph expression")
        if isinstance(node, ast.Call) and not (isinstance(node.func, ast.Name) and node.func.id in SAFE_FUNCS):
            raise ValueError("only maths functions like sin(x), exp(x), sqrt(x) are allowed")
    code = compile(tree, "<expr>", "eval")

    def f(x):
        with np.errstate(all="ignore"):
            y = eval(code, {"__builtins__": {}}, dict(SAFE_FUNCS, x=x))
        return np.broadcast_to(np.asarray(y, dtype=float), np.shape(x)).copy()
    return f


def _nice_ticks(lo, hi, n=5):
    span = hi - lo
    if span <= 0:
        return [lo]
    raw = span / n
    mag = 10 ** math.floor(math.log10(raw))
    step = min((s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw), default=raw)
    start = math.ceil(lo / step) * step
    ticks, v = [], start
    while v <= hi + 1e-9:
        ticks.append(round(v, 10))
        v += step
    return ticks


def _fmt(v):
    return f"{v:.0f}" if abs(v - round(v)) < 1e-9 else f"{v:.2g}" if abs(v) < 10 else f"{v:.0f}"


def draw_graph(c, el, st, ctx):
    W, H = ctx["W"], ctx["H"]
    gw = W * (0.42 if _side(el) else 0.6) * st["scale"]
    gh = H * 0.46 * st["scale"]
    cx = _fit_x(st["x"], gw / 2 + 50, W)
    x0, y0 = cx - gw / 2, st["y"] - gh / 2
    curves = el["_curves"]
    if not curves:
        return
    xs_all = np.concatenate([cv[0] for cv in curves])
    ys_all = np.concatenate([cv[1] for cv in curves])
    finite = np.isfinite(ys_all)
    if not finite.any():
        return
    xlo, xhi = float(np.min(xs_all)), float(np.max(xs_all))
    ylo, yhi = float(np.percentile(ys_all[finite], 1)), float(np.percentile(ys_all[finite], 99))
    if el.get("y_range"):
        ylo, yhi = el["y_range"]
    if yhi - ylo < 1e-9:
        ylo, yhi = ylo - 1, yhi + 1
    pad = (yhi - ylo) * 0.08
    ylo, yhi = ylo - pad, yhi + pad
    X = lambda v: x0 + (v - xlo) / (xhi - xlo) * gw
    Y = lambda v: y0 + gh - (v - ylo) / (yhi - ylo) * gh
    _panel(c, ctx, [x0 - 60, y0 - 50, x0 + gw + 30, y0 + gh + 55], 16)
    tcol = ctx["text"]
    grid = (255, 255, 255, 30) if tcol[0] > 128 else (0, 0, 0, 30)
    fpx = 0.026 * H
    for tv in _nice_ticks(xlo, xhi):
        c.line([(X(tv), y0), (X(tv), y0 + gh)], grid, 1)
        c.text((X(tv), y0 + gh + fpx * 0.9), _fmt(tv), fpx, tcol, bold=False, anchor="mm")
    for tv in _nice_ticks(ylo, yhi):
        c.line([(x0, Y(tv)), (x0 + gw, Y(tv))], grid, 1)
        c.text((x0 - fpx * 0.5, Y(tv)), _fmt(tv), fpx, tcol, bold=False, anchor="rm")
    ax = Y(0) if ylo < 0 < yhi else y0 + gh
    ay = X(0) if xlo < 0 < xhi else x0
    c.line([(x0, ax), (x0 + gw, ax)], tcol, 2.5)
    c.line([(ay, y0), (ay, y0 + gh)], tcol, 2.5)
    if el.get("x_label"):
        c.text((x0 + gw, ax - fpx * 0.9), el["x_label"], fpx * 1.05, tcol, anchor="rm")
    if el.get("y_label"):
        c.text((ay + fpx * 0.5, y0 - fpx * 0.9), el["y_label"], fpx * 1.05, tcol, anchor="lm")
    if el.get("title"):
        c.text((cx, y0 - 28), el["title"], fpx * 1.2, tcol, anchor="mm")
    r = st["reveal"]
    for k, (xs, ys, label) in enumerate(curves):
        col = rgb(el.get("color"), PALETTE[k % len(PALETTE)]) if k == 0 and el.get("color") else PALETTE[k % len(PALETTE)]
        n = max(2, int(len(xs) * r))
        seg, segs = [], []
        for xv, yv in zip(xs[:n], ys[:n]):
            if np.isfinite(yv) and ylo - (yhi - ylo) <= yv <= yhi + (yhi - ylo):
                seg.append((X(xv), Y(min(yhi, max(ylo, yv)))))
            else:
                if len(seg) > 1:
                    segs.append(seg)
                seg = []
        if len(seg) > 1:
            segs.append(seg)
        for sgm in segs:
            c.line(sgm, col, 4)
        if el["_points_mode"]:
            for xv, yv in zip(xs[:n], ys[:n]):
                c.circle((X(xv), Y(yv)), 5, col)
        if r < 1 and segs:
            c.circle(segs[-1][-1], 7, col)
        if label and r >= 1:
            c.rrect([x0 + gw - 190, y0 + 10 + k * 30, x0 + gw - 170, y0 + 26 + k * 30], 4, fill=col)
            c.text((x0 + gw - 162, y0 + 18 + k * 30), label, fpx, tcol, bold=False, anchor="lm")


# ====================================================================== table
def draw_table(c, el, st, ctx):
    W, H = ctx["W"], ctx["H"]
    cols, rows = el["columns"], el["rows"]
    n = len(cols)
    px = 0.042 * H * st["scale"]
    widths = [max([c.tlen(str(cols[i]), px)] + [c.tlen(str(r[i]), px, False) for r in rows]) + px * 1.6 for i in range(n)]
    tw = sum(widths)
    maxw = W * (0.46 if _side(el) else 0.84)
    if tw > maxw:
        k = maxw / tw
        px *= k
        widths = [w * k for w in widths]
        tw = maxw
    rh = px * 1.9
    th = rh * (len(rows) + 1)
    cx = _fit_x(st["x"], tw / 2, W)
    x0, y0 = cx - tw / 2, st["y"] - th / 2
    acc = ctx["accent"]
    c.rrect([x0 - 4, y0 - 4, x0 + tw + 4, y0 + th + 4], 12, fill=(0, 0, 0, 60))
    c.rrect([x0, y0, x0 + tw, y0 + rh], 10, fill=acc)
    c.rect([x0, y0 + rh * 0.5, x0 + tw, y0 + rh], fill=acc)
    x = x0
    for i, h in enumerate(cols):
        c.text((x + widths[i] / 2, y0 + rh / 2), str(h), px, (255, 255, 255), anchor="mm")
        x += widths[i]
    light = ctx["text"][0] > 128
    per = el.get("_row_gap", 0.45)
    for r, row in enumerate(rows):
        u = _ease((st["t"] - 0.2 - r * per) / 0.35)
        if u <= 0:
            break
        y = y0 + rh * (r + 1)
        bg = ((255, 255, 255, int(28 * u)) if r % 2 else (255, 255, 255, int(14 * u))) if light else \
             ((255, 255, 255, int(235 * u)) if r % 2 else (245, 247, 252, int(235 * u)))
        c.rect([x0, y, x0 + tw, y + rh], fill=bg)
        x = x0
        for i, cell in enumerate(row):
            hl = el.get("highlight_col") == i
            col = rgba(acc if hl else ctx["text"], 255 * u)
            c.text((x + widths[i] / 2 + (1 - u) * 20, y + rh / 2), str(cell), px, col, bold=hl or i == 0, anchor="mm")
            x += widths[i]
    gridc = (255, 255, 255, 40) if light else (0, 0, 0, 40)
    x = x0
    for w in widths[:-1]:
        x += w
        c.line([(x, y0 + rh), (x, y0 + th)], gridc, 1)


# ====================================================================== quiz
def draw_quiz(c, el, st, ctx):
    W, H = ctx["W"], ctx["H"]
    t = st["t"]
    px = 0.042 * H
    qw = W * 0.78
    cx = _fit_x(st["x"], qw / 2, W)
    lines = c.wrap(el["question"], px, qw - px * 2)[:3]
    qh = len(lines) * px * 1.25 + px * 1.2
    top = st["y"] - H * 0.26
    c.rrect([cx - qw / 2, top, cx + qw / 2, top + qh], 16, fill=(255, 255, 255, 235))
    c.rrect([cx - qw / 2 + px * 0.4, top - px * 0.7, cx - qw / 2 + px * 4.2, top + px * 0.45], 12, fill=ctx["accent"])
    c.text((cx - qw / 2 + px * 2.3, top - px * 0.12), "QUIZ", px * 0.62, (255, 255, 255), anchor="mm")
    c.text_block(cx, top + qh / 2 + px * 0.15, "", px, (25, 28, 40), qw, lines=lines)
    opts = el["options"]
    reveal_at = el.get("_reveal_at", 4.0)
    shown = t >= reveal_at
    ow = (qw - px) / 2 if len(opts) > 2 else qw
    oh = px * 2.1
    for k, opt in enumerate(opts):
        u = _ease((t - 0.6 - k * 0.35) / 0.35)
        if u <= 0:
            break
        col_i, row_i = (k % 2, k // 2) if len(opts) > 2 else (0, k)
        ox = cx - qw / 2 + col_i * (ow + px) + (ow / 2 if len(opts) <= 2 else ow / 2)
        if len(opts) <= 2:
            ox = cx
        oy = top + qh + px * 0.9 + row_i * (oh + px * 0.6) + oh / 2
        correct = k == el["answer"]
        if shown and correct:
            fill, tc = (46, 180, 100, 255), (255, 255, 255)
        elif shown:
            fill, tc = (255, 255, 255, 90), (90, 95, 110)
        else:
            fill, tc = (255, 255, 255, int(225 * u)), (25, 28, 40)
        sc = 1 + (0.04 * math.sin((t - reveal_at) * 10) * max(0, 1 - (t - reveal_at)) if shown and correct else 0)
        c.rrect([ox - ow / 2 * sc, oy - oh / 2 * sc, ox + ow / 2 * sc, oy + oh / 2 * sc], 14, fill=fill)
        letter = "ABCD"[k]
        c.circle((ox - ow / 2 + px * 1.1, oy), px * 0.62, ctx["accent"] if not shown or correct else (160, 165, 180))
        c.text((ox - ow / 2 + px * 1.1, oy), letter, px * 0.7, (255, 255, 255), anchor="mm")
        txt = c.wrap(opt, px * 0.85, ow - px * 3)[0]
        c.text((ox - ow / 2 + px * 2.2, oy), txt, px * 0.85, tc, bold=False, anchor="lm")
        if shown and correct:
            c.line([(ox + ow / 2 - px * 1.6, oy), (ox + ow / 2 - px * 1.1, oy + px * 0.45), (ox + ow / 2 - px * 0.4, oy - px * 0.45)],
                   (255, 255, 255), 5)
    if not shown and t > 0.6 + len(opts) * 0.35:  # countdown ring
        frac = (t - 0.6 - len(opts) * 0.35) / max(0.5, reveal_at - 0.6 - len(opts) * 0.35)
        rx, ry, rr = cx + qw / 2 - px * 1.2, top - px * 1.2, px * 0.85
        c.circle((rx, ry), rr, (0, 0, 0, 90))
        c.arc([rx - rr, ry - rr, rx + rr, ry + rr], -90, -90 + 360 * (1 - frac), ctx["accent"], 6)
        c.text((rx, ry), str(max(1, math.ceil((reveal_at - t)))), px * 0.7, (255, 255, 255), anchor="mm")
    if shown and el.get("explanation"):
        u = _ease((t - reveal_at - 0.4) / 0.5)
        if u > 0:
            ey = top + qh + px * 0.9 + ((len(opts) + 1) // 2 if len(opts) > 2 else len(opts)) * (oh + px * 0.6) + px * 0.7
            c.text_block(cx, ey, el["explanation"], px * 0.72, rgba(ctx["text"], 255 * u), qw, bold=False, max_lines=2,
                         stroke=ctx["stroke"], stroke_fill=ctx["stroke_fill"])


# ====================================================================== geometry shapes
def _partial_poly(c, pts, r, col, w):
    """Draw a closed polyline progressively (r = 0..1)."""
    segs = list(zip(pts, pts[1:] + pts[:1]))
    lens = [math.dist(a, b) for a, b in segs]
    total = sum(lens) * r
    for (a, b), L in zip(segs, lens):
        if total <= 0:
            break
        u = min(1, total / L)
        c.cap(a, (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u), col, w)
        total -= L


def draw_shape(c, el, st, ctx):
    W, H = ctx["W"], ctx["H"]
    s = el["size"] * H * 1.45 * st["scale"]
    x, y = _fit_x(st["x"], s * 0.7, W), st["y"]
    col = rgb(el.get("color"), ctx["accent"])
    tcol = ctx["text"]
    fpx = 0.034 * H
    r = st["reveal"]
    kind = el["kind"]
    labels = el.get("labels", {})
    verts = el.get("vertices", [])

    def lab(p, txt, off=(0, 0)):
        c.text((p[0] + off[0], p[1] + off[1]), txt, fpx, tcol, anchor="mm", stroke=ctx["stroke"] or 3,
               stroke_fill=ctx["stroke_fill"] or (0, 0, 0))

    if kind in ("right_triangle", "triangle"):
        if kind == "right_triangle":
            A, B, C = (x - s * 0.55, y + s * 0.38), (x + s * 0.55, y + s * 0.38), (x - s * 0.55, y - s * 0.42)
        else:
            A, B, C = (x - s * 0.6, y + s * 0.38), (x + s * 0.6, y + s * 0.38), (x - s * 0.05, y - s * 0.45)
        pts = [A, B, C]
        if r >= 1:
            c.poly(pts, col + (45,))
        _partial_poly(c, pts, r, col, 5)
        if kind == "right_triangle" and r >= 1:
            q = s * 0.08
            c.line([(A[0], A[1] - q), (A[0] + q, A[1] - q), (A[0] + q, A[1])], tcol, 2.5)
        if r >= 1:
            sides = [("a", (A, C), (-fpx * 1.4, 0)), ("b", (A, B), (0, fpx * 1.1)), ("c", (B, C), (fpx * 1.2, -fpx * 0.6))]
            for key, (p, q2), off in sides:
                if key in labels:
                    mid = ((p[0] + q2[0]) / 2, (p[1] + q2[1]) / 2)
                    lab(mid, labels[key], off)
            for p, v, off in zip(pts, verts, ((-fpx, fpx * 0.6), (fpx, fpx * 0.6), (0, -fpx))):
                lab(p, v, off)
    elif kind == "circle":
        rad = s * 0.42
        n = 72
        pts = [(x + rad * math.cos(2 * math.pi * k / n - math.pi / 2), y + rad * math.sin(2 * math.pi * k / n - math.pi / 2)) for k in range(n)]
        if r >= 1:
            c.circle((x, y), rad, col + (40,))
        _partial_poly(c, pts, r, col, 5)
        if r >= 1:
            c.circle((x, y), 5, tcol)
            c.cap((x, y), (x + rad, y), tcol, 3)
            lab((x + rad / 2, y - fpx * 0.8), labels.get("r", "r"))
            lab((x - fpx * 0.6, y + fpx * 0.7), verts[0] if verts else "O")
    else:  # rectangle / square
        wv = s * (0.62 if kind == "square" else 0.85)
        hv = s * (0.62 if kind == "square" else 0.5)
        pts = [(x - wv / 2, y - hv / 2), (x + wv / 2, y - hv / 2), (x + wv / 2, y + hv / 2), (x - wv / 2, y + hv / 2)]
        if r >= 1:
            c.poly(pts, col + (45,))
        _partial_poly(c, pts, r, col, 5)
        if r >= 1:
            if "l" in labels:
                lab((x, y + hv / 2 + fpx * 0.9), labels["l"])
            if "w" in labels:
                lab((x + wv / 2 + fpx * 1.3, y), labels["w"])
            for p, v, off in zip(pts, verts, ((-fpx, -fpx * 0.6), (fpx, -fpx * 0.6), (fpx, fpx * 0.6), (-fpx, fpx * 0.6))):
                lab(p, v, off)
    if el.get("caption") and r >= 1:
        c.text((x, y + s * 0.62), el["caption"], fpx * 1.05, tcol, anchor="mm", stroke=ctx["stroke"], stroke_fill=ctx["stroke_fill"])


# ====================================================================== circuit
def _sym(c, comp, cpt, u, v, L, col, on, t):
    """Draw one circuit component centred at cpt, oriented along unit vector u (normal v)."""
    P = lambda a, b: (cpt[0] + a * u[0] + b * v[0], cpt[1] + a * u[1] + b * v[1])
    h = L / 2
    w = 4
    if comp == "battery":
        c.line([P(-h, 0), P(-6, 0)], col, w)
        c.line([P(6, 0), P(h, 0)], col, w)
        c.line([P(-6, -L * 0.42), P(-6, L * 0.42)], col, w)
        c.line([P(6, -L * 0.22), P(6, L * 0.22)], col, w + 3)
        c.text(P(-16, -L * 0.42), "+", 18, col, anchor="mm")
    elif comp == "resistor":
        pts = [P(-h, 0), P(-h * 0.6, 0)]
        for k in range(6):
            a = -h * 0.6 + (k + 0.5) * (h * 1.2 / 6)
            pts.append(P(a, L * 0.22 * (1 if k % 2 == 0 else -1)))
        pts += [P(h * 0.6, 0), P(h, 0)]
        c.line(pts, col, w)
    elif comp == "bulb":
        c.line([P(-h, 0), P(-L * 0.3, 0)], col, w)
        c.line([P(L * 0.3, 0), P(h, 0)], col, w)
        if on:
            g = 0.75 + 0.25 * math.sin(t * 6)
            c.circle(cpt, L * 0.62, (255, 220, 80, int(90 * g)))
        c.circle(cpt, L * 0.3, (255, 225, 90) if on else (230, 230, 235), outline=col, w=w)
        d = L * 0.3 * 0.7
        c.line([P(-d, -d), P(d, d)], col, 3)
        c.line([P(-d, d), P(d, -d)], col, 3)
    elif comp == "switch":
        c.line([P(-h, 0), P(-h * 0.5, 0)], col, w)
        c.line([P(h * 0.5, 0), P(h, 0)], col, w)
        c.circle(P(-h * 0.5, 0), 5, col)
        c.circle(P(h * 0.5, 0), 5, col)
        c.line([P(-h * 0.5, 0), P(h * 0.5, 0) if on else P(h * 0.35, -L * 0.4)], col, w)
    elif comp in ("ammeter", "voltmeter", "galvanometer"):
        c.line([P(-h, 0), P(-L * 0.3, 0)], col, w)
        c.line([P(L * 0.3, 0), P(h, 0)], col, w)
        c.circle(cpt, L * 0.3, (250, 250, 250), outline=col, w=w)
        c.text(cpt, {"ammeter": "A", "voltmeter": "V", "galvanometer": "G"}[comp], L * 0.32, (30, 30, 40), anchor="mm")
    elif comp == "capacitor":
        c.line([P(-h, 0), P(-5, 0)], col, w)
        c.line([P(5, 0), P(h, 0)], col, w)
        c.line([P(-5, -L * 0.35), P(-5, L * 0.35)], col, w + 1)
        c.line([P(5, -L * 0.35), P(5, L * 0.35)], col, w + 1)
    elif comp in ("diode", "led"):
        c.line([P(-h, 0), P(-L * 0.2, 0)], col, w)
        c.line([P(L * 0.2, 0), P(h, 0)], col, w)
        c.poly([P(-L * 0.2, -L * 0.25), P(-L * 0.2, L * 0.25), P(L * 0.2, 0)], (255, 80, 80) if comp == "led" and on else col)
        c.line([P(L * 0.2, -L * 0.25), P(L * 0.2, L * 0.25)], col, w)
    elif comp == "inductor":
        c.line([P(-h, 0), P(-h * 0.6, 0)], col, w)
        c.line([P(h * 0.6, 0), P(h, 0)], col, w)
        for k in range(4):
            a = -h * 0.6 + (k + 0.5) * (h * 1.2 / 4)
            pts = [P(a + h * 0.15 * math.cos(math.pi * j / 10), -abs(h * 0.18 * math.sin(math.pi * j / 10))) for j in range(11)]
            c.line(pts, col, w)
    else:
        c.line([P(-h, 0), P(h, 0)], col, w)
        c.rrect([cpt[0] - L * 0.3, cpt[1] - L * 0.2, cpt[0] + L * 0.3, cpt[1] + L * 0.2], 6, fill=(250, 250, 250), outline=col, w=3)


def draw_circuit(c, el, st, ctx):
    W, H = ctx["W"], ctx["H"]
    bw, bh = W * (0.36 if _side(el) else 0.46) * st["scale"], H * 0.42 * st["scale"]
    cx = _fit_x(st["x"], bw / 2 + 40, W)
    x0, y0 = cx - bw / 2, st["y"] - bh / 2
    corners = [(x0, y0), (x0 + bw, y0), (x0 + bw, y0 + bh), (x0, y0 + bh)]
    edges = list(zip(corners, corners[1:] + corners[:1]))
    lens = [math.dist(a, b) for a, b in edges]
    per = sum(lens)
    comps = el["components"]
    labels = el.get("labels", [])
    L = min(H * 0.11, per / (len(comps) * 2.2))
    col = (240, 240, 245) if ctx["text"][0] > 128 else (40, 44, 60)
    on = el.get("closed", True) and st["reveal"] >= 1 and "switch_open" not in el.get("_flags", [])

    def at(sv):
        sv %= per
        for (a, b), ln in zip(edges, lens):
            if sv <= ln:
                u = ((b[0] - a[0]) / ln, (b[1] - a[1]) / ln)
                return (a[0] + u[0] * sv, a[1] + u[1] * sv), u
            sv -= ln
        return corners[0], (1, 0)

    # component positions: battery in the middle of the left edge, others spread along top, right, bottom edges
    edge_start = [0, lens[0], lens[0] + lens[1], lens[0] + lens[1] + lens[2]]
    others = [k for k, cp in enumerate(comps) if k != (comps.index("battery") if "battery" in comps else -1)]
    buckets = {0: [], 1: [], 2: []}
    order = [0, 1, 2] if len(others) != 2 else [0, 1]
    for j, k in enumerate(others):
        buckets[order[j % len(order)]].append(k)
    slots = [0.0] * len(comps)
    for e, ks in buckets.items():
        for j, k in enumerate(ks):
            slots[k] = edge_start[e] + lens[e] * (j + 1) / (len(ks) + 1)
    if "battery" in comps:
        slots[comps.index("battery")] = edge_start[3] + lens[3] / 2
    gaps = [(s - L / 2, s + L / 2) for s in slots]
    r = st["reveal"]
    _panel(c, ctx, [x0 - 70, y0 - 60, x0 + bw + 70, y0 + bh + 60], 16)
    # wires
    steps = 240
    drawn = int(steps * r)
    pts = []
    for k in range(drawn + 1):
        sv = k / steps * per
        inside = any(g0 <= (sv % per) <= g1 or g0 <= (sv % per) + per <= g1 for g0, g1 in gaps)
        if inside:
            if len(pts) > 1:
                c.line(pts, col, 4)
            pts = []
        else:
            pts.append(at(sv)[0])
    if len(pts) > 1:
        c.line(pts, col, 4)
    for cp in corners:
        c.circle(cp, 2, col)
    # components
    for k, (comp, sv) in enumerate(zip(comps, slots)):
        if r < (k + 1) / len(comps) * 0.95:
            continue
        p, u = at(sv)
        v = (-u[1], u[0])
        _sym(c, comp, p, u, v, L, col, on, st["t"])
        if k < len(labels) and labels[k]:
            outward = (p[0] - cx, p[1] - st["y"])
            n = math.hypot(*outward) or 1
            lp = (p[0] + outward[0] / n * L * 0.95, p[1] + outward[1] / n * L * 0.75)
            c.text(lp, labels[k], 0.028 * H, ctx["text"], anchor="mm", stroke=ctx["stroke"] or 2,
                   stroke_fill=ctx["stroke_fill"] or (0, 0, 0))
    # current: dots moving clockwise (conventional current from + terminal)
    if on:
        for k in range(int(per / 46)):
            sv = (k * 46 + st["t"] * 90) % per
            if any(g0 - 4 <= sv <= g1 + 4 or g0 - 4 <= sv + per <= g1 + 4 for g0, g1 in gaps):
                continue
            c.circle(at(sv)[0], 4.5, (255, 214, 60))
        if el.get("show_current", True):  # on the top wire, away from components (and their labels) on that edge
            top = [at(sv)[0][0] for sv in slots if sv <= lens[0]]
            room = lambda x: min([abs(x - t) for t in top] + [bw])
            lx = cx if room(cx) > L * 1.2 else max((x0 + bw * 0.22, x0 + bw * 0.78), key=room)
            c.text((lx, y0 - 30), "current  I  →", 0.026 * H, (255, 214, 60), anchor="mm", stroke=2, stroke_fill=(0, 0, 0))


def prepare(el, dur_left):
    """Pre-compute data that depends on scene timing (called once per scene)."""
    t = el["type"]
    if t == "graph":
        curves = []
        lo, hi = el.get("x_range", [-5, 5])
        xs = np.linspace(lo, hi, 400)
        for cv in el.get("curves", []):
            try:
                if "expr" in cv:
                    ys = safe_expr(cv["expr"])(xs)
                    curves.append((xs, ys, cv.get("label", "")))
                elif "points" in cv:
                    pts = sorted((float(p[0]), float(p[1])) for p in cv["points"])
                    curves.append((np.array([p[0] for p in pts]), np.array([p[1] for p in pts]), cv.get("label", "")))
            except Exception as e:
                print(f"[graph] skipped curve {cv}: {e}")
        el["_curves"] = curves
        el["_points_mode"] = any("points" in cv for cv in el.get("curves", []))
    elif t == "quiz":
        el["_reveal_at"] = max(2.6, min(dur_left - 1.8, dur_left * 0.62))
    elif t == "equation":
        el["_line_gap"] = max(0.5, min(1.6, dur_left * 0.6 / max(1, len(el["lines"]))))
    elif t == "table":
        el["_row_gap"] = max(0.25, min(0.6, dur_left * 0.5 / max(1, len(el["rows"]))))


STUDY_DRAW = {"equation": draw_equation, "graph": draw_graph, "table": draw_table, "quiz": draw_quiz,
              "shape": draw_shape, "circuit": draw_circuit}
CIRCUIT_PARTS = ["battery", "resistor", "bulb", "switch", "ammeter", "voltmeter", "galvanometer", "capacitor", "diode",
                 "led", "inductor"]
SHAPE_KINDS = ["right_triangle", "triangle", "circle", "rectangle", "square"]
