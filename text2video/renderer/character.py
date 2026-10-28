"""Articulated 2D character (side view) with key-pose animation.

The body is a skeleton: torso, head, upper/lower arms, upper/lower legs.
Angles are in degrees measured from "straight down", positive = towards the
direction the character faces. Feet are automatically placed on the ground.
"""
import math
from .canvas import rgb, shade
from .icons import draw_icon

SKIN_TONES = [(198, 140, 100), (226, 180, 140), (150, 100, 70), (240, 200, 165)]
DEF = dict(lean=6, uf=8, ef=8, ub=-8, eb=8, thf=6, knf=4, thb=-6, knb=4, jump=0.0, bat=None)


def _R(a):
    return math.radians(a)


def _V(a, L, dr):
    return (dr * math.sin(_R(a)) * L, math.cos(_R(a)) * L)


def _A(p, v):
    return (p[0] + v[0], p[1] + v[1])


def _ik(a, b, L1, L2):
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = max(abs(L1 - L2) + 1e-3, min(L1 + L2 - 1e-3, math.hypot(dx, dy)))
    ang = math.atan2(dy, dx)
    cval = max(-1.0, min(1.0, (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d)))
    al = math.acos(cval)
    e1 = (a[0] + L1 * math.cos(ang + al), a[1] + L1 * math.sin(ang + al))
    e2 = (a[0] + L1 * math.cos(ang - al), a[1] + L1 * math.sin(ang - al))
    return e1 if e1[1] > e2[1] else e2


def _ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def blend(p0, p1, u):
    out = {}
    for k in set(p0) | set(p1):
        a, b = p0.get(k, DEF.get(k)), p1.get(k, DEF.get(k))
        out[k] = (a if u < 0.5 else b) if (a is None or b is None) else a + (b - a) * u
    return out


def keyframes(keys, t):
    if t <= keys[0][0]:
        return dict(keys[0][1])
    for (t0, p0), (t1, p1) in zip(keys, keys[1:]):
        if t0 <= t <= t1:
            return blend(p0, p1, _ease((t - t0) / max(1e-6, t1 - t0)))
    return dict(keys[-1][1])


def walk(ph, amp=1.0):
    sn = math.sin(ph)
    return dict(lean=4, thf=22 * sn * amp, knf=6 + 22 * amp * max(0, -math.sin(ph - 0.9)), thb=-22 * sn * amp,
                knb=6 + 22 * amp * max(0, math.sin(ph - 0.9)), uf=-20 * sn * amp, ef=15, ub=20 * sn * amp, eb=15)


def run(ph, amp=1.0):
    sn = math.sin(ph)
    return dict(lean=16, thf=38 * sn * amp, knf=12 + 55 * amp * max(0, -math.sin(ph - 0.9)), thb=-38 * sn * amp,
                knb=12 + 55 * amp * max(0, math.sin(ph - 0.9)), uf=-50 * sn * amp, ef=70, ub=50 * sn * amp, eb=70)


def pose_at(pose, t):
    """Animated pose for a named action at time t (seconds)."""
    if pose == "walk":
        return walk(t * 2 * math.pi / 1.0)
    if pose == "run":
        return run(t * 2 * math.pi / 0.65)
    if pose == "wave":
        return dict(lean=2, uf=128, ef=35 + 28 * math.sin(t * 7), ub=-6, eb=10)
    if pose == "point":
        return dict(lean=4, uf=95, ef=-5, ub=-8, eb=10)
    if pose == "cheer":
        j = abs(math.sin(t * 5.5)) * 24
        return dict(lean=0, uf=145, ef=10, ub=-145, eb=-10, jump=j, thf=14 if j > 8 else 6, knf=30 if j > 8 else 6)
    if pose == "think":
        return dict(lean=4, uf=12, ef=158, ub=20, eb=60, thf=4, thb=-4)
    if pose == "sit":
        return dict(lean=0, uf=30, ef=30, ub=25, eb=30, thf=90, knf=90, thb=85, knb=90)
    if pose == "jump":
        j = abs(math.sin(t * 4)) * 40
        return dict(lean=0, uf=140, ef=10, ub=-140, eb=-10, jump=j, thf=20, knf=40, thb=-10, knb=40)
    if pose == "dance":
        return dict(lean=6 * math.sin(t * 4), uf=120 + 40 * math.sin(t * 6), ef=30, ub=-60 + 40 * math.sin(t * 6 + 2), eb=40,
                    thf=15 * math.sin(t * 6), knf=15, thb=-15 * math.sin(t * 6), knb=15, jump=abs(math.sin(t * 6)) * 8)
    if pose == "bat":  # cricket batting stroke on a loop
        keys = [(0, dict(lean=24, uf=22, ef=-12, thf=12, knf=20, thb=-12, knb=16, bat=-6)),
                (0.9, dict(lean=20, uf=-35, ef=-95, thf=10, knf=16, thb=-14, knb=14, bat=-155)),
                (1.25, dict(lean=30, uf=34, ef=-6, thf=36, knf=24, thb=-28, knb=22, bat=12)),
                (1.7, dict(lean=6, uf=168, ef=12, thf=36, knf=18, thb=-28, knb=26, bat=222)),
                (2.6, dict(lean=24, uf=22, ef=-12, thf=12, knf=20, thb=-12, knb=16, bat=-6))]
        return keyframes(keys, t % 2.8)
    # stand / idle: gentle breathing
    return dict(lean=5 + math.sin(t * 2) * 1.5, uf=8, ef=10, ub=-8, eb=10)


