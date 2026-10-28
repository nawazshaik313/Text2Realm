"""Library of procedurally drawn icons.

Every icon is a function f(canvas, x, y, s, col, t) that draws centred on (x, y)
inside a box roughly s pixels tall. `col` overrides the main colour (or None),
`t` is time in seconds for small idle animations.
Unknown names fall back to a labelled badge, so the renderer never crashes on
whatever the LLM invents.
"""
import difflib
import math
from .canvas import rgb, shade

ICONS = {}


def icon(*names):
    def deco(f):
        for n in names:
            ICONS[n] = f
        return f
    return deco


def _pc(col, default):
    return rgb(col, default) if col else default


def _rot(pts, cx, cy, ang):
    a = math.radians(ang)
    ca, sa = math.cos(a), math.sin(a)
    return [(cx + (px - cx) * ca - (py - cy) * sa, cy + (px - cx) * sa + (py - cy) * ca) for px, py in pts]


def _ring(cx, cy, rx, ry, ang=0, n=48):
    return _rot([(cx + rx * math.cos(2 * math.pi * k / n), cy + ry * math.sin(2 * math.pi * k / n)) for k in range(n + 1)], cx, cy, ang)


# ------------------------------------------------------------------ nature & weather
@icon("sun")
def sun(c, x, y, s, col, t):
    r = s * 0.27
    k = _pc(col, (255, 200, 40))
    c.circle((x, y), r * 1.9, k + (40,))
    for i in range(12):
        a = math.radians(i * 30 + t * 20)
        c.cap((x + math.cos(a) * r * 1.3, y + math.sin(a) * r * 1.3), (x + math.cos(a) * r * 1.75, y + math.sin(a) * r * 1.75), k, s * 0.045)
    c.circle((x, y), r, k)
    c.circle((x - r * 0.3, y - r * 0.3), r * 0.35, (255, 240, 170, 160))


@icon("moon")
def moon(c, x, y, s, col, t):
    r = s * 0.4
    c.circle((x, y), r * 1.3, (255, 250, 220, 30))
    c.circle((x, y), r, _pc(col, (240, 236, 205)))
    for dx, dy, rr in ((-0.3, -0.2, 0.18), (0.25, 0.1, 0.13), (-0.05, 0.4, 0.1), (0.35, -0.35, 0.08)):
        c.circle((x + dx * r, y + dy * r), rr * r, (210, 205, 175))


@icon("star")
def star(c, x, y, s, col, t):
    r = s * 0.45
    pts = []
    for i in range(10):
        rr = r if i % 2 == 0 else r * 0.42
        a = math.radians(-90 + i * 36)
        pts.append((x + math.cos(a) * rr, y + math.sin(a) * rr))
    c.poly(pts, _pc(col, (255, 205, 40)))


def _cloud_shape(c, x, y, s, col):
    k = _pc(col, (245, 248, 255))
    for dx, dy, r in ((-0.22, 0.05, 0.2), (0.0, -0.1, 0.27), (0.24, 0.02, 0.21), (0.08, 0.1, 0.2)):
        c.circle((x + dx * s, y + dy * s), r * s, k)
    c.rrect([x - 0.4 * s, y + 0.02 * s, x + 0.43 * s, y + 0.25 * s], 0.12 * s, fill=k)


@icon("cloud")
def cloud(c, x, y, s, col, t):
    _cloud_shape(c, x, y, s, col)


@icon("cloud_rain")
def cloud_rain(c, x, y, s, col, t):
    for i in range(5):
        ph = (t * 1.6 + i * 0.37) % 1
        dx = x + (i - 2) * s * 0.16
        dy = y + s * 0.2 + ph * s * 0.35
        c.cap((dx, dy), (dx - s * 0.03, dy + s * 0.08), (90, 160, 240, int(255 * (1 - ph))), s * 0.035)
    _cloud_shape(c, x, y - s * 0.12, s, col or (200, 210, 225))


@icon("lightning")
def lightning(c, x, y, s, col, t):
    _cloud_shape(c, x, y - s * 0.15, s, (150, 160, 180))
    k = (255, 220, 40) if int(t * 3) % 3 else (255, 250, 200)
    c.poly([(x + 0.02 * s, y + 0.05 * s), (x - 0.12 * s, y + 0.28 * s), (x, y + 0.27 * s), (x - 0.08 * s, y + 0.48 * s),
            (x + 0.14 * s, y + 0.2 * s), (x + 0.02 * s, y + 0.21 * s), (x + 0.1 * s, y + 0.05 * s)], _pc(col, k))


@icon("snowflake")
def snowflake(c, x, y, s, col, t):
    k = _pc(col, (180, 220, 255))
    r = s * 0.42
    for i in range(6):
        a = math.radians(i * 60 + t * 10)
        ex, ey = x + math.cos(a) * r, y + math.sin(a) * r
        c.cap((x, y), (ex, ey), k, s * 0.05)
        for f in (0.55, 0.8):
            mx, my = x + math.cos(a) * r * f, y + math.sin(a) * r * f
            for side in (-1, 1):
                b = a + side * math.radians(40)
                c.cap((mx, my), (mx + math.cos(b) * r * 0.22, my + math.sin(b) * r * 0.22), k, s * 0.04)


@icon("water_drop")
def water_drop(c, x, y, s, col, t):
    k = _pc(col, (60, 150, 240))
    r = s * 0.3
    c.poly([(x, y - s * 0.45), (x - r * 0.95, y + 0.02 * s), (x + r * 0.95, y + 0.02 * s)], k)
    c.circle((x, y + s * 0.12), r, k)
    c.circle((x - r * 0.35, y + s * 0.05), r * 0.22, (255, 255, 255, 150))


@icon("fire")
def fire(c, x, y, s, col, t):
    f = 1 + 0.06 * math.sin(t * 12)
    for k, (scale, cc) in enumerate(((1.0, (240, 80, 30)), (0.72, (255, 150, 40)), (0.45, (255, 225, 90)))):
        r = s * 0.3 * scale
        top = y - s * 0.48 * scale * f + s * 0.1 * (1 - scale)
        by = y + s * 0.18
        c.poly([(x + math.sin(t * 7 + k) * s * 0.03, top), (x - r, by - r * 0.3), (x + r, by - r * 0.3)], _pc(col, cc) if k == 0 else cc)
        c.circle((x, by), r, _pc(col, cc) if k == 0 else cc)


@icon("tree")
def tree(c, x, y, s, col, t):
    c.rect([x - s * 0.06, y, x + s * 0.06, y + s * 0.45], fill=(130, 85, 50))
    k = _pc(col, (60, 160, 80))
    sway = math.sin(t * 1.5) * s * 0.01
    for dx, dy, r in ((0, -0.22, 0.24), (-0.18, -0.02, 0.2), (0.18, -0.02, 0.2), (0, 0.05, 0.2)):
        c.circle((x + dx * s + sway, y + dy * s), r * s, k)
    c.circle((x - 0.08 * s, y - 0.3 * s), 0.08 * s, shade(k, 1.2))


