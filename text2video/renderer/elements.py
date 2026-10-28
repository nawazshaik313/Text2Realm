"""Drawable scene elements: title, text, bullets, icon, character, flow, chart, arrow, label, counter, image.

Each draw function receives the canvas, the normalised element dict, its current
animation state `st` (x, y, scale, reveal, t ...) and the scene context `ctx`
(colours, background info, video size).
"""
import math
import os
from PIL import Image
from .canvas import rgb, shade, rgba
from .icons import draw_icon
from .character import draw_character, pose_at

PALETTE = [(52, 120, 246), (46, 170, 90), (244, 140, 40), (230, 57, 70), (140, 82, 220), (20, 170, 160)]


def _ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _fit_x(x, half_w, W, margin=0.03):
    """Keep a wide element fully inside the frame."""
    lo, hi = W * margin + half_w, W * (1 - margin) - half_w
    return x if lo > hi else min(hi, max(lo, x))


def _side(el):
    return not 0.32 < el["pos"][0] < 0.68


def _panel(c, ctx, box, r=18):
    if ctx["panels"]:
        c.rrect(box, r, fill=ctx["panel"])


def _maxw(el, ctx, wide=0.82, narrow=0.42):
    fx = el["pos"][0]
    return ctx["W"] * (wide if 0.32 < fx < 0.68 else narrow)


def draw_title(c, el, st, ctx):
    H = ctx["H"]
    px = H * (0.04 + el["size"] * 0.13) * st["scale"]
    txt = el["text"]
    if st["reveal"] < 1:
        txt = txt[:max(1, int(len(txt) * st["reveal"]))]
    col = rgb(el.get("color"), ctx["text"])
    lines = c.wrap(el["text"], px, ctx["W"] * 0.86)
    shown = c.wrap(txt, px, ctx["W"] * 0.86) if st["reveal"] < 1 else lines
    w, h = c.text_block(st["x"], st["y"], "", px, col, ctx["W"] * 0.86, lines=shown, stroke=ctx["stroke"], stroke_fill=ctx["stroke_fill"])
    full_w = max(c.tlen(l, px) for l in lines)
    bar = full_w * 0.35 * _ease(st["t"] / 0.8)
    yb = st["y"] + len(lines) * px * 1.22 / 2 + px * 0.25
    c.rrect([st["x"] - bar / 2, yb, st["x"] + bar / 2, yb + px * 0.12], px * 0.06, fill=ctx["accent"])


def draw_text(c, el, st, ctx):
    H = ctx["H"]
    px = H * (0.03 + el["size"] * 0.07) * st["scale"]
    maxw = _maxw(el, ctx, 0.74, 0.4)
    lines = c.wrap(el["text"], px, maxw, bold=False)[:6]
    if st["reveal"] < 1:
        total = sum(len(l) for l in lines)
        keep = int(total * st["reveal"])
        out = []
        for l in lines:
            if keep <= 0:
                break
            out.append(l[:keep])
            keep -= len(l)
        lines_draw = out or [""]
    else:
        lines_draw = lines
    w = max(c.tlen(l, px, False) for l in lines)
    h = len(lines) * px * 1.3
    x = _fit_x(st["x"], w / 2 + px * 0.7, ctx["W"])
    _panel(c, ctx, [x - w / 2 - px * 0.7, st["y"] - h / 2 - px * 0.5, x + w / 2 + px * 0.7, st["y"] + h / 2 + px * 0.5], px * 0.5)
    col = rgb(el.get("color"), ctx["text"])
    y = st["y"] - h / 2 + px * 0.65
    for l in lines_draw:
        c.text((x - w / 2, y), l, px, col, bold=False, anchor="lm")
        y += px * 1.3