POSES = ["stand", "walk", "run", "wave", "point", "cheer", "think", "sit", "jump", "dance", "bat"]


def draw_character(c, x, ground, pose, dr=1, s=1.0, shirt=(52, 120, 246), pants=None, skin=None, hair=(50, 35, 28),
                   prop=None, t=0.0):
    p = dict(DEF)
    p.update(pose)
    shirt = rgb(shirt, (52, 120, 246))
    pants = rgb(pants, shade(shirt, 0.55)) if pants else (45, 50, 70)
    skin = skin or SKIN_TONES[0]
    TH, SH, UA, FA, TOR, HR = 38 * s, 38 * s, 29 * s, 27 * s, 54 * s, 15 * s

    def leg(th, kn):
        k = _V(th, TH, dr)
        return k, _A(k, _V(th - kn, SH, dr))

    kf, ff = leg(p["thf"], p["knf"])
    kb, fb = leg(p["thb"], p["knb"])
    hip = (x, ground - max(ff[1], fb[1]) - 5 * s - p["jump"] * s)
    kf, ff, kb, fb = [_A(hip, v) for v in (kf, ff, kb, fb)]
    up = (dr * math.sin(_R(p["lean"])), -math.cos(_R(p["lean"])))
    neck = (hip[0] + up[0] * TOR, hip[1] + up[1] * TOR)
    head = (neck[0] + up[0] * (HR + 3 * s), neck[1] + up[1] * (HR + 3 * s))
    sh = (neck[0] - up[0] * 7 * s, neck[1] - up[1] * 7 * s)
    ef = _A(sh, _V(p["uf"], UA, dr))
    hf = _A(ef, _V(p["uf"] + p["ef"], FA, dr))
    hasbat = p.get("bat") is not None
    if hasbat:
        hb = _A(hf, _V(p["bat"], 9 * s, dr))
        eb = _ik(sh, hb, UA, FA)
    else:
        eb = _A(sh, _V(p["ub"], UA, dr))
        hb = _A(eb, _V(p["ub"] + p["eb"], FA, dr))

    def draw_leg(k, f, back):
        col = shade(pants, 0.75) if back else pants
        c.cap(hip, k, col, 16 * s)
        c.cap(k, f, col, 14 * s)
        c.cap(_A(f, (-dr * 3 * s, 3 * s)), _A(f, (dr * 12 * s, 3 * s)), (25, 25, 28), 9 * s)

    def draw_arm(e, h, back):
        c.cap(sh, e, shade(shirt, 0.75) if back else shirt, 12 * s)
        c.cap(e, h, shade(skin, 0.85) if back else skin, 10 * s)
        c.circle(h, 5.5 * s, shade(skin, 0.85) if back else skin)

    draw_leg(kb, fb, True)
    draw_arm(eb, hb, True)
    c.circle(hip, 14 * s, pants)
    c.cap(hip, neck, shirt, 32 * s)
    c.cap(neck, _A(neck, (up[0] * 6 * s, up[1] * 6 * s)), skin, 10 * s)
    hx, hy = head
    c.circle(head, HR, skin)
    c.chord([hx - HR - 1 * s, hy - HR - 2 * s, hx + HR + 1 * s, hy + HR * 0.5], 180 if dr > 0 else 170, 370 if dr > 0 else 360, hair)
    c.circle((hx - dr * HR * 0.75, hy - HR * 0.1), HR * 0.45, hair)
    blink = (t % 3.3) < 0.12
    ey = hy - 1 * s
    if blink:
        c.line([(hx + dr * 5 * s, ey), (hx + dr * 9 * s, ey)], (25, 25, 25), 1.6 * s)
    else:
        c.circle((hx + dr * 7 * s, ey), 2.3 * s, (25, 25, 25))
    c.arc([hx + dr * 3 * s - 4 * s, hy + 3 * s, hx + dr * 3 * s + 6 * s, hy + 9 * s], 20, 160, (120, 60, 50), 1.5 * s)
    draw_leg(kf, ff, False)
    if hasbat:
        top = _A(hf, _V(p["bat"] + 180, 10 * s, dr))
        bs = _A(hf, _V(p["bat"], 26 * s, dr))
        tip = _A(hf, _V(p["bat"], 82 * s, dr))
        c.cap(top, bs, (45, 35, 30), 6 * s)
        c.cap(bs, tip, (226, 192, 125), 13 * s)
    draw_arm(ef, hf, False)
    if prop and prop not in ("none", "bat"):
        draw_icon(c, prop, hf[0] + dr * 6 * s, hf[1] - 18 * s, 44 * s, None, t)
    return dict(head=head, hf=hf, hb=hb, hip=hip)
