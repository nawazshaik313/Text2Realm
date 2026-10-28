"""Procedural scene backgrounds.

`build()` draws the static part once per scene (cached); `overlay()` adds the
animated details (drifting clouds, twinkling stars, waves, bubbles) every frame.
"""
import math
import random
from PIL import Image
from .canvas import Canvas, mix, shade

BACKGROUNDS = ["plain", "abstract", "sky", "sunset", "night", "space", "ocean", "underwater", "grass",
               "forest", "city", "classroom", "lab", "desert", "mountains", "stadium"]

# Which text colour reads best on each background ("light" = white text).
TEXT_MODE = {"sky": "dark", "grass": "dark", "lab": "dark", "desert": "dark", "mountains": "dark",
             "ocean": "dark"}


def text_mode(name, theme):
    if name in ("plain", "abstract"):
        return "dark" if theme == "light" else "light"
    return TEXT_MODE.get(name, "light")


def busy(name):
    """Backgrounds with lots of detail get panels behind text for readability."""
    return name not in ("plain", "abstract", "classroom", "space")


def _gradient(W, H, top, bot):
    col = Image.new("RGB", (1, H))
    col.putdata([mix(top, bot, y / max(1, H - 1)) for y in range(H)])
    return col.resize((W, H), Image.NEAREST)


def _hills(c, y, amp, col, seed, n=3):
    W, H = c.W, c.H
    rnd = random.Random(seed)
    ph = [rnd.uniform(0, 6) for _ in range(n)]
    pts = [(0, H)]
    for i in range(0, W + 20, 20):
        v = sum(math.sin(i / W * (k + 1) * 3.1 + ph[k]) / (k + 1) for k in range(n))
        pts.append((i, y - v * amp))
    pts.append((W, H))
    c.poly(pts, col)


def _stars(c, seed, n, ymax):
    rnd = random.Random(seed)
    return [(rnd.uniform(0, c.W), rnd.uniform(0, ymax), rnd.uniform(0.6, 2.2), rnd.uniform(0, 6)) for _ in range(n)]