@icon("plant")
def plant(c, x, y, s, col, t):
    c.poly([(x - s * 0.2, y + s * 0.15), (x + s * 0.2, y + s * 0.15), (x + s * 0.15, y + s * 0.45), (x - s * 0.15, y + s * 0.45)], (200, 110, 70))
    c.rect([x - s * 0.22, y + s * 0.12, x + s * 0.22, y + s * 0.18], fill=(220, 130, 85))
    k = _pc(col, (70, 170, 80))
    c.cap((x, y + s * 0.14), (x, y - s * 0.3), shade(k, 0.8), s * 0.04)
    sw = math.sin(t * 2) * 4
    for side, h in ((-1, -0.05), (1, -0.18), (-1, -0.3)):
        cx, cy = x + side * s * 0.15, y + h * s
        c.poly(_rot([(cx - s * 0.15, cy), (cx, cy - s * 0.07), (cx + s * 0.15, cy), (cx, cy + s * 0.07)], cx, cy, side * 25 + sw), k)


@icon("leaf")
def leaf(c, x, y, s, col, t):
    k = _pc(col, (70, 180, 80))
    pts = []
    for i in range(25):
        u = i / 24
        pts.append((x - s * 0.4 + u * s * 0.8, y - math.sin(u * math.pi) * s * 0.22))
    for i in range(25):
        u = 1 - i / 24
        pts.append((x - s * 0.4 + u * s * 0.8, y + math.sin(u * math.pi) * s * 0.22))
    ang = -30 + math.sin(t * 1.5) * 4
    c.poly(_rot(pts, x, y, ang), k)
    c.line(_rot([(x - s * 0.45, y), (x + s * 0.38, y)], x, y, ang), shade(k, 0.7), s * 0.03)


@icon("flower")
def flower(c, x, y, s, col, t):
    c.cap((x, y + s * 0.05), (x, y + s * 0.48), (70, 150, 70), s * 0.05)
    k = _pc(col, (240, 100, 150))
    for i in range(6):
        a = math.radians(i * 60 + t * 8)
        c.circle((x + math.cos(a) * s * 0.16, y - s * 0.1 + math.sin(a) * s * 0.16), s * 0.12, k)
    c.circle((x, y - s * 0.1), s * 0.1, (255, 200, 50))


@icon("mountain")
def mountain(c, x, y, s, col, t):
    k = _pc(col, (110, 130, 170))
    c.poly([(x - s * 0.5, y + s * 0.4), (x - s * 0.12, y - s * 0.35), (x + s * 0.26, y + s * 0.4)], k)
    c.poly([(x - s * 0.1, y + s * 0.4), (x + s * 0.22, y - s * 0.12), (x + s * 0.5, y + s * 0.4)], shade(k, 0.8))
    c.poly([(x - s * 0.12, y - s * 0.35), (x - s * 0.23, y - s * 0.15), (x - s * 0.01, y - s * 0.15)], (245, 248, 255))


@icon("apple")
def apple(c, x, y, s, col, t):
    k = _pc(col, (220, 40, 50))
    c.circle((x - s * 0.13, y + s * 0.05), s * 0.27, k)
    c.circle((x + s * 0.13, y + s * 0.05), s * 0.27, k)
    c.cap((x, y - s * 0.2), (x + s * 0.04, y - s * 0.36), (110, 70, 40), s * 0.04)
    c.ellipse([x + s * 0.05, y - s * 0.38, x + s * 0.25, y - s * 0.28], fill=(70, 170, 70))
    c.circle((x - s * 0.2, y - s * 0.05), s * 0.06, (255, 255, 255, 120))


@icon("fish")
def fish(c, x, y, s, col, t):
    k = _pc(col, (250, 140, 40))
    w = math.sin(t * 6) * s * 0.05
    c.poly([(x + s * 0.2, y), (x + s * 0.48, y - s * 0.2 + w), (x + s * 0.48, y + s * 0.2 + w)], shade(k, 0.85))
    c.ellipse([x - s * 0.42, y - s * 0.22, x + s * 0.28, y + s * 0.22], fill=k)
    c.circle((x - s * 0.24, y - s * 0.05), s * 0.045, (20, 20, 20))


@icon("bird")
def bird(c, x, y, s, col, t):
    k = _pc(col, (70, 140, 230))
    flap = math.sin(t * 8) * s * 0.2
    c.poly([(x - s * 0.05, y - s * 0.02), (x + s * 0.2, y - s * 0.02), (x + s * 0.02, y - s * 0.05 - flap - s * 0.15)], shade(k, 0.8))
    c.ellipse([x - s * 0.32, y - s * 0.14, x + s * 0.25, y + s * 0.14], fill=k)
    c.circle((x - s * 0.28, y - s * 0.1), s * 0.12, k)
    c.poly([(x - s * 0.38, y - s * 0.12), (x - s * 0.5, y - s * 0.07), (x - s * 0.37, y - s * 0.04)], (250, 180, 40))
    c.circle((x - s * 0.31, y - s * 0.13), s * 0.025, (20, 20, 20))
    c.poly([(x + s * 0.22, y), (x + s * 0.42, y - s * 0.1), (x + s * 0.42, y + s * 0.08)], shade(k, 0.8))


# ------------------------------------------------------------------ places & things
@icon("house")
def house(c, x, y, s, col, t):
    k = _pc(col, (240, 200, 150))
    c.rect([x - s * 0.32, y - s * 0.05, x + s * 0.32, y + s * 0.42], fill=k)
    c.poly([(x - s * 0.42, y - s * 0.03), (x, y - s * 0.42), (x + s * 0.42, y - s * 0.03)], (200, 70, 60))
    c.rect([x - s * 0.08, y + s * 0.15, x + s * 0.08, y + s * 0.42], fill=(130, 80, 50))
    c.rect([x + s * 0.13, y + s * 0.05, x + s * 0.26, y + s * 0.17], fill=(170, 220, 255))


@icon("building")
def building(c, x, y, s, col, t):
    k = _pc(col, (90, 110, 150))
    c.rect([x - s * 0.22, y - s * 0.45, x + s * 0.22, y + s * 0.45], fill=k)
    for r in range(6):
        for q in range(3):
            lit = (r * 3 + q + int(t)) % 5 != 0
            c.rect([x - s * 0.16 + q * s * 0.12, y - s * 0.38 + r * s * 0.13, x - s * 0.1 + q * s * 0.12, y - s * 0.3 + r * s * 0.13],
                   fill=(255, 220, 120) if lit else (60, 70, 100))