def draw_bullets(c, el, st, ctx):
    H = ctx["H"]
    px = 0.042 * H * st["scale"]
    maxw = _maxw(el, ctx, 0.66, 0.4)
    items = el["items"]
    wrapped = [c.wrap(it, px, maxw - px * 1.6, bold=False)[:3] for it in items]
    heights = [len(w) * px * 1.25 + px * 0.55 for w in wrapped]
    total = sum(heights)
    w = max(max(c.tlen(l, px, False) for l in wl) for wl in wrapped) + px * 1.6
    st = dict(st, x=_fit_x(st["x"], w / 2 + px * 0.7, ctx["W"]))
    _panel(c, ctx, [st["x"] - w / 2 - px * 0.7, st["y"] - total / 2 - px * 0.5, st["x"] + w / 2 + px * 0.7, st["y"] + total / 2 + px * 0.2], px * 0.5)
    y = st["y"] - total / 2 + px * 0.6
    per = el.get("_item_gap", 0.7)
    col = rgb(el.get("color"), ctx["text"])
    for k, wl in enumerate(wrapped):
        u = _ease((st["t"] - k * per) / 0.45)
        if u <= 0:
            break
        dx = (1 - u) * -40
        a = int(255 * u)
        cx = st["x"] - w / 2 + dx
        c.circle((cx + px * 0.35, y), px * 0.2, rgba(PALETTE[k % len(PALETTE)] if not el.get("color") else col, a))
        yy = y
        for l in wl:
            c.text((cx + px * 1.1, yy), l, px, rgba(col, a), bold=False, anchor="lm")
            yy += px * 1.25
        y += heights[k]


def draw_icon_el(c, el, st, ctx):
    s = el["size"] * ctx["H"] * st["scale"]
    if abs(st.get("rot", 0)) > 0.01:  # rotate only the icon, not its label
        c.push_layer()
        draw_icon(c, el["name"], st["x"], st["y"], s, el.get("color"), st["t"])
        c.pop_layer(1.0, st["rot"], (st["x"], st["y"]))
    else:
        draw_icon(c, el["name"], st["x"], st["y"], s, el.get("color"), st["t"])
    if el.get("label"):
        px = 0.034 * ctx["H"]
        c.text((st["x"], st["y"] + s * 0.55 + px * 0.6), el["label"], px, ctx["text"], anchor="mm",
               stroke=max(ctx["stroke"], 3 if ctx["panels"] else 0), stroke_fill=ctx["stroke_fill"] or (0, 0, 0))


def draw_character_el(c, el, st, ctx):
    s = el["size"] / 0.24 * ctx["H"] / 720 * 1.0 * st["scale"]
    t = st["t"]
    pose = el.get("pose", "stand")
    moving = st.get("moving", False)
    if moving and pose in ("stand", "wave", "point", "think"):
        pdict = pose_at("walk", t)
    else:
        pdict = pose_at(pose, t)
    dr = -1 if el.get("facing", "right") == "left" else 1
    ground = st["y"] + 95 * s
    c.ellipse([st["x"] - 40 * s, ground - 6 * s, st["x"] + 40 * s, ground + 6 * s], fill=(0, 0, 0, 50))
    draw_character(c, st["x"], ground, pdict, dr, s, shirt=el.get("color") or PALETTE[el.get("_idx", 0) % 6],
                   prop=el.get("prop"), t=t, skin=el.get("_skin"))
    if el.get("label"):
        px = 0.032 * ctx["H"]
        c.text((st["x"], ground + px * 1.0), el["label"], px, ctx["text"], anchor="mm",
               stroke=3, stroke_fill=ctx["stroke_fill"] or (0, 0, 0))
    if el.get("say"):
        _speech(c, el["say"], st["x"] + dr * 70 * s, st["y"] - 120 * s, ctx, _ease((t - 0.3) / 0.4))


def _speech(c, txt, x, y, ctx, u):
    if u <= 0:
        return
    px = 0.032 * ctx["H"]
    lines = c.wrap(txt, px, ctx["W"] * 0.26, bold=False)[:3]
    w = max(c.tlen(l, px, False) for l in lines) + px * 1.2
    h = len(lines) * px * 1.25 + px * 0.8
    a = int(240 * u)
    c.rrect([x - w / 2, y - h / 2, x + w / 2, y + h / 2], px * 0.6, fill=(255, 255, 255, a))
    c.poly([(x - w * 0.2, y + h / 2 - 2), (x - w * 0.35, y + h / 2 + px * 0.8), (x - w * 0.05, y + h / 2 - 2)], (255, 255, 255, a))
    c.text_block(x, y, "", px, (30, 30, 40, a), w, bold=False, lines=lines, lh=1.25)