def build(name, W, H, ss, theme="dark"):
    c = Canvas(W, H, ss)
    dark = theme != "light"
    if name == "plain":
        top, bot = ((18, 22, 44), (44, 30, 76)) if dark else ((246, 248, 253), (220, 228, 246))
    elif name == "abstract":
        top, bot = ((22, 20, 48), (12, 40, 70)) if dark else ((252, 244, 236), (230, 236, 252))
    elif name in ("sky", "grass", "mountains"):
        top, bot = (96, 170, 245), (205, 232, 255)
    elif name == "sunset":
        top, bot = (70, 40, 110), (255, 150, 90)
    elif name in ("night", "stadium"):
        top, bot = (8, 12, 36), (34, 44, 96)
    elif name == "space":
        top, bot = (4, 4, 14), (18, 14, 44)
    elif name == "ocean":
        top, bot = (110, 180, 245), (210, 235, 255)
    elif name == "underwater":
        top, bot = (30, 140, 200), (6, 40, 90)
    elif name == "forest":
        top, bot = (150, 200, 230), (225, 240, 230)
    elif name == "city":
        top, bot = (30, 30, 70), (230, 120, 110)
    elif name == "classroom":
        top, bot = (215, 200, 170), (190, 172, 140)
    elif name == "lab":
        top, bot = (230, 240, 246), (205, 220, 232)
    elif name == "desert":
        top, bot = (120, 190, 245), (250, 225, 180)
    else:
        top, bot = (18, 22, 44), (44, 30, 76)
    c.begin(_gradient(W * ss, H * ss, top, bot))
    rnd = random.Random(sum(map(ord, name)))

    if name == "plain":
        a = 30 if dark else 60
        c.circle((W * 0.88, H * 0.12), H * 0.35, (255, 255, 255, a // 3) if dark else (180, 200, 255, a))
        c.circle((W * 0.06, H * 0.95), H * 0.3, (255, 255, 255, a // 4) if dark else (255, 210, 190, a))
    elif name == "abstract":
        cols = [(110, 80, 240), (40, 190, 200), (240, 90, 160), (250, 190, 60)]
        for i in range(7):
            col = cols[i % 4]
            c.circle((rnd.uniform(0, W), rnd.uniform(0, H)), rnd.uniform(H * 0.12, H * 0.35), col + (40 if dark else 55,))
    elif name in ("sky", "grass"):
        c.circle((W * 0.9, H * 0.05), H * 0.22, (255, 250, 220, 45))
        _hills(c, H * 0.8, H * 0.04, (140, 200, 120), 2)
        if name == "grass":
            c.rect([0, H * 0.72, W, H], fill=(96, 170, 80))
            for i in range(0, W, 160):
                c.rect([i, H * 0.72, i + 80, H], fill=(104, 178, 88))
        else:
            _hills(c, H * 0.88, H * 0.03, (106, 176, 92), 5)
    elif name == "sunset":
        c.circle((W * 0.5, H * 0.66), H * 0.2, (255, 220, 140))
        _hills(c, H * 0.72, H * 0.05, (90, 50, 90), 3)
        c.rect([0, H * 0.8, W, H], fill=(60, 40, 90))
    elif name in ("night", "space"):
        if name == "night":
            c.circle((W * 0.84, H * 0.18), H * 0.07, (245, 240, 210))
            c.circle((W * 0.835, H * 0.17), H * 0.012, (215, 210, 180))
            _hills(c, H * 0.86, H * 0.04, (16, 20, 44), 9)
        else:
            for i in range(5):
                col = rnd.choice([(120, 60, 200), (40, 90, 200), (200, 60, 140)])
                c.circle((rnd.uniform(0, W), rnd.uniform(0, H)), rnd.uniform(H * 0.15, H * 0.4), col + (22,))
    elif name == "ocean":
        c.rect([0, H * 0.58, W, H], fill=(40, 110, 190))
        c.rect([0, H * 0.58, W, H * 0.6], fill=(80, 150, 220))
    elif name == "underwater":
        for i in range(6):
            x = W * (0.1 + i * 0.17)
            c.poly([(x - 30, 0), (x + 30, 0), (x + 140, H), (x - 40, H)], (255, 255, 255, 14))
        c.poly([(0, H * 0.88)] + [(x, H * 0.86 + math.sin(x / 90) * 8) for x in range(0, W + 40, 40)] + [(W, H), (0, H)],
               (220, 200, 140))
        for i in range(8):
            x = rnd.uniform(0, W)
            c.line([(x, H * 0.9), (x + rnd.uniform(-20, 20), H * rnd.uniform(0.65, 0.78))], (40, 140, 80), 6)
    elif name == "forest":
        for layer, col in enumerate([(120, 170, 130), (70, 130, 90), (40, 100, 60)]):
            r2 = random.Random(layer * 7)
            base = H * (0.62 + layer * 0.08)
            for i in range(14):
                x = r2.uniform(-40, W + 40)
                h = H * r2.uniform(0.18, 0.3)
                c.poly([(x, base - h), (x - h * 0.32, base + 10), (x + h * 0.32, base + 10)], col)
            c.rect([0, base, W, H], fill=col)
    elif name == "city":
        c.circle((W * 0.5, H * 0.62), H * 0.12, (255, 190, 140))
        x = 0
        r2 = random.Random(4)
        while x < W:
            bw = r2.uniform(60, 130)
            bh = H * r2.uniform(0.25, 0.55)
            c.rect([x, H * 0.8 - bh, x + bw, H * 0.8], fill=(24, 22, 48))
            for wy in range(int(H * 0.8 - bh + 14), int(H * 0.8 - 14), 22):
                for wx in range(int(x + 10), int(x + bw - 12), 18):
                    if r2.random() < 0.45:
                        c.rect([wx, wy, wx + 8, wy + 10], fill=(255, 214, 120))
            x += bw + r2.uniform(4, 16)
        c.rect([0, H * 0.8, W, H], fill=(40, 40, 52))
        for i in range(0, W, 90):
            c.rect([i, H * 0.89, i + 45, H * 0.9], fill=(230, 230, 230))
    elif name == "classroom":
        c.rect([0, H * 0.86, W, H], fill=(140, 100, 70))
        c.rrect([W * 0.05, H * 0.05, W * 0.95, H * 0.83], 10, fill=(120, 80, 50))
        c.rrect([W * 0.065, H * 0.075, W * 0.935, H * 0.805], 6, fill=(36, 70, 52))
        c.rect([W * 0.3, H * 0.805, W * 0.7, H * 0.825], fill=(150, 110, 75))
        for i in range(6):
            c.circle((rnd.uniform(W * 0.1, W * 0.9), rnd.uniform(H * 0.1, H * 0.78)), rnd.uniform(30, 80), (255, 255, 255, 6))
    elif name == "lab":
        c.rect([0, H * 0.78, W, H], fill=(150, 160, 175))
        c.rect([0, H * 0.76, W, H * 0.79], fill=(110, 120, 135))
        c.rect([W * 0.05, H * 0.2, W * 0.95, H * 0.22], fill=(190, 200, 212))
        for i in range(8):
            x = W * (0.08 + i * 0.11)
            col = [(120, 200, 230), (240, 140, 160), (150, 220, 140)][i % 3]
            c.rrect([x, H * 0.12, x + 26, H * 0.2], 6, fill=col + (110,))
    elif name == "desert":
        c.circle((W * 0.85, H * 0.08), H * 0.2, (255, 250, 220, 50))
        _hills(c, H * 0.72, H * 0.05, (236, 196, 130), 6)
        _hills(c, H * 0.84, H * 0.04, (222, 176, 110), 8)
    elif name == "mountains":
        for k, col in enumerate([(150, 170, 200), (110, 130, 170)]):
            r2 = random.Random(k + 3)
            for i in range(6):
                x = r2.uniform(-100, W + 100)
                h = H * r2.uniform(0.28, 0.45)
                base = H * (0.78 + k * 0.04)
                c.poly([(x, base - h), (x - h * 0.9, base), (x + h * 0.9, base)], col)
                c.poly([(x, base - h), (x - h * 0.2, base - h * 0.78), (x + h * 0.2, base - h * 0.78)], (245, 248, 255))
        c.rect([0, H * 0.8, W, H], fill=(110, 170, 100))
    elif name == "stadium":
        c.rect([0, H * 0.3, W, H * 0.6], fill=(26, 26, 46))
        r2 = random.Random(11)
        for row in range(9):
            for i in range(int(W / 19) + 1):
                col = r2.choice([(220, 60, 60), (60, 120, 220), (240, 200, 60), (60, 180, 100), (240, 240, 240)])
                c.circle((i * 19 + (row % 2) * 9 + 6, H * 0.32 + row * 20), 7, shade(col, 0.8))
        c.rect([0, H * 0.6, W, H], fill=(44, 128, 58))
        for i in range(0, W, 160):
            c.rect([i, H * 0.6, i + 80, H], fill=(50, 140, 64))
    return c.img


_OVERLAY_CACHE = {}


def overlay(c, name, t):
    W, H = c.W, c.H
    key = (name, W, H)
    if name in ("night", "space", "stadium"):
        if key not in _OVERLAY_CACHE:
            _OVERLAY_CACHE[key] = _stars(c, 3, 160 if name == "space" else 90, H * (1.0 if name == "space" else 0.55))
        for x, y, r, ph in _OVERLAY_CACHE[key]:
            a = int(140 + 110 * math.sin(t * 2.4 + ph))
            c.circle((x, y), r, (255, 255, 255, a))
    elif name in ("sky", "grass", "mountains", "desert", "ocean", "forest"):
        for i in range(3):
            x = (t * (12 + i * 6) + i * 470) % (W + 300) - 150
            y = H * (0.12 + i * 0.07)
            for dx, dy, r in ((0, 0, 34), (34, -12, 40), (72, 0, 32), (36, 8, 34)):
                c.circle((x + dx, y + dy), r, (255, 255, 255, 215))
        if name == "ocean":
            for k in range(7):
                y = H * (0.63 + k * 0.055)
                pts = [(x, y + math.sin(x / 60 + t * 2 + k) * 4) for x in range(0, W + 40, 40)]
                c.line(pts, (150, 200, 245, 120), 3)
    elif name == "underwater":
        for i in range(18):
            x = (i * 131) % W + math.sin(t * 2 + i) * 10
            y = H - ((t * 60 + i * 97) % (H * 1.1))
            c.circle((x, y), 4 + i % 4, None, outline=(220, 240, 255, 160), w=2)