@icon("car")
def car(c, x, y, s, col, t):
    k = _pc(col, (230, 60, 60))
    c.rrect([x - s * 0.48, y - s * 0.05, x + s * 0.48, y + s * 0.2], s * 0.08, fill=k)
    c.poly([(x - s * 0.28, y - s * 0.05), (x - s * 0.16, y - s * 0.25), (x + s * 0.18, y - s * 0.25), (x + s * 0.3, y - s * 0.05)], k)
    c.poly([(x - s * 0.22, y - s * 0.07), (x - s * 0.14, y - s * 0.21), (x - s * 0.01, y - s * 0.21), (x - s * 0.01, y - s * 0.07)], (180, 225, 255))
    c.poly([(x + s * 0.03, y - s * 0.07), (x + s * 0.03, y - s * 0.21), (x + s * 0.16, y - s * 0.21), (x + s * 0.24, y - s * 0.07)], (180, 225, 255))
    for wx in (-0.27, 0.27):
        c.circle((x + wx * s, y + s * 0.2), s * 0.11, (35, 35, 40))
        c.circle((x + wx * s, y + s * 0.2), s * 0.045, (190, 190, 200))


@icon("rocket")
def rocket(c, x, y, s, col, t):
    fl = 1 + 0.25 * math.sin(t * 20)
    c.poly([(x - s * 0.08, y + s * 0.28), (x + s * 0.08, y + s * 0.28), (x, y + s * (0.28 + 0.2 * fl))], (255, 160, 40))
    k = _pc(col, (235, 235, 245))
    c.poly([(x - s * 0.13, y + s * 0.1), (x - s * 0.26, y + s * 0.3), (x - s * 0.1, y + s * 0.28)], (220, 60, 60))
    c.poly([(x + s * 0.13, y + s * 0.1), (x + s * 0.26, y + s * 0.3), (x + s * 0.1, y + s * 0.28)], (220, 60, 60))
    c.ellipse([x - s * 0.14, y - s * 0.4, x + s * 0.14, y + s * 0.3], fill=k)
    c.chord([x - s * 0.14, y - s * 0.45, x + s * 0.14, y - s * 0.05], 180, 360, (220, 60, 60))
    c.circle((x, y - s * 0.05), s * 0.07, (90, 160, 230), outline=(150, 150, 170), w=s * 0.02)


@icon("planet")
def planet(c, x, y, s, col, t):
    k = _pc(col, (240, 170, 80))
    c.line(_ring(x, y, s * 0.48, s * 0.12, -18)[24:], (230, 210, 170), s * 0.04)
    c.circle((x, y), s * 0.27, k)
    c.chord([x - s * 0.27, y - s * 0.27, x + s * 0.27, y + s * 0.27], 200, 250, shade(k, 1.15))
    c.line(_ring(x, y, s * 0.48, s * 0.12, -18)[:25], (230, 210, 170), s * 0.04)


@icon("globe")
def globe(c, x, y, s, col, t):
    r = s * 0.42
    c.circle((x, y), r, _pc(col, (60, 140, 230)))
    off = (t * 8) % (r * 2)
    for bx, by, br in ((-0.3, -0.25, 0.3), (0.25, 0.1, 0.35), (-0.15, 0.35, 0.2), (0.5, -0.4, 0.2)):
        cx = x + ((bx * r + off + r) % (2 * r)) - r
        if abs(cx - x) < r * 0.8:
            c.circle((cx, y + by * r), br * r, (70, 180, 90))
    c.circle((x, y), r, None, outline=(255, 255, 255, 120), w=2)
    c.ellipse([x - r * 0.45, y - r, x + r * 0.45, y + r], None, outline=(255, 255, 255, 80), w=1.5)
    c.line([(x - r, y), (x + r, y)], (255, 255, 255, 80), 1.5)


@icon("atom")
def atom(c, x, y, s, col, t):
    k = _pc(col, (90, 200, 250))
    for i, ang in enumerate((0, 60, 120)):
        c.line(_ring(x, y, s * 0.45, s * 0.16, ang), k, s * 0.03)
        a = t * 2.5 + i * 2.1
        ex, ey = math.cos(a) * s * 0.45, math.sin(a) * s * 0.16
        rr = math.radians(ang)
        c.circle((x + ex * math.cos(rr) - ey * math.sin(rr), y + ex * math.sin(rr) + ey * math.cos(rr)), s * 0.04, (255, 255, 255))
    c.circle((x, y), s * 0.09, (240, 90, 90))


@icon("cell")
def cell(c, x, y, s, col, t):
    k = _pc(col, (140, 210, 120))
    c.ellipse([x - s * 0.46, y - s * 0.38, x + s * 0.46, y + s * 0.38], fill=shade(k, 0.75))
    c.ellipse([x - s * 0.42, y - s * 0.34, x + s * 0.42, y + s * 0.34], fill=k + (230,))
    c.circle((x + s * 0.05, y), s * 0.13, (150, 90, 190))
    c.circle((x + s * 0.07, y - s * 0.02), s * 0.05, (100, 50, 140))
    for i in range(5):
        a = i * 1.3 + t * 0.4
        c.ellipse([x + math.cos(a) * s * 0.26 - s * 0.06, y + math.sin(a) * s * 0.2 - s * 0.03,
                   x + math.cos(a) * s * 0.26 + s * 0.06, y + math.sin(a) * s * 0.2 + s * 0.03], fill=(60, 150, 60))


@icon("virus")
def virus(c, x, y, s, col, t):
    k = _pc(col, (200, 70, 120))
    for i in range(10):
        a = math.radians(i * 36 + t * 15)
        c.cap((x + math.cos(a) * s * 0.25, y + math.sin(a) * s * 0.25), (x + math.cos(a) * s * 0.4, y + math.sin(a) * s * 0.4), shade(k, 0.8), s * 0.035)
        c.circle((x + math.cos(a) * s * 0.42, y + math.sin(a) * s * 0.42), s * 0.05, k)
    c.circle((x, y), s * 0.27, k)
    c.circle((x - s * 0.08, y - s * 0.06), s * 0.06, shade(k, 0.75))
    c.circle((x + s * 0.09, y + s * 0.07), s * 0.05, shade(k, 0.75))


@icon("dna")
def dna(c, x, y, s, col, t):
    k1, k2 = _pc(col, (60, 140, 240)), (240, 90, 110)
    n = 30
    a = [(x + math.sin(i / n * 4 * math.pi + t * 2) * s * 0.2, y - s * 0.45 + i / n * s * 0.9) for i in range(n + 1)]
    b = [(x - math.sin(i / n * 4 * math.pi + t * 2) * s * 0.2, y - s * 0.45 + i / n * s * 0.9) for i in range(n + 1)]
    for i in range(1, n, 3):
        c.line([a[i], b[i]], (200, 200, 210), s * 0.02)
    c.line(a, k1, s * 0.045)
    c.line(b, k2, s * 0.045)