def draw_flow(c, el, st, ctx):
    W, H = ctx["W"], ctx["H"]
    steps = el["steps"]
    n = len(steps)
    total_w = W * 0.86 * st["scale"]
    gap = W * 0.045
    bw = min(W * 0.21, (total_w - gap * (n - 1)) / n)
    bh = H * 0.17 * st["scale"]
    x0 = _fit_x(st["x"], (bw * n + gap * (n - 1)) / 2, W) - (bw * n + gap * (n - 1)) / 2
    px = 0.03 * H * st["scale"]
    r = st["reveal"] * n
    for k, txt in enumerate(steps):
        u = _ease(r - k)
        if u <= 0:
            break
        bx = x0 + k * (bw + gap)
        col = rgb(el.get("color"), PALETTE[k % len(PALETTE)]) if not el.get("color") else rgb(el["color"])
        sc = 0.6 + 0.4 * u
        cx, cy = bx + bw / 2, st["y"]
        c.rrect([cx - bw / 2 * sc, cy - bh / 2 * sc, cx + bw / 2 * sc, cy + bh / 2 * sc], 14, fill=rgba(col, 255 * u))
        if u > 0.6:
            c.text_block(cx, cy, txt, px, (255, 255, 255, int(255 * (u - 0.6) / 0.4)), bw * 0.86, max_lines=3)
        if k < n - 1:
            au = _ease((r - k - 0.7) / 0.5)
            if au > 0:
                ax0, ax1 = bx + bw + 6, bx + bw + 6 + (gap - 12) * au
                c.line([(ax0, cy), (ax1, cy)], ctx["text"], 4)
                if au > 0.8:
                    c.poly([(ax1 + 4, cy), (ax1 - 8, cy - 8), (ax1 - 8, cy + 8)], ctx["text"])


def draw_chart(c, el, st, ctx):
    W, H = ctx["W"], ctx["H"]
    vals, labels = el["values"], el["labels"]
    n = len(vals)
    cw, ch = W * (0.4 if _side(el) else 0.56) * st["scale"], H * 0.4 * st["scale"]
    cx = _fit_x(st["x"], cw / 2 + 30, W)
    x0, y1 = cx - cw / 2, st["y"] + ch / 2
    _panel(c, ctx, [x0 - 30, y1 - ch - 60, x0 + cw + 30, y1 + 60], 18)
    vmax = max(max(vals), 1e-9)
    bw = cw / n * 0.62
    px = 0.03 * H
    if el.get("title"):
        c.text((cx, y1 - ch - 30), el["title"], px * 1.1, ctx["text"], anchor="mm")
    c.line([(x0, y1), (x0 + cw, y1)], ctx["text"], 3)
    for k, (v, lab) in enumerate(zip(vals, labels)):
        u = _ease(st["reveal"] * 1.3 - k * 0.3 / max(1, n - 1))
        bx = x0 + (k + 0.5) * cw / n
        h = (v / vmax) * ch * 0.92 * u
        col = PALETTE[k % len(PALETTE)] if not el.get("color") else rgb(el["color"])
        c.rrect([bx - bw / 2, y1 - h, bx + bw / 2, y1], 6, fill=col)
        c.text((bx, y1 + px * 0.9), str(lab)[:14], px * 0.85, ctx["text"], bold=False, anchor="mm")
        if u > 0.05:
            shown = v * u
            txt = f"{shown:,.0f}" if abs(v) >= 10 or float(v).is_integer() else f"{shown:.1f}"
            c.text((bx, y1 - h - px * 0.7), txt + el.get("unit", ""), px * 0.9, ctx["text"], anchor="mm")