@icon("gear")
def gear(c, x, y, s, col, t):
    k = _pc(col, (150, 160, 180))
    pts = []
    rot = t * 40
    for i in range(48):
        a = math.radians(i * 7.5 + rot)
        r = s * (0.44 if (i // 3) % 2 == 0 else 0.34)
        pts.append((x + math.cos(a) * r, y + math.sin(a) * r))
    c.poly(pts, k)
    c.circle((x, y), s * 0.14, (40, 44, 60))


@icon("lightbulb")
def lightbulb(c, x, y, s, col, t):
    k = _pc(col, (255, 215, 60))
    g = 0.6 + 0.4 * math.sin(t * 3)
    c.circle((x, y - s * 0.1), s * 0.42, k + (int(50 * g),))
    c.circle((x, y - s * 0.1), s * 0.28, k)
    c.poly([(x - s * 0.15, y + s * 0.1), (x + s * 0.15, y + s * 0.1), (x + s * 0.1, y + s * 0.25), (x - s * 0.1, y + s * 0.25)], k)
    for i in range(3):
        c.rrect([x - s * 0.12, y + s * (0.25 + i * 0.07), x + s * 0.12, y + s * (0.31 + i * 0.07)], s * 0.02, fill=(150, 155, 170))
    c.line([(x - s * 0.07, y - s * 0.05), (x, y + s * 0.02), (x + s * 0.07, y - s * 0.05)], (220, 150, 30), s * 0.025)


@icon("book")
def book(c, x, y, s, col, t):
    k = _pc(col, (60, 120, 220))
    c.rrect([x - s * 0.45, y - s * 0.3, x + s * 0.45, y + s * 0.32], s * 0.04, fill=k)
    c.poly([(x - s * 0.4, y - s * 0.27), (x - s * 0.02, y - s * 0.22), (x - s * 0.02, y + s * 0.27), (x - s * 0.4, y + s * 0.24)], (250, 250, 245))
    c.poly([(x + s * 0.02, y - s * 0.22), (x + s * 0.4, y - s * 0.27), (x + s * 0.4, y + s * 0.24), (x + s * 0.02, y + s * 0.27)], (240, 240, 235))
    for i in range(4):
        yy = y - s * 0.12 + i * s * 0.09
        c.line([(x - s * 0.33, yy), (x - s * 0.08, yy + s * 0.01)], (180, 180, 190), s * 0.02)
        c.line([(x + s * 0.08, yy + s * 0.01), (x + s * 0.33, yy)], (180, 180, 190), s * 0.02)


@icon("document")
def document(c, x, y, s, col, t):
    k = _pc(col, (250, 250, 250))
    c.poly([(x - s * 0.3, y - s * 0.42), (x + s * 0.15, y - s * 0.42), (x + s * 0.3, y - s * 0.27), (x + s * 0.3, y + s * 0.42),
            (x - s * 0.3, y + s * 0.42)], k)
    c.poly([(x + s * 0.15, y - s * 0.42), (x + s * 0.15, y - s * 0.27), (x + s * 0.3, y - s * 0.27)], (200, 205, 215))
    for i in range(5):
        c.line([(x - s * 0.2, y - s * 0.17 + i * s * 0.11), (x + s * (0.2 if i < 4 else 0.05), y - s * 0.17 + i * s * 0.11)], (120, 140, 180), s * 0.03)


@icon("pencil")
def pencil(c, x, y, s, col, t):
    k = _pc(col, (250, 200, 50))
    pts = [(x - s * 0.4, y - s * 0.07), (x + s * 0.25, y - s * 0.07), (x + s * 0.25, y + s * 0.07), (x - s * 0.4, y + s * 0.07)]
    c.poly(_rot(pts, x, y, -35), k)
    c.poly(_rot([(x + s * 0.25, y - s * 0.07), (x + s * 0.43, y), (x + s * 0.25, y + s * 0.07)], x, y, -35), (240, 210, 170))
    c.poly(_rot([(x - s * 0.47, y - s * 0.07), (x - s * 0.4, y - s * 0.07), (x - s * 0.4, y + s * 0.07), (x - s * 0.47, y + s * 0.07)], x, y, -35), (240, 130, 150))


@icon("laptop")
def laptop(c, x, y, s, col, t):
    k = _pc(col, (70, 80, 100))
    c.rrect([x - s * 0.38, y - s * 0.32, x + s * 0.38, y + s * 0.15], s * 0.03, fill=k)
    c.rect([x - s * 0.33, y - s * 0.27, x + s * 0.33, y + s * 0.1], fill=(80, 170, 240))
    for i in range(3):
        c.rect([x - s * 0.27, y - s * 0.2 + i * s * 0.09, x + s * (0.1 - i * 0.08), y - s * 0.16 + i * s * 0.09], fill=(255, 255, 255, 170))
    c.poly([(x - s * 0.46, y + s * 0.22), (x + s * 0.46, y + s * 0.22), (x + s * 0.38, y + s * 0.15), (x - s * 0.38, y + s * 0.15)], shade(k, 1.3))


@icon("phone")
def phone(c, x, y, s, col, t):
    k = _pc(col, (40, 44, 56))
    c.rrect([x - s * 0.2, y - s * 0.42, x + s * 0.2, y + s * 0.42], s * 0.06, fill=k)
    c.rrect([x - s * 0.16, y - s * 0.34, x + s * 0.16, y + s * 0.32], s * 0.02, fill=(90, 180, 245))
    for i in range(3):
        for j in range(2):
            c.rrect([x - s * 0.12 + j * s * 0.13, y - s * 0.28 + i * s * 0.13, x - s * 0.02 + j * s * 0.13, y - s * 0.18 + i * s * 0.13],
                    s * 0.02, fill=[(255, 120, 120), (255, 210, 90), (120, 220, 140)][(i + j) % 3])


@icon("robot")
def robot(c, x, y, s, col, t):
    k = _pc(col, (160, 175, 200))
    c.cap((x, y - s * 0.32), (x, y - s * 0.42), (120, 130, 150), s * 0.03)
    c.circle((x, y - s * 0.44), s * 0.04, (240, 80, 80) if int(t * 2) % 2 else (255, 180, 180))
    c.rrect([x - s * 0.24, y - s * 0.33, x + s * 0.24, y - s * 0.03], s * 0.06, fill=k)
    blink = 0.2 if (t % 3) < 0.15 else 1
    for ex in (-0.1, 0.1):
        c.ellipse([x + ex * s - s * 0.045, y - s * 0.2 - s * 0.045 * blink, x + ex * s + s * 0.045, y - s * 0.2 + s * 0.045 * blink], fill=(60, 200, 240))
    c.rrect([x - s * 0.08, y - s * 0.1, x + s * 0.08, y - s * 0.07], s * 0.01, fill=(80, 90, 110))
    c.rrect([x - s * 0.2, y, x + s * 0.2, y + s * 0.4], s * 0.05, fill=shade(k, 0.9))
    c.circle((x, y + s * 0.18), s * 0.06, (255, 200, 60))


@icon("brain")
def brain(c, x, y, s, col, t):
    k = _pc(col, (240, 150, 170))
    for dx, dy, r in ((-0.2, -0.1, 0.19), (-0.05, -0.2, 0.18), (0.13, -0.18, 0.18), (0.25, 0.0, 0.17), (0.1, 0.12, 0.18),
                      (-0.12, 0.12, 0.18), (-0.27, 0.06, 0.15)):
        c.circle((x + dx * s, y + dy * s), r * s, k)
        c.circle((x + dx * s, y + dy * s), r * s, None, outline=shade(k, 0.8), w=s * 0.015)
    c.line([(x, y - s * 0.34), (x + s * 0.03, y - s * 0.1), (x - s * 0.02, y + s * 0.1), (x + s * 0.01, y + s * 0.28)], shade(k, 0.7), s * 0.025)


@icon("heart")
def heart(c, x, y, s, col, t):
    b = 1 + 0.07 * max(0, math.sin(t * 6))
    pts = []
    for i in range(60):
        a = i / 60 * 2 * math.pi
        hx = 16 * math.sin(a) ** 3
        hy = -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))
        pts.append((x + hx * s * 0.027 * b, y + hy * s * 0.027 * b))
    c.poly(pts, _pc(col, (235, 60, 90)))


@icon("check")
def check(c, x, y, s, col, t):
    c.circle((x, y), s * 0.42, _pc(col, (46, 180, 100)))
    c.line([(x - s * 0.2, y + s * 0.01), (x - s * 0.05, y + s * 0.16), (x + s * 0.22, y - s * 0.14)], (255, 255, 255), s * 0.08)


@icon("cross")
def cross(c, x, y, s, col, t):
    c.circle((x, y), s * 0.42, _pc(col, (230, 60, 70)))
    for a, b in (((-1, -1), (1, 1)), ((-1, 1), (1, -1))):
        c.cap((x + a[0] * s * 0.15, y + a[1] * s * 0.15), (x + b[0] * s * 0.15, y + b[1] * s * 0.15), (255, 255, 255), s * 0.08)


@icon("question")
def question(c, x, y, s, col, t):
    c.circle((x, y), s * 0.42, _pc(col, (140, 90, 230)))
    c.text((x, y + s * 0.02), "?", s * 0.55, (255, 255, 255), anchor="mm")


@icon("warning")
def warning(c, x, y, s, col, t):
    c.poly([(x, y - s * 0.42), (x - s * 0.46, y + s * 0.38), (x + s * 0.46, y + s * 0.38)], _pc(col, (250, 195, 30)))
    c.text((x, y + s * 0.08), "!", s * 0.48, (40, 40, 40), anchor="mm")


@icon("clock")
def clock(c, x, y, s, col, t):
    c.circle((x, y), s * 0.44, _pc(col, (250, 250, 250)), outline=(60, 70, 90), w=s * 0.05)
    for i in range(12):
        a = math.radians(i * 30)
        c.line([(x + math.cos(a) * s * 0.33, y + math.sin(a) * s * 0.33), (x + math.cos(a) * s * 0.38, y + math.sin(a) * s * 0.38)], (60, 70, 90), s * 0.02)
    a1, a2 = math.radians(t * 60 - 90), math.radians(t * 5 - 90)
    c.cap((x, y), (x + math.cos(a1) * s * 0.3, y + math.sin(a1) * s * 0.3), (220, 60, 60), s * 0.025)
    c.cap((x, y), (x + math.cos(a2) * s * 0.2, y + math.sin(a2) * s * 0.2), (40, 44, 60), s * 0.045)


@icon("calendar")
def calendar(c, x, y, s, col, t):
    k = _pc(col, (230, 70, 70))
    c.rrect([x - s * 0.38, y - s * 0.34, x + s * 0.38, y + s * 0.38], s * 0.05, fill=(250, 250, 250))
    c.rrect([x - s * 0.38, y - s * 0.34, x + s * 0.38, y - s * 0.14], s * 0.05, fill=k)
    for r in range(3):
        for q in range(4):
            c.rect([x - s * 0.3 + q * s * 0.16, y - s * 0.06 + r * s * 0.13, x - s * 0.21 + q * s * 0.16, y + s * 0.03 + r * s * 0.13],
                   fill=k if (r, q) == (1, 2) else (200, 205, 215))


@icon("trophy")
def trophy(c, x, y, s, col, t):
    k = _pc(col, (245, 190, 40))
    for side in (-1, 1):
        c.arc([x + side * s * 0.2 - s * 0.14, y - s * 0.3, x + side * s * 0.2 + s * 0.14, y - s * 0.02], 0, 360, shade(k, 0.85), s * 0.04)
    c.poly([(x - s * 0.24, y - s * 0.38), (x + s * 0.24, y - s * 0.38), (x + s * 0.15, y + s * 0.02), (x - s * 0.15, y + s * 0.02)], k)
    c.rect([x - s * 0.04, y + s * 0.02, x + s * 0.04, y + s * 0.2], fill=shade(k, 0.85))
    c.rect([x - s * 0.18, y + s * 0.2, x + s * 0.18, y + s * 0.3], fill=(120, 80, 40))
    c.circle((x - s * 0.1, y - s * 0.28), s * 0.04, (255, 240, 180))


@icon("medal")
def medal(c, x, y, s, col, t):
    c.poly([(x - s * 0.2, y - s * 0.45), (x - s * 0.05, y - s * 0.45), (x + s * 0.05, y - s * 0.05), (x - s * 0.08, y - s * 0.05)], (60, 120, 230))
    c.poly([(x + s * 0.2, y - s * 0.45), (x + s * 0.05, y - s * 0.45), (x - s * 0.05, y - s * 0.05), (x + s * 0.08, y - s * 0.05)], (230, 60, 70))
    c.circle((x, y + s * 0.15), s * 0.25, _pc(col, (245, 190, 40)))
    c.circle((x, y + s * 0.15), s * 0.17, None, outline=(255, 230, 140), w=s * 0.03)


@icon("coin")
def coin(c, x, y, s, col, t):
    k = _pc(col, (245, 190, 40))
    c.circle((x, y + s * 0.04), s * 0.4, shade(k, 0.75))
    c.circle((x, y), s * 0.4, k)
    c.circle((x, y), s * 0.31, None, outline=shade(k, 0.8), w=s * 0.03)
    c.text((x, y + s * 0.01), "$", s * 0.42, shade(k, 0.6), anchor="mm")