def draw_arrow(c, el, st, ctx):
    W, H = ctx["W"], ctx["H"]
    (fx, fy), (tx, ty) = el["from"], el["to"]
    a = (fx * W, fy * H)
    b = (tx * W, ty * H)
    u = st["reveal"]
    e = (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)
    col = rgb(el.get("color"), ctx["accent"])
    th = 0.011 * H
    c.cap(a, e, col, th)
    if u > 0.9:
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        hl = th * 3.2
        c.poly([(e[0] + math.cos(ang) * hl * 0.4, e[1] + math.sin(ang) * hl * 0.4),
                (e[0] - math.cos(ang - 0.5) * hl, e[1] - math.sin(ang - 0.5) * hl),
                (e[0] - math.cos(ang + 0.5) * hl, e[1] - math.sin(ang + 0.5) * hl)], col)
    if el.get("text") and u > 0.5:
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - 0.04 * H
        halo = ctx["stroke_fill"] or ((255, 255, 255) if sum(ctx["text"]) < 384 else (0, 0, 0))  # outline opposite to the ink
        c.text((mx, my), el["text"], 0.032 * H, ctx["text"], anchor="mm", stroke=3, stroke_fill=halo)


def draw_label(c, el, st, ctx):
    px = 0.036 * ctx["H"] * st["scale"]
    w = c.tlen(el["text"], px) + px * 1.4
    col = rgb(el.get("color"), ctx["accent"])
    x = _fit_x(st["x"], w / 2, ctx["W"])
    c.rrect([x - w / 2, st["y"] - px * 0.9, x + w / 2, st["y"] + px * 0.9], px * 0.9, fill=col)
    c.text((x, st["y"]), el["text"], px, (255, 255, 255), anchor="mm")


def draw_counter(c, el, st, ctx):
    H = ctx["H"]
    px = 0.12 * H * st["scale"]
    v = el["value"] * _ease(st["reveal"])
    is_int = float(el["value"]).is_integer()
    num = f"{v:,.0f}" if is_int else f"{v:,.1f}"
    txt = f"{el.get('prefix', '')}{num}{el.get('suffix', '')}"
    col = rgb(el.get("color"), ctx["accent"])
    full = f"{el.get('prefix', '')}{el['value']:,.0f}{el.get('suffix', '')}" if is_int else txt
    maxw = ctx["W"] * (0.3 if not 0.32 < el["pos"][0] < 0.68 else 0.6)
    if c.tlen(full, px) > maxw:  # keep big numbers inside their half of the screen
        px *= maxw / c.tlen(full, px)
    c.text((st["x"], st["y"]), txt, px, col, anchor="mm", stroke=ctx["stroke"], stroke_fill=ctx["stroke_fill"])
    if el.get("label"):
        c.text((st["x"], st["y"] + px * 0.85), el["label"], 0.04 * H, ctx["text"], bold=False, anchor="mm",
               stroke=ctx["stroke"], stroke_fill=ctx["stroke_fill"])


KEYWORDS = {"def", "return", "if", "else", "elif", "for", "while", "in", "import", "from", "class", "function", "const",
            "let", "var", "int", "float", "void", "public", "private", "static", "new", "True", "False", "None", "null",
            "true", "false", "print", "async", "await", "try", "except", "catch", "SELECT", "FROM", "WHERE", "JOIN",
            "INSERT", "UPDATE", "and", "or", "not", "lambda", "with", "as", "struct", "include", "using", "namespace"}


def _code_tokens(line):
    """Very small syntax colouring: comments, strings, numbers, keywords."""
    import re
    for m in re.finditer(r"(#.*|//.*|--.*)|(\"[^\"]*\"|'[^']*')|(\b\d+(?:\.\d+)?\b)|(\w+)|(\s+)|(.)", line):
        com, st, num, word, ws, other = m.groups()
        if com:
            yield com, (120, 135, 160)
        elif st:
            yield st, (150, 220, 120)
        elif num:
            yield num, (250, 180, 90)
        elif word:
            yield word, (200, 140, 255) if word in KEYWORDS else (225, 230, 240)
        else:
            yield (ws or other), (225, 230, 240)