@icon("bar_chart")
def bar_chart(c, x, y, s, col, t):
    cols = [(52, 120, 246), (46, 170, 90), (244, 140, 40), (230, 57, 70)]
    for i, h in enumerate((0.3, 0.5, 0.42, 0.75)):
        hh = h * (0.85 + 0.15 * math.sin(t * 2 + i))
        c.rect([x - s * 0.4 + i * s * 0.21, y + s * 0.4 - hh * s, x - s * 0.24 + i * s * 0.21, y + s * 0.4], fill=cols[i])
    c.line([(x - s * 0.45, y + s * 0.42), (x + s * 0.45, y + s * 0.42)], (120, 120, 130), s * 0.03)


@icon("arrow_up")
def arrow_up(c, x, y, s, col, t):
    k = _pc(col, (46, 180, 100))
    pts = [(x - s * 0.42, y + s * 0.3), (x - s * 0.12, y), (x + s * 0.05, y + s * 0.15), (x + s * 0.3, y - s * 0.2)]
    c.line(pts, k, s * 0.08)
    c.poly([(x + s * 0.42, y - s * 0.35), (x + s * 0.18, y - s * 0.3), (x + s * 0.38, y - s * 0.1)], k)


@icon("magnifier")
def magnifier(c, x, y, s, col, t):
    k = _pc(col, (70, 80, 100))
    c.cap((x + s * 0.12, y + s * 0.12), (x + s * 0.38, y + s * 0.38), k, s * 0.1)
    c.circle((x - s * 0.08, y - s * 0.08), s * 0.27, (190, 230, 255, 200), outline=k, w=s * 0.07)


@icon("lock")
def lock(c, x, y, s, col, t):
    k = _pc(col, (250, 190, 40))
    c.arc([x - s * 0.2, y - s * 0.42, x + s * 0.2, y + s * 0.02], 180, 360, (140, 145, 160), s * 0.07)
    c.line([(x - s * 0.2, y - s * 0.2), (x - s * 0.2, y - s * 0.05)], (140, 145, 160), s * 0.07)
    c.line([(x + s * 0.2, y - s * 0.2), (x + s * 0.2, y - s * 0.05)], (140, 145, 160), s * 0.07)
    c.rrect([x - s * 0.3, y - s * 0.07, x + s * 0.3, y + s * 0.4], s * 0.06, fill=k)
    c.circle((x, y + s * 0.12), s * 0.06, (90, 60, 20))


@icon("key")
def key(c, x, y, s, col, t):
    k = _pc(col, (245, 190, 40))
    c.circle((x - s * 0.25, y), s * 0.17, k)
    c.circle((x - s * 0.25, y), s * 0.07, (40, 44, 60))
    c.rect([x - s * 0.1, y - s * 0.04, x + s * 0.42, y + s * 0.04], fill=k)
    c.rect([x + s * 0.25, y, x + s * 0.31, y + s * 0.15], fill=k)
    c.rect([x + s * 0.35, y, x + s * 0.41, y + s * 0.11], fill=k)


@icon("shield")
def shield(c, x, y, s, col, t):
    k = _pc(col, (60, 130, 230))
    pts = [(x, y - s * 0.44), (x + s * 0.36, y - s * 0.3), (x + s * 0.32, y + s * 0.1), (x, y + s * 0.45), (x - s * 0.32, y + s * 0.1), (x - s * 0.36, y - s * 0.3)]
    c.poly(pts, k)
    c.line([(x - s * 0.14, y), (x - s * 0.02, y + s * 0.13), (x + s * 0.17, y - s * 0.12)], (255, 255, 255), s * 0.07)


@icon("battery")
def battery(c, x, y, s, col, t):
    c.rrect([x - s * 0.42, y - s * 0.2, x + s * 0.36, y + s * 0.2], s * 0.05, fill=(60, 64, 80))
    c.rect([x + s * 0.36, y - s * 0.08, x + s * 0.44, y + s * 0.08], fill=(60, 64, 80))
    lvl = 0.25 + 0.75 * ((t * 0.4) % 1)
    k = _pc(col, (60, 200, 100) if lvl > 0.4 else (240, 170, 40))
    c.rect([x - s * 0.37, y - s * 0.15, x - s * 0.37 + s * 0.68 * lvl, y + s * 0.15], fill=k)


@icon("database")
def database(c, x, y, s, col, t):
    k = _pc(col, (70, 140, 230))
    for i in range(3):
        yy = y + s * 0.25 - i * s * 0.24
        c.rect([x - s * 0.34, yy - s * 0.12, x + s * 0.34, yy + s * 0.08], fill=shade(k, 0.85))
        c.ellipse([x - s * 0.34, yy, x + s * 0.34, yy + s * 0.16], fill=shade(k, 0.85))
        c.ellipse([x - s * 0.34, yy - s * 0.2, x + s * 0.34, yy - s * 0.04], fill=shade(k, 1.15))


@icon("server")
def server(c, x, y, s, col, t):
    k = _pc(col, (60, 66, 84))
    for i in range(3):
        yy = y - s * 0.38 + i * s * 0.27
        c.rrect([x - s * 0.36, yy, x + s * 0.36, yy + s * 0.22], s * 0.03, fill=k)
        on = (int(t * 4) + i) % 3 != 0
        c.circle((x + s * 0.24, yy + s * 0.11), s * 0.035, (80, 230, 120) if on else (40, 90, 50))
        for j in range(3):
            c.rect([x - s * 0.28, yy + s * (0.06 + j * 0.05), x + s * 0.08, yy + s * (0.08 + j * 0.05)], fill=(120, 126, 146))


@icon("wifi")
def wifi(c, x, y, s, col, t):
    k = _pc(col, (52, 120, 246))
    lit = int(t * 3) % 4
    for i in range(3):
        r = s * (0.15 + i * 0.14)
        a = 255 if i < lit else 90
        c.arc([x - r, y + s * 0.25 - r, x + r, y + s * 0.25 + r], 225, 315, k + (a,), s * 0.07)
    c.circle((x, y + s * 0.25), s * 0.06, k)


@icon("user")
def user(c, x, y, s, col, t):
    k = _pc(col, (52, 120, 246))
    c.circle((x, y - s * 0.18), s * 0.17, (230, 180, 140))
    c.chord([x - s * 0.17, y - s * 0.37, x + s * 0.17, y - s * 0.1], 180, 360, (60, 40, 30))
    c.chord([x - s * 0.34, y + s * 0.02, x + s * 0.34, y + s * 0.7], 180, 360, k)


@icon("group")
def group(c, x, y, s, col, t):
    user(c, x - s * 0.26, y + s * 0.05, s * 0.7, (46, 170, 90), t)
    user(c, x + s * 0.26, y + s * 0.05, s * 0.7, (244, 140, 40), t)
    user(c, x, y - s * 0.02, s * 0.8, col, t)


@icon("chat")
def chat(c, x, y, s, col, t):
    k = _pc(col, (52, 120, 246))
    c.rrect([x - s * 0.42, y - s * 0.3, x + s * 0.42, y + s * 0.2], s * 0.12, fill=k)
    c.poly([(x - s * 0.22, y + s * 0.15), (x - s * 0.3, y + s * 0.38), (x - s * 0.02, y + s * 0.18)], k)
    for i in range(3):
        b = s * 0.03 * math.sin(t * 6 - i)
        c.circle((x - s * 0.18 + i * s * 0.18, y - s * 0.05 - b), s * 0.05, (255, 255, 255))


@icon("email")
def email(c, x, y, s, col, t):
    k = _pc(col, (250, 250, 250))
    c.rrect([x - s * 0.42, y - s * 0.28, x + s * 0.42, y + s * 0.28], s * 0.04, fill=k, outline=(120, 130, 150), w=s * 0.02)
    c.line([(x - s * 0.4, y - s * 0.26), (x, y + s * 0.04), (x + s * 0.4, y - s * 0.26)], (230, 60, 70), s * 0.04)


@icon("music")
def music(c, x, y, s, col, t):
    k = _pc(col, (140, 82, 220))
    bob = math.sin(t * 3) * s * 0.03
    c.ellipse([x - s * 0.34, y + s * 0.12 + bob, x - s * 0.1, y + s * 0.3 + bob], fill=k)
    c.ellipse([x + s * 0.06, y + s * 0.04 + bob, x + s * 0.3, y + s * 0.22 + bob], fill=k)
    c.line([(x - s * 0.12, y + s * 0.2 + bob), (x - s * 0.12, y - s * 0.35 + bob)], k, s * 0.05)
    c.line([(x + s * 0.28, y + s * 0.12 + bob), (x + s * 0.28, y - s * 0.43 + bob)], k, s * 0.05)
    c.poly([(x - s * 0.14, y - s * 0.38 + bob), (x + s * 0.3, y - s * 0.46 + bob), (x + s * 0.3, y - s * 0.34 + bob), (x - s * 0.14, y - s * 0.26 + bob)], k)


@icon("camera")
def camera(c, x, y, s, col, t):
    k = _pc(col, (50, 54, 70))
    c.rrect([x - s * 0.15, y - s * 0.3, x + s * 0.12, y - s * 0.18], s * 0.03, fill=k)
    c.rrect([x - s * 0.42, y - s * 0.22, x + s * 0.42, y + s * 0.3], s * 0.07, fill=k)
    c.circle((x, y + s * 0.04), s * 0.18, (200, 205, 215))
    c.circle((x, y + s * 0.04), s * 0.11, (40, 90, 160))
    c.circle((x + s * 0.3, y - s * 0.12), s * 0.035, (255, 220, 80))


@icon("flag")
def flag(c, x, y, s, col, t):
    c.cap((x - s * 0.3, y - s * 0.42), (x - s * 0.3, y + s * 0.45), (120, 120, 130), s * 0.04)
    k = _pc(col, (230, 60, 70))
    top = [(x - s * 0.3 + i / 10 * s * 0.65, y - s * 0.4 + math.sin(i / 10 * 3 + t * 5) * s * 0.04) for i in range(11)]
    bot = [(px, py + s * 0.36) for px, py in reversed(top)]
    c.poly(top + bot, k)


@icon("target")
def target(c, x, y, s, col, t):
    k = _pc(col, (230, 60, 70))
    for i, r in enumerate((0.44, 0.33, 0.22, 0.1)):
        c.circle((x, y), s * r, k if i % 2 == 0 else (250, 250, 250))
    c.cap((x + s * 0.45, y - s * 0.45), (x + s * 0.02, y - s * 0.02), (60, 60, 70), s * 0.035)


@icon("map_pin")
def map_pin(c, x, y, s, col, t):
    k = _pc(col, (230, 60, 70))
    b = abs(math.sin(t * 3)) * s * 0.05
    c.ellipse([x - s * 0.15, y + s * 0.38, x + s * 0.15, y + s * 0.46], fill=(0, 0, 0, 60))
    c.poly([(x - s * 0.25, y - s * 0.12 - b), (x + s * 0.25, y - s * 0.12 - b), (x, y + s * 0.4 - b)], k)
    c.circle((x, y - s * 0.15 - b), s * 0.27, k)
    c.circle((x, y - s * 0.15 - b), s * 0.1, (255, 255, 255))


@icon("flask")
def flask(c, x, y, s, col, t):
    c.poly([(x - s * 0.09, y - s * 0.42), (x + s * 0.09, y - s * 0.42), (x + s * 0.09, y - s * 0.1), (x + s * 0.36, y + s * 0.38),
            (x - s * 0.36, y + s * 0.38), (x - s * 0.09, y - s * 0.1)], (220, 235, 245, 230))
    k = _pc(col, (120, 220, 120))
    c.poly([(x - s * 0.22, y + s * 0.15), (x + s * 0.22, y + s * 0.15), (x + s * 0.34, y + s * 0.36), (x - s * 0.34, y + s * 0.36)], k)
    for i in range(3):
        ph = (t * 0.8 + i * 0.33) % 1
        c.circle((x + (i - 1) * s * 0.1, y + s * 0.3 - ph * s * 0.6), s * 0.035, (255, 255, 255, int(220 * (1 - ph))))
    c.rect([x - s * 0.12, y - s * 0.46, x + s * 0.12, y - s * 0.41], fill=(150, 160, 175))


@icon("ball")
def ball(c, x, y, s, col, t):
    k = _pc(col, (250, 250, 250))
    c.circle((x, y), s * 0.4, k, outline=(40, 40, 40), w=s * 0.02)
    a = t * 2
    c.poly([(x + math.cos(a + i * 1.2566) * s * 0.14, y + math.sin(a + i * 1.2566) * s * 0.14) for i in range(5)], (40, 40, 40))


@icon("cricket_ball")
def cricket_ball(c, x, y, s, col, t):
    c.circle((x, y), s * 0.4, _pc(col, (200, 30, 40)))
    c.arc([x - s * 0.55, y - s * 0.4, x + s * 0.05, y + s * 0.4], -50, 50, (250, 240, 230), s * 0.03)
    c.circle((x - s * 0.12, y - s * 0.14), s * 0.07, (255, 255, 255, 90))