def draw_code(c, el, st, ctx):
    W, H = ctx["W"], ctx["H"]
    lines = el["code"].split("\n")[:14]
    px = min(0.034 * H, 0.55 * H / max(6, len(lines)) / 1.35) * st["scale"]
    longest = max(len(l) for l in lines) or 1
    cw = c.tlen("M", px, "mono")
    pad = px * 3.4  # line numbers + margins
    bw = min(W * 0.6, max(W * 0.3, cw * longest + pad))
    if cw * longest + pad > bw:  # shrink font to fit the box
        px *= (bw - pad) / (cw * longest + 1e-6) * 0.98
        cw = c.tlen("M", px, "mono")
    bh = len(lines) * px * 1.35 + px * 2.6
    x0, y0 = _fit_x(st["x"], bw / 2, W) - bw / 2, st["y"] - bh / 2
    c.rrect([x0 + 6, y0 + 8, x0 + bw + 6, y0 + bh + 8], 14, fill=(0, 0, 0, 70))
    c.rrect([x0, y0, x0 + bw, y0 + bh], 14, fill=(24, 28, 40))
    c.rrect([x0, y0, x0 + bw, y0 + px * 1.5], 14, fill=(38, 43, 58))
    c.rect([x0, y0 + px * 1.0, x0 + bw, y0 + px * 1.5], fill=(38, 43, 58))
    for k, col in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        c.circle((x0 + px * (0.9 + k * 0.8), y0 + px * 0.75), px * 0.25, col)
    if el.get("language"):
        c.text((x0 + bw - px * 0.6, y0 + px * 0.75), el["language"], px * 0.7, (150, 160, 180), bold=False, anchor="rm")
    total = sum(len(l) for l in lines) or 1
    budget = int(total * st["reveal"])
    y = y0 + px * 2.3
    for i, line in enumerate(lines):
        if budget <= 0 and st["reveal"] < 1:
            break
        show = line if st["reveal"] >= 1 else line[:budget]
        budget -= len(line)
        c.text((x0 + px * 0.6, y), f"{i + 1:>2}", px * 0.8, (90, 100, 125), "mono", anchor="lm")
        x = x0 + px * 2.6
        for tok, col in _code_tokens(show):
            c.text((x, y), tok, px, col, "mono", anchor="lm")
            x += c.tlen(tok, px, "mono")
        if st["reveal"] < 1 and budget <= 0 and int(st["t"] * 3) % 2 == 0:
            c.rect([x + 2, y - px * 0.55, x + px * 0.5, y + px * 0.55], fill=(230, 230, 240))
        y += px * 1.35