@icon("cup")
def cup(c, x, y, s, col, t):
    k = _pc(col, (240, 240, 245))
    for i in range(3):
        ph = (t * 0.6 + i * 0.33) % 1
        c.circle((x - s * 0.12 + i * s * 0.12 + math.sin(ph * 6) * s * 0.03, y - s * 0.15 - ph * s * 0.3), s * 0.05 + ph * s * 0.04, (255, 255, 255, int(150 * (1 - ph))))
    c.arc([x + s * 0.15, y - s * 0.02, x + s * 0.42, y + s * 0.25], 270, 90, k, s * 0.05)
    c.rrect([x - s * 0.3, y - s * 0.1, x + s * 0.25, y + s * 0.38], s * 0.06, fill=k)
    c.rect([x - s * 0.26, y - s * 0.08, x + s * 0.21, y - s * 0.03], fill=(110, 70, 40))


@icon("plate")
def plate(c, x, y, s, col, t):
    for i in range(3):
        ph = (t * 0.6 + i * 0.33) % 1
        c.circle((x - s * 0.15 + i * s * 0.15, y - s * 0.12 - ph * s * 0.3), s * 0.05 + ph * s * 0.04, (255, 255, 255, int(140 * (1 - ph))))
    c.ellipse([x - s * 0.46, y + s * 0.05, x + s * 0.46, y + s * 0.33], fill=(235, 235, 240))
    k = _pc(col, (230, 150, 60))
    c.chord([x - s * 0.3, y - s * 0.12, x + s * 0.3, y + s * 0.32], 180, 360, k)
    for i in range(4):
        c.circle((x - s * 0.15 + i * s * 0.1, y + s * 0.02 - (i % 2) * s * 0.06), s * 0.035, (80, 170, 70) if i % 2 else (230, 60, 50))


@icon("person")
def person(c, x, y, s, col, t):
    user(c, x, y, s, col, t)


# ------------------------------------------------------------------ name resolution
ALIASES = {
    "earth": "globe", "world": "globe", "bulb": "lightbulb", "idea": "lightbulb", "light": "lightbulb",
    "computer": "laptop", "pc": "laptop", "code": "laptop", "mobile": "phone", "smartphone": "phone",
    "money": "coin", "rupee": "coin", "dollar": "coin", "cash": "coin", "rain": "cloud_rain",
    "storm": "lightning", "thunder": "lightning", "electricity": "lightning", "water": "water_drop", "drop": "water_drop",
    "flame": "fire", "heat": "fire", "ai": "robot", "bot": "robot", "machine": "robot", "mind": "brain", "thinking": "brain",
    "love": "heart", "health": "heart", "correct": "check", "tick": "check", "yes": "check", "done": "check",
    "wrong": "cross", "no": "cross", "x": "cross", "time": "clock", "watch": "clock", "award": "trophy",
    "winner": "trophy", "win": "trophy", "prize": "medal", "search": "magnifier", "find": "magnifier",
    "microscope": "magnifier", "security": "shield", "protection": "shield", "safe": "shield", "energy": "battery",
    "power": "battery", "student": "user", "teacher": "user", "man": "user", "woman": "user", "people": "group",
    "team": "group", "users": "group", "crowd": "group", "message": "chat", "talk": "chat", "speech": "chat",
    "mail": "email", "letter": "email", "note": "music", "song": "music", "sound": "music", "goal": "target",
    "aim": "target", "internet": "wifi", "network": "wifi", "neural_network": "brain", "neural_net": "brain", "neural": "brain", "signal": "wifi", "photo": "camera", "picture": "camera",
    "date": "calendar", "schedule": "calendar", "file": "document", "paper": "document", "report": "document",
    "page": "document", "location": "map_pin", "place": "map_pin", "pin": "map_pin", "bacteria": "virus",
    "germ": "virus", "disease": "virus", "gene": "dna", "genetics": "dna", "data": "database", "storage": "database",
    "chemistry": "flask", "experiment": "flask", "lab": "flask", "beaker": "flask", "science": "atom",
    "physics": "atom", "molecule": "atom", "settings": "gear", "engine": "gear", "process": "gear",
    "education": "book", "study": "book", "school": "book", "learn": "book", "city": "building", "office": "building",
    "factory": "building", "home": "house", "vehicle": "car", "transport": "car", "space": "rocket", "launch": "rocket",
    "fruit": "apple", "food": "plate", "meal": "plate", "dish": "plate", "coffee": "cup", "tea": "cup", "drink": "cup",
    "growth": "arrow_up", "increase": "arrow_up", "profit": "arrow_up", "progress": "arrow_up", "chart": "bar_chart",
    "graph": "bar_chart", "statistics": "bar_chart", "sport": "ball", "football": "ball", "soccer": "ball",
    "cricket": "cricket_ball", "tree_icon": "tree", "forest": "tree", "nature": "leaf", "environment": "leaf",
    "photosynthesis": "leaf", "seed": "plant", "sprout": "plant", "rose": "flower", "sunflower": "flower",
    "hill": "mountain", "planet_earth": "globe", "saturn": "planet", "mars": "planet", "jupiter": "planet",
    "sunlight": "sun", "sunny": "sun", "night": "moon", "snow": "snowflake", "cold": "snowflake", "winter": "snowflake",
    "ocean": "fish", "sea": "fish", "animal": "bird", "doctor": "user", "hospital": "building", "pencil_icon": "pencil",
    "write": "pencil", "writing": "pencil", "danger": "warning", "alert": "warning", "error": "warning",
    "neural": "brain", "neuron": "brain", "deep_learning": "brain", "ml": "robot", "model": "robot", "loss": "target",
    "error_rate": "bar_chart", "optimizer": "gear", "gradient": "arrow_up", "help": "question", "unknown": "question", "password": "lock", "privacy": "lock", "unlock": "key",
}


def resolve(name):
    """Map any name the LLM produces to a known icon, or None."""
    if not name:
        return None
    n = str(name).strip().lower().replace("-", "_").replace(" ", "_")
    if n in ICONS:
        return n
    if n in ALIASES:
        return ALIASES[n]
    for tok in n.split("_"):
        if tok in ICONS:
            return tok
        if tok in ALIASES:
            return ALIASES[tok]
    pool = list(ICONS) + list(ALIASES)
    m = difflib.get_close_matches(n, pool, n=1, cutoff=0.78)
    if m:
        return m[0] if m[0] in ICONS else ALIASES[m[0]]
    return None


def draw_icon(c, name, x, y, s, col=None, t=0.0):
    key = resolve(name)
    if key:
        ICONS[key](c, x, y, s, col, t)
        return True
    # fallback badge with the word in it
    k = rgb(col, (90, 110, 200))
    c.circle((x, y), s * 0.42, k)
    word = str(name).replace("_", " ")[:12]
    px = s * 0.16 if len(word) > 6 else s * 0.22
    c.text((x, y), word, px, (255, 255, 255), anchor="mm")
    return False


ICON_NAMES = sorted(ICONS)