def draw_network(c, el, st, ctx):
    """Neural network diagram. mode: forward (blue pulses ->), backward (red gradients <-), both, static."""
    W, H = ctx["W"], ctx["H"]
    layers = el["layers"]
    L = len(layers)
    bw, bh = W * (0.38 if _side(el) else 0.56) * st["scale"], H * 0.46 * st["scale"]
    x0, y0 = _fit_x(st["x"], bw / 2 + 20, W) - bw / 2, st["y"] - bh / 2
    r = min(H * 0.032, bh / (max(layers) * 2.6)) * st["scale"]
    pos = []
    for i, n in enumerate(layers):
        x = x0 + bw * (i / max(1, L - 1))
        ys = [st["y"] + (k - (n - 1) / 2) * (bh / max(layers)) for k in range(n)]
        pos.append([(x, y) for y in ys])
    t = st["t"]
    mode = el.get("mode", "forward")
    if mode == "both":
        mode = "forward" if (t % 6.0) < 3.0 else "backward"
    reveal = st["reveal"] * L
    fwd_col, bwd_col = (90, 170, 255), (255, 90, 90)
    base_edge = (255, 255, 255, 55) if ctx["text"][0] > 128 else (40, 50, 80, 60)
    # edges
    for i in range(L - 1):
        if reveal < i + 1.2:
            break
        for a in pos[i]:
            for b in pos[i + 1]:
                c.line([a, b], base_edge, 1.6)
    # pulses
    if st["reveal"] >= 1 and mode in ("forward", "backward"):
        period = 0.9
        for i in range(L - 1):
            src, dst = (i, i + 1) if mode == "forward" else (L - 1 - i, L - 2 - i)
            ph = ((t * 1.2) - i * period) % (period * (L - 1) + 0.6)
            u = ph / period
            if 0 <= u <= 1:
                col = fwd_col if mode == "forward" else bwd_col
                for a in pos[src]:
                    for b in pos[dst]:
                        c.line([a, b], col + (int(110 * (1 - abs(u - 0.5) * 2) + 30),), 2.6 if mode == "backward" else 2.0)
                        px, py = a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u
                        c.circle((px, py), r * 0.22, col)
    # nodes
    for i, layer in enumerate(pos):
        u = _ease(reveal - i)
        if u <= 0:
            break
        col = PALETTE[0] if i == 0 else PALETTE[2] if i == L - 1 else PALETTE[4]
        if el.get("color"):
            col = rgb(el["color"])
        for (x, y) in layer:
            c.circle((x, y), r * 1.35 * u, col + (50,))
            c.circle((x, y), r * u, col)
            c.circle((x - r * 0.3, y - r * 0.3), r * 0.25 * u, (255, 255, 255, 90))
        labels = el.get("labels") or []
        if i < len(labels) and u > 0.5:
            c.text((layer[0][0], st["y"] + bh / 2 + r * 2.2), labels[i], 0.03 * H, ctx["text"], anchor="mm",
                   stroke=ctx["stroke"], stroke_fill=ctx["stroke_fill"])
    if st["reveal"] >= 1 and el.get("mode") in ("forward", "backward", "both"):
        txt = "forward pass  →" if mode == "forward" else "←  gradients (backward pass)"
        col = fwd_col if mode == "forward" else bwd_col
        c.text((x0 + bw / 2, y0 - r * 2.2), txt, 0.03 * H, col, anchor="mm", stroke=2, stroke_fill=(0, 0, 0))


_IMG_CACHE = {}


def draw_image(c, el, st, ctx):
    path = el["path"]
    if path not in _IMG_CACHE:
        try:
            _IMG_CACHE[path] = Image.open(path).convert("RGBA") if os.path.exists(path) else None
        except Exception:
            _IMG_CACHE[path] = None
    im = _IMG_CACHE[path]
    s = el["size"] * ctx["H"] * 1.6 * st["scale"]
    if im is None:
        draw_icon(c, "document", st["x"], st["y"], s * 0.6)
        return
    bw, bh = s * 1.6, s
    k = min(bw / im.width, bh / im.height)
    w, h = im.width * k, im.height * k
    x = _fit_x(st["x"], w / 2 + 14, ctx["W"])
    c.rrect([x - w / 2 - 12 + 6, st["y"] - h / 2 - 12 + 8, x + w / 2 + 12 + 6, st["y"] + h / 2 + 12 + 8], 16, fill=(0, 0, 0, 70))
    c.rrect([x - w / 2 - 12, st["y"] - h / 2 - 12, x + w / 2 + 12, st["y"] + h / 2 + 12], 16, fill=(255, 255, 255))
    c.paste_image(im, [x - w / 2, st["y"] - h / 2, x + w / 2, st["y"] + h / 2])
    if el.get("caption"):
        c.text((x, st["y"] + h / 2 + 34), el["caption"], 0.028 * ctx["H"], ctx["text"], bold=False, anchor="mm",
               stroke=ctx["stroke"], stroke_fill=ctx["stroke_fill"])


from .study import STUDY_DRAW  # noqa: E402
from .anatomy import draw_anatomy  # noqa: E402

DRAW = {
    "title": draw_title, "text": draw_text, "bullets": draw_bullets, "icon": draw_icon_el,
    "character": draw_character_el, "flow": draw_flow, "chart": draw_chart, "arrow": draw_arrow,
    "label": draw_label, "counter": draw_counter, "image": draw_image, "code": draw_code, "network": draw_network,
    "anatomy": draw_anatomy, **STUDY_DRAW,
}
