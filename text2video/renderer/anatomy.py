"""Anatomy element: shaded, labelled textbook-style drawings of organs and cells, with life-like motion.

Every organ is drawn once per size from smooth shaded shapes (cached), then animated per frame:
the heart beats and blood flows through it, lungs breathe, impulses run along a neuron, light focuses in the eye ...
Labels with leader lines appear one by one, and a part named in the narration can be highlighted.
All coordinates inside an organ are fractions (0-1) of its square drawing box.
"""
import math
import random
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .canvas import mix, shade

WHITE = (255, 255, 255)
BLOOD_RED = (200, 36, 48)
BLOOD_BLUE = (70, 92, 190)


# ====================================================================== geometry helpers
def _spline(pts, closed=True, n=10):
    """Catmull-Rom spline through the points (smooth outlines from a few control points)."""
    if len(pts) < 3:
        return list(pts)
    P = list(pts)
    m = len(P)
    out = []
    rng = range(m) if closed else range(m - 1)
    for i in rng:
        p0 = P[(i - 1) % m] if closed else P[max(i - 1, 0)]
        p1, p2 = P[i], P[(i + 1) % m]
        p3 = P[(i + 2) % m] if closed else P[min(i + 2, m - 1)]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                    + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    if not closed:
        out.append(tuple(P[-1]))
    return out


def _ellipse_pts(cx, cy, rx, ry, rot=0.0, n=40, wobble=0.0, seed=0):
    rnd = random.Random(seed)
    ph = [rnd.uniform(0, 6.28) for _ in range(3)]
    out = []
    ca, sa = math.cos(rot), math.sin(rot)
    for k in range(n):
        a = 2 * math.pi * k / n
        r = 1 + wobble * (0.5 * math.sin(3 * a + ph[0]) + 0.3 * math.sin(5 * a + ph[1]) + 0.2 * math.sin(7 * a + ph[2]))
        x, y = rx * r * math.cos(a), ry * r * math.sin(a)
        out.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    return out


def _px(pts, S):
    return [(x * S, y * S) for x, y in pts]


def _arclen(pts):
    d = [0.0]
    for a, b in zip(pts, pts[1:]):
        d.append(d[-1] + math.dist(a, b))
    return d


def _at(pts, d, s):
    """Point at arc length s along a polyline with cumulative lengths d."""
    if s <= 0:
        return pts[0]
    if s >= d[-1]:
        return pts[-1]
    lo, hi = 0, len(d) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if d[mid] <= s:
            lo = mid
        else:
            hi = mid
    t = (s - d[lo]) / max(1e-9, d[hi] - d[lo])
    a, b = pts[lo], pts[hi]
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


# ====================================================================== painting helpers
def _noise(h, w, seed, scale):
    rnd = np.random.default_rng(seed)
    n = Image.fromarray((rnd.random((max(1, h // scale), max(1, w // scale))) * 255).astype(np.uint8))
    return np.asarray(n.resize((w, h), Image.BICUBIC), np.float32) / 255


def blob(img, pts, col, *, smooth=True, light=(0.32, 0.28), gloss=0.25, rim=0.45, concave=False,
         outline=0.6, ow=0.004, alpha=1.0, texture=0.0, seed=1, mask=None):
    """Fill a closed shape with a shaded, lit colour so it looks rounded (or hollow when concave)."""
    S = img.width
    P = _px(_spline(pts) if smooth else pts, S)
    if mask is None:
        mask = Image.new("L", img.size, 0)
        ImageDraw.Draw(mask).polygon(P, fill=255)
    bb = mask.getbbox()
    if not bb:
        return
    x0, y0, x1, y1 = max(0, bb[0] - 2), max(0, bb[1] - 2), min(S, bb[2] + 2), min(img.height, bb[3] + 2)
    mc = mask.crop((x0, y0, x1, y1))
    a = np.asarray(mc, np.float32) / 255
    h, w = a.shape
    b = np.asarray(mc.filter(ImageFilter.GaussianBlur(max(2, 0.1 * min(w, h)))), np.float32) / 255
    deep = np.clip((b - 0.5) * 2.2, 0, 1) ** 0.6  # 0 at the edge, 1 well inside
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.hypot(xx / w - light[0], yy / h - light[1])
    if concave:
        k = (0.78 + 0.32 * d) * (1 - rim * 0.45 * deep)
    else:
        k = (1.16 - 0.5 * d) * ((1 - rim) + rim * deep)
    if texture:
        k *= 1 + texture * (_noise(h, w, seed, 6) - 0.5) + texture * 0.5 * (_noise(h, w, seed + 7, 2) - 0.5)
    rgb = np.clip(np.array(col, np.float32)[None, None, :] * k[..., None], 0, 255)
    if gloss and not concave:
        spec = np.exp(-((xx / w - light[0] + 0.04) ** 2 + (yy / h - light[1] + 0.04) ** 2) / (2 * 0.1 ** 2)) * gloss
        rgb = rgb * (1 - spec[..., None]) + 255 * spec[..., None]
    layer = np.dstack([rgb, a * 255 * alpha]).astype(np.uint8)
    img.alpha_composite(Image.fromarray(layer, "RGBA"), (x0, y0))
    if outline:
        ImageDraw.Draw(img).line(P + [P[0]], fill=shade(col, outline) + (int(230 * alpha),),
                                 width=max(1, int(S * ow)), joint="curve")


def tube(img, path, w, col, *, smooth=True, caps=True, gloss=True, end_cut="both"):
    """A shaded cylinder (blood vessel, airway, nerve fibre) along a path; w is the width as a fraction of the box."""
    S = img.width
    P = _px(_spline(path, closed=False) if smooth and len(path) > 2 else path, S)
    d = ImageDraw.Draw(img)
    W = w * S
    layers = [(1.0, shade(col, 0.55), 0), (0.86, shade(col, 0.8), 0), (0.62, col, -0.05), (0.34, mix(col, WHITE, 0.3), -0.14)]
    if gloss:
        layers.append((0.12, mix(col, WHITE, 0.65), -0.24))
    for k, c, off in layers:
        Q = [(x + off * W * 0.7, y + off * W) for x, y in P]
        d.line(Q, fill=c + (255,), width=max(1, int(W * k)), joint="curve")
        if caps:
            for x, y in (Q[0], Q[-1]):
                r = W * k / 2
                d.ellipse([x - r, y - r, x + r, y + r], fill=c + (255,))
    ends = {"both": [(P[0], P[1]), (P[-1], P[-2])], "start": [(P[0], P[1])], "end": [(P[-1], P[-2])]}.get(end_cut, [])
    for (x, y), (px, py) in ends:  # open vessel end: dark lumen
        r = W * 0.42
        ang = math.degrees(math.atan2(y - py, x - px)) + 90
        e = Image.new("RGBA", (int(r * 2 + 4), int(r * 2 + 4)), (0, 0, 0, 0))
        ImageDraw.Draw(e).ellipse([2, 2 + r * 0.5, 2 + 2 * r, 2 + r * 1.5], fill=shade(col, 0.4) + (255,),
                                  outline=shade(col, 0.6) + (255,), width=max(1, int(W * 0.06)))
        e = e.rotate(-ang, resample=Image.BICUBIC, expand=False)
        img.alpha_composite(e, (int(x - e.width / 2), int(y - e.height / 2)))


def strokes(img, path, col, w, smooth=True, closed=False, alpha=255):
    S = img.width
    P = _px(_spline(path, closed=closed) if smooth and len(path) > 2 else path, S)
    if closed:
        P = P + [P[0]]
    ImageDraw.Draw(img).line(P, fill=tuple(col) + (alpha,), width=max(1, int(w * S)), joint="curve")


def dot(img, c, r, col, outline=None, alpha=255):
    S = img.width
    x, y, R = c[0] * S, c[1] * S, r * S
    ImageDraw.Draw(img).ellipse([x - R, y - R, x + R, y + R], fill=tuple(col) + (alpha,),
                                outline=(tuple(outline) + (alpha,)) if outline else None, width=max(1, int(R * 0.25)))


def sphere(img, c, r, col):
    blob(img, _ellipse_pts(c[0], c[1], r, r, n=28), col, smooth=False, gloss=0.45, rim=0.5, outline=0.55, ow=0.002)


# ====================================================================== organs
# Each builder paints the static drawing into an S x S RGBA image. The organ table below adds the labelled
# parts (anchor point, and a polygon or path used for highlighting), animation paths and the motion style.

# ---------------------------------------------------------------- heart (front view, chambers cut open)
HEART_BODY = [(0.30, 0.36), (0.22, 0.45), (0.2, 0.57), (0.25, 0.67), (0.38, 0.78), (0.55, 0.88), (0.68, 0.93),
              (0.76, 0.85), (0.81, 0.68), (0.81, 0.52), (0.76, 0.4), (0.64, 0.35), (0.5, 0.38), (0.4, 0.34)]
HEART_RA = [(0.27, 0.47), (0.32, 0.41), (0.39, 0.43), (0.42, 0.5), (0.4, 0.57), (0.32, 0.59), (0.26, 0.55)]
HEART_RV = [(0.31, 0.64), (0.4, 0.61), (0.48, 0.6), (0.51, 0.66), (0.5, 0.76), (0.46, 0.81), (0.38, 0.75)]
HEART_LA = [(0.58, 0.44), (0.64, 0.4), (0.73, 0.42), (0.75, 0.48), (0.71, 0.54), (0.62, 0.54)]
HEART_LV = [(0.58, 0.6), (0.66, 0.58), (0.74, 0.62), (0.74, 0.72), (0.71, 0.82), (0.67, 0.87), (0.6, 0.8), (0.56, 0.69)]
HEART_AORTA = [(0.53, 0.44), (0.51, 0.27), (0.55, 0.15), (0.64, 0.12), (0.71, 0.17), (0.74, 0.27), (0.75, 0.37)]
HEART_PA = [(0.47, 0.43), (0.47, 0.38), (0.55, 0.29), (0.68, 0.26), (0.87, 0.25)]
HEART_RPA = [(0.53, 0.3), (0.42, 0.27), (0.3, 0.26), (0.16, 0.27)]
HEART_SVC = [(0.36, 0.05), (0.36, 0.22), (0.34, 0.44)]
HEART_IVC = [(0.31, 0.97), (0.31, 0.8), (0.32, 0.56)]
HEART_PV1 = [(0.95, 0.38), (0.84, 0.39), (0.72, 0.45)]
HEART_PV2 = [(0.95, 0.5), (0.85, 0.49), (0.73, 0.5)]
HEART_SEPTUM = [(0.53, 0.56), (0.53, 0.68), (0.56, 0.8), (0.62, 0.88)]


def build_heart(img):
    muscle = (196, 70, 72)
    tube(img, HEART_RPA, 0.065, (92, 110, 196), end_cut="end")
    tube(img, HEART_AORTA, 0.085, (205, 48, 52), end_cut="end")
    for a, b in (((0.55, 0.16), (0.52, 0.04)), ((0.62, 0.13), (0.62, 0.02)), ((0.68, 0.14), (0.71, 0.04))):
        tube(img, [a, b], 0.032, (205, 48, 52), end_cut="end")
    tube(img, HEART_PV1, 0.05, (210, 60, 62), end_cut="start")
    tube(img, HEART_PV2, 0.05, (210, 60, 62), end_cut="start")
    tube(img, HEART_SVC, 0.075, (82, 98, 188), end_cut="start")
    tube(img, HEART_IVC, 0.075, (82, 98, 188), end_cut="start")
    blob(img, HEART_BODY, muscle, texture=0.12, gloss=0.3, rim=0.5, seed=3)
    tube(img, HEART_PA, 0.07, (92, 110, 196), end_cut="end")
    # coronary vessels on the surface
    for path, c in (([(0.62, 0.38), (0.7, 0.5), (0.74, 0.62), (0.7, 0.76)], (150, 30, 40)),
                    ([(0.45, 0.42), (0.38, 0.6), (0.36, 0.72)], (150, 30, 40)),
                    ([(0.56, 0.42), (0.6, 0.6), (0.61, 0.8)], (120, 40, 70))):
        strokes(img, path, c, 0.008, alpha=200)
    # cut-open chambers (hollow), deoxygenated on the right side of the body (left of the picture)
    blob(img, HEART_RA, (96, 92, 168), concave=True, outline=0.5)
    blob(img, HEART_RV, (90, 86, 160), concave=True, outline=0.5)
    blob(img, HEART_LA, (178, 44, 56), concave=True, outline=0.5)
    blob(img, HEART_LV, (170, 38, 50), concave=True, outline=0.5)
    # valves: pale flaps between chambers
    flap = (238, 226, 200)
    for path in ([(0.31, 0.59), (0.34, 0.63)], [(0.39, 0.57), (0.37, 0.62)], [(0.62, 0.54), (0.64, 0.6)],
                 [(0.7, 0.54), (0.68, 0.6)]):
        strokes(img, path, flap, 0.011, smooth=False)
    for c in ((0.47, 0.49), (0.53, 0.47)):  # pulmonary and aortic valves
        dot(img, c, 0.018, flap, outline=(150, 120, 100))
    return img


# ---------------------------------------------------------------- lungs (front view)
LUNG_R = [(0.43, 0.2), (0.36, 0.22), (0.27, 0.32), (0.19, 0.48), (0.14, 0.66), (0.13, 0.82), (0.2, 0.88), (0.32, 0.86),
          (0.42, 0.83), (0.46, 0.7), (0.46, 0.5), (0.45, 0.32)]
LUNG_L = [(0.57, 0.2), (0.64, 0.22), (0.73, 0.32), (0.81, 0.48), (0.86, 0.66), (0.87, 0.82), (0.8, 0.88), (0.68, 0.86),
          (0.6, 0.84), (0.62, 0.75), (0.56, 0.67), (0.55, 0.5), (0.55, 0.32)]
TRACHEA = [(0.5, 0.02), (0.5, 0.31)]
BRONCHUS_R = [(0.5, 0.3), (0.44, 0.36), (0.37, 0.44)]
BRONCHUS_L = [(0.5, 0.3), (0.56, 0.36), (0.63, 0.44)]
DIAPHRAGM = [(0.04, 0.97), (0.14, 0.9), (0.3, 0.87), (0.5, 0.91), (0.7, 0.87), (0.86, 0.9), (0.96, 0.97)]
ALVEOLI_AT = (0.27, 0.74)


def _mask(S, pts, smooth=True):
    m = Image.new("L", (S, S), 0)
    ImageDraw.Draw(m).polygon(_px(_spline(pts) if smooth else pts, S), fill=255)
    return m


def _clip_paste(img, layer, mask):
    a = np.asarray(layer.getchannel("A"), np.float32) * (np.asarray(mask, np.float32) / 255)
    layer.putalpha(Image.fromarray(a.astype(np.uint8)))
    img.alpha_composite(layer)


def _tree(d, S, p, ang, ln, w, depth, rnd, col, tips):
    q = (p[0] + math.cos(ang) * ln, p[1] + math.sin(ang) * ln)
    d.line([(p[0] * S, p[1] * S), (q[0] * S, q[1] * S)], fill=col, width=max(1, int(w * S)))
    if depth == 0:
        tips.append(q)
        return
    for da in (-0.45, 0.42):
        _tree(d, S, q, ang + da + rnd.uniform(-0.15, 0.15), ln * 0.72, w * 0.68, depth - 1, rnd, col, tips)


def build_lungs(img):
    S = img.width
    tube(img, DIAPHRAGM, 0.045, (186, 84, 82), end_cut="none")
    for pts, seed in ((LUNG_R, 4), (LUNG_L, 5)):
        blob(img, pts, (222, 122, 132), texture=0.32, gloss=0.18, rim=0.5, seed=seed)
    # bronchial tree inside each lung, clipped to the lung
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rnd = random.Random(7)
    tips = []
    for start, base in (((0.37, 0.44), math.pi * 0.62), ((0.63, 0.44), math.pi * 0.38)):
        for a in (-0.55, 0.0, 0.5):
            _tree(d, S, start, base + a, 0.1, 0.018, 4, rnd, (246, 206, 196, 235), tips)
    _clip_paste(img, layer, Image.fromarray(np.maximum(np.asarray(_mask(S, LUNG_R)), np.asarray(_mask(S, LUNG_L)))))
    for pts in (LUNG_R, LUNG_L):  # fissures between lobes
        pass
    strokes(img, [(0.2, 0.56), (0.33, 0.55), (0.45, 0.52)], (150, 60, 70), 0.004, alpha=170)
    strokes(img, [(0.43, 0.36), (0.3, 0.55), (0.19, 0.76)], (150, 60, 70), 0.004, alpha=170)
    strokes(img, [(0.57, 0.36), (0.7, 0.55), (0.82, 0.76)], (150, 60, 70), 0.004, alpha=170)
    # trachea with cartilage rings, and the two bronchi
    tube(img, BRONCHUS_R, 0.05, (232, 200, 190), end_cut="none")
    tube(img, BRONCHUS_L, 0.05, (232, 200, 190), end_cut="none")
    tube(img, TRACHEA, 0.075, (236, 208, 196), end_cut="start")
    for k in range(1, 11):
        y = 0.03 + k * 0.024
        strokes(img, [(0.468, y - 0.004), (0.5, y + 0.004), (0.532, y - 0.004)], (250, 240, 232), 0.007, alpha=230)
    # alveoli: a bunch of air sacs at the end of a bronchiole
    ax, ay = ALVEOLI_AT
    rnd = random.Random(3)
    strokes(img, [(0.31, 0.66), (ax, ay)], (246, 206, 196), 0.008)
    for _ in range(9):
        sphere(img, (ax + rnd.uniform(-0.035, 0.035), ay + rnd.uniform(-0.03, 0.035)), 0.019, (236, 140, 150))
    del tips


# ---------------------------------------------------------------- brain (side view, facing left)
CEREBRUM = [(0.13, 0.5), (0.15, 0.36), (0.24, 0.22), (0.39, 0.13), (0.56, 0.12), (0.72, 0.17), (0.84, 0.28), (0.9, 0.43),
            (0.88, 0.56), (0.8, 0.61), (0.7, 0.6), (0.6, 0.64), (0.5, 0.7), (0.38, 0.68), (0.28, 0.62), (0.18, 0.6)]
CEREBELLUM = [(0.64, 0.63), (0.75, 0.6), (0.86, 0.62), (0.9, 0.69), (0.84, 0.77), (0.72, 0.78), (0.63, 0.72)]
BRAINSTEM = [(0.6, 0.6), (0.6, 0.75), (0.58, 0.97)]
LOBES = {
    "frontal lobe": [(0.05, 0.3), (0.3, 0.05), (0.5, 0.06), (0.47, 0.2), (0.43, 0.36), (0.38, 0.47), (0.27, 0.55), (0.05, 0.62)],
    "parietal lobe": [(0.5, 0.06), (0.79, 0.12), (0.79, 0.43), (0.62, 0.45), (0.38, 0.47), (0.43, 0.36), (0.47, 0.2)],
    "occipital lobe": [(0.79, 0.12), (0.98, 0.3), (0.98, 0.6), (0.79, 0.6), (0.79, 0.43)],
    "temporal lobe": [(0.27, 0.55), (0.38, 0.47), (0.62, 0.45), (0.79, 0.43), (0.79, 0.59), (0.66, 0.61), (0.52, 0.75), (0.27, 0.72)],
}


def build_brain(img):
    S = img.width
    tube(img, BRAINSTEM, 0.085, (222, 172, 160), end_cut="end")
    blob(img, CEREBELLUM, (210, 140, 142), texture=0.15, gloss=0.15, rim=0.5)
    lay = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    for k in range(9):  # cerebellum folia
        y = 0.625 + k * 0.017
        ImageDraw.Draw(lay).line(_px(_spline([(0.62, y + 0.02), (0.76, y - 0.01), (0.9, y + 0.01)], closed=False), S),
                                 fill=(150, 80, 86, 200), width=max(1, int(S * 0.003)))
    _clip_paste(img, lay, _mask(S, CEREBELLUM))
    blob(img, CEREBRUM, (234, 176, 172), texture=0.14, gloss=0.22, rim=0.45, seed=9)
    # gyri and sulci: meandering grooves clipped to the cerebrum
    lay = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    rnd = random.Random(11)
    for _ in range(85):
        x, y = rnd.uniform(0.14, 0.9), rnd.uniform(0.12, 0.68)
        a = rnd.uniform(0, 6.28)
        pts = []
        for _ in range(9):
            pts.append((x, y))
            a += rnd.uniform(-1.1, 1.1)
            x, y = x + math.cos(a) * 0.022, y + math.sin(a) * 0.022
        d.line(_px(_spline(pts, closed=False, n=6), S), fill=(170, 100, 104, 210), width=max(1, int(S * 0.0045)), joint="curve")
    for path in ([(0.52, 0.12), (0.47, 0.25), (0.42, 0.36), (0.39, 0.46)],  # central sulcus
                 [(0.28, 0.56), (0.42, 0.5), (0.6, 0.45), (0.68, 0.44)],  # lateral (Sylvian) fissure
                 [(0.79, 0.18), (0.8, 0.3), (0.79, 0.42)]):  # parieto-occipital
        d.line(_px(_spline(path, closed=False), S), fill=(140, 70, 78, 240), width=max(1, int(S * 0.008)), joint="curve")
    _clip_paste(img, lay, _mask(S, CEREBRUM))


# ---------------------------------------------------------------- eye (horizontal section, light from the left)
EYE_C, EYE_R = (0.55, 0.5), 0.3


def build_eye(img):
    S = img.width
    cx, cy = EYE_C
    tube(img, [(0.82, 0.58), (0.9, 0.61), (0.98, 0.64)], 0.09, (238, 214, 160), end_cut="end")  # optic nerve
    for sgn in (-1, 1):  # rectus muscles
        tube(img, [(0.4, cy + sgn * 0.27), (0.62, cy + sgn * 0.33), (0.96, cy + sgn * 0.3)], 0.055, (184, 70, 70), end_cut="end")
    blob(img, _ellipse_pts(cx, cy, EYE_R, EYE_R, n=60), (246, 240, 232), smooth=False, gloss=0.2, rim=0.35)  # sclera
    blob(img, _ellipse_pts(cx, cy, EYE_R - 0.016, EYE_R - 0.016, n=60), (124, 52, 52), smooth=False, gloss=0, rim=0.2, outline=0)  # choroid
    blob(img, _ellipse_pts(cx, cy, EYE_R - 0.03, EYE_R - 0.03, n=60), (232, 150, 120), smooth=False, gloss=0, rim=0.2, outline=0)  # retina
    blob(img, _ellipse_pts(cx, cy, EYE_R - 0.04, EYE_R - 0.04, n=60), (222, 234, 240), smooth=False, gloss=0.1, rim=0.25,
         concave=True, outline=0)  # vitreous humour
    # front: cut away to make room for cornea, aqueous humour, iris and lens
    lay = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(lay).ellipse([(0.15) * S, (cy - 0.17) * S, 0.37 * S, (cy + 0.17) * S], fill=(210, 232, 244, 255))
    img.alpha_composite(lay)
    cornea = [(0.29, cy - 0.16), (0.22, cy - 0.12), (0.18, cy), (0.22, cy + 0.12), (0.29, cy + 0.16), (0.24, cy + 0.11),
              (0.205, cy), (0.24, cy - 0.11)]
    blob(img, cornea, (200, 226, 240), alpha=0.9, gloss=0.5, rim=0.3, outline=0.6)
    for sgn in (-1, 1):
        iris = [(0.27, cy + sgn * 0.05), (0.29, cy + sgn * 0.05), (0.29, cy + sgn * 0.155), (0.27, cy + sgn * 0.15)]
        blob(img, iris, (96, 120, 170), smooth=False, gloss=0.2, rim=0.3, outline=0.5, texture=0.25)
        cil = [(0.3, cy + sgn * 0.16), (0.36, cy + sgn * 0.2), (0.33, cy + sgn * 0.25), (0.28, cy + sgn * 0.19)]
        blob(img, cil, (150, 60, 66), smooth=False, gloss=0.1, outline=0.5)  # ciliary body / muscle
        for k in range(4):  # suspensory ligaments
            strokes(img, [(0.32 + k * 0.004, cy + sgn * (0.175 + k * 0.006)), (0.325, cy + sgn * 0.085)], (120, 110, 100), 0.0025,
                    smooth=False, alpha=200)
    blob(img, _ellipse_pts(0.325, cy, 0.04, 0.095, n=40), (244, 232, 190), smooth=False, alpha=0.92, gloss=0.5, rim=0.3)  # lens
    for a, r in ((0.0, 0.016),):  # fovea pit and optic disc on the retina
        del a, r
    dot(img, (0.845, 0.46), 0.012, (200, 160, 40))
    dot(img, (0.83, 0.585), 0.018, (250, 236, 200), outline=(200, 170, 120))


# ---------------------------------------------------------------- kidney (section)
KIDNEY = [(0.42, 0.12), (0.58, 0.09), (0.72, 0.15), (0.81, 0.3), (0.84, 0.5), (0.81, 0.7), (0.72, 0.85), (0.58, 0.91),
          (0.44, 0.89), (0.37, 0.79), (0.4, 0.65), (0.45, 0.57), (0.45, 0.44), (0.41, 0.36), (0.37, 0.22)]
KC = (0.56, 0.5)


def _pyramids():
    out = []
    for k in range(7):
        a = math.radians(-120 + k * 40)
        b0 = (KC[0] + math.cos(a - 0.22) * 0.25, KC[1] + math.sin(a - 0.22) * 0.32)
        b1 = (KC[0] + math.cos(a + 0.22) * 0.25, KC[1] + math.sin(a + 0.22) * 0.32)
        tip = (KC[0] + math.cos(a) * 0.1, KC[1] + math.sin(a) * 0.13)
        out.append((b0, b1, tip))
    return out


def build_kidney(img):
    tube(img, [(0.02, 0.4), (0.25, 0.42), (0.44, 0.46)], 0.045, (206, 50, 56), end_cut="start")  # renal artery
    tube(img, [(0.02, 0.52), (0.25, 0.53), (0.44, 0.53)], 0.055, (82, 98, 188), end_cut="start")  # renal vein
    tube(img, [(0.44, 0.58), (0.4, 0.75), (0.43, 0.98)], 0.04, (236, 214, 160), end_cut="end")  # ureter
    blob(img, KIDNEY, (150, 58, 56), texture=0.1, gloss=0.25, rim=0.4)  # capsule
    inner = [(KC[0] + (x - KC[0]) * 0.92, KC[1] + (y - KC[1]) * 0.94) for x, y in KIDNEY]
    blob(img, inner, (186, 78, 66), texture=0.25, gloss=0.08, rim=0.3, outline=0.75, seed=13)  # cortex
    for b0, b1, tip in _pyramids():  # medulla: striped pyramids pointing to the pelvis
        blob(img, [b0, b1, tip], (140, 44, 50), smooth=False, gloss=0.05, rim=0.35, outline=0.7)
        for j in range(1, 6):
            q = (b0[0] + (b1[0] - b0[0]) * j / 6, b0[1] + (b1[1] - b0[1]) * j / 6)
            strokes(img, [q, tip], (110, 30, 36), 0.0025, smooth=False, alpha=160)
    # renal pelvis and calyces
    for _, _, tip in _pyramids():
        tube(img, [tip, (KC[0] + (tip[0] - KC[0]) * 0.4 - 0.03, KC[1] + (tip[1] - KC[1]) * 0.4)], 0.035, (238, 218, 172),
             end_cut="none", gloss=False)
    blob(img, [(0.45, 0.44), (0.52, 0.4), (0.57, 0.45), (0.57, 0.55), (0.52, 0.6), (0.45, 0.58)], (240, 222, 176),
         gloss=0.3, rim=0.3)
    for k in range(6):  # arteries between pyramids
        a = math.radians(-100 + k * 40)
        strokes(img, [(0.47, 0.47), (KC[0] + math.cos(a) * 0.17, KC[1] + math.sin(a) * 0.22),
                      (KC[0] + math.cos(a) * 0.27, KC[1] + math.sin(a) * 0.34)], (220, 60, 60), 0.004, alpha=210)


# ---------------------------------------------------------------- neuron
AXON = [(0.27, 0.36), (0.38, 0.45), (0.52, 0.53), (0.67, 0.64), (0.8, 0.75)]
SOMA = (0.21, 0.3)


def _myelin():
    P = _spline(AXON, closed=False, n=12)
    d = _arclen(P)
    segs, s = [], 0.1
    while s + 0.07 < d[-1] - 0.02:
        segs.append([_at(P, d, s + j * 0.07 / 6) for j in range(7)])
        s += 0.082
    return segs


def build_neuron(img):
    rnd = random.Random(5)
    col = (176, 128, 206)
    for k in range(7):  # dendrites
        a = math.radians(110 + k * 36 + rnd.uniform(-10, 10))
        if 15 < (math.degrees(a) % 360) < 70:
            continue

        def grow(p, a, ln, w, depth):
            q = (p[0] + math.cos(a) * ln, p[1] + math.sin(a) * ln)
            tube(img, [p, ((p[0] + q[0]) / 2 + rnd.uniform(-0.01, 0.01), (p[1] + q[1]) / 2 + rnd.uniform(-0.01, 0.01)), q], w, col,
                 end_cut="none", gloss=False)
            if depth:
                for da in (-0.5, 0.45):
                    grow(q, a + da + rnd.uniform(-0.2, 0.2), ln * 0.7, w * 0.62, depth - 1)
        grow((SOMA[0] + math.cos(a) * 0.05, SOMA[1] + math.sin(a) * 0.05), a, 0.07, 0.022, 2)
    tube(img, AXON, 0.02, (190, 150, 216), end_cut="none")
    end = AXON[-1]
    for k, a in enumerate((20, 45, 70, 95)):  # axon terminals with synaptic knobs
        ra = math.radians(a)
        q = (end[0] + math.cos(ra) * 0.09, end[1] + math.sin(ra) * 0.09)
        tube(img, [end, ((end[0] + q[0]) / 2, (end[1] + q[1]) / 2 + 0.01), q], 0.013, (190, 150, 216), end_cut="none", gloss=False)
        sphere(img, q, 0.017, (150, 100, 196))
    blob(img, _ellipse_pts(SOMA[0], SOMA[1], 0.075, 0.068, n=40, wobble=0.12, seed=2), col, smooth=False, gloss=0.3,
         texture=0.15)  # cell body
    sphere(img, SOMA, 0.028, (96, 60, 150))  # nucleus
    dot(img, (SOMA[0] - 0.007, SOMA[1] - 0.006), 0.009, (60, 30, 100))
    for seg in _myelin():  # myelin sheath (Schwann cells) with gaps = nodes of Ranvier
        tube(img, seg, 0.05, (244, 212, 132), end_cut="none")
        m = seg[3]
        dot(img, (m[0] + 0.004, m[1] - 0.012), 0.006, (200, 140, 60))


# ---------------------------------------------------------------- animal cell
CELL_MITO = [((0.72, 0.33), 0.5), ((0.3, 0.73), -0.3), ((0.76, 0.66), 1.2), ((0.27, 0.32), 2.2)]


def _mito(img, c, rot, col=(240, 136, 86)):
    blob(img, _ellipse_pts(c[0], c[1], 0.065, 0.03, rot=rot, n=36), col, smooth=False, gloss=0.35)
    ca, sa = math.cos(rot), math.sin(rot)
    pts = []
    for k in range(9):  # cristae
        u = -0.05 + k * 0.0125
        v = 0.016 if k % 2 else -0.016
        pts.append((c[0] + u * ca - v * sa, c[1] + u * sa + v * ca))
    strokes(img, pts, (190, 80, 50), 0.004, smooth=False)


def build_animal_cell(img):
    rnd = random.Random(8)
    outline = _ellipse_pts(0.5, 0.5, 0.42, 0.38, n=60, wobble=0.05, seed=4)
    blob(img, outline, (250, 214, 200), smooth=False, gloss=0.15, rim=0.35, outline=0.62, ow=0.008, alpha=0.96)  # membrane + cytoplasm
    for k in range(3):  # rough endoplasmic reticulum around the nucleus
        r = 0.17 + k * 0.035
        pts = [(0.46 + math.cos(a) * r * 1.05, 0.47 + math.sin(a) * r) for a in np.linspace(-1.2, 1.3, 12)]
        strokes(img, pts, (140, 160, 226), 0.014)
        for p in pts[1:-1:2]:
            dot(img, (p[0] + 0.012, p[1]), 0.005, (60, 70, 140))
    for k in range(4):  # golgi apparatus
        r = 0.07 - k * 0.012
        pts = [(0.73 + math.cos(a) * r, 0.5 + math.sin(a) * r * 1.6) for a in np.linspace(-1.0, 1.0, 9)]
        strokes(img, [(p[0] + k * 0.016, p[1]) for p in pts], (240, 186, 80), 0.012)
    for c, rot in CELL_MITO:
        _mito(img, c, rot)
    for c in ((0.33, 0.24), (0.62, 0.8), (0.18, 0.55)):  # lysosomes
        sphere(img, c, 0.022, (176, 220, 120))
    sphere(img, (0.28, 0.58), 0.035, (196, 222, 244))  # small vacuole
    for c, rot in (((0.6, 0.24), 0.3), ((0.63, 0.26), 1.8)):  # centrosome (pair of centrioles)
        blob(img, _ellipse_pts(c[0], c[1], 0.02, 0.008, rot=rot, n=20), (110, 160, 110), smooth=False, gloss=0.3)
    for _ in range(60):  # free ribosomes
        a, r = rnd.uniform(0, 6.28), rnd.uniform(0.2, 0.36)
        dot(img, (0.5 + math.cos(a) * r * 1.05, 0.5 + math.sin(a) * r * 0.95), 0.0045, (80, 80, 130))
    blob(img, _ellipse_pts(0.46, 0.47, 0.13, 0.12, n=48, wobble=0.03, seed=6), (176, 132, 214), smooth=False, gloss=0.3,
         texture=0.25, outline=0.5, ow=0.007)  # nucleus with its envelope
    sphere(img, (0.48, 0.45), 0.04, (110, 70, 160))  # nucleolus
    for _ in range(25):  # chromatin
        a, r = rnd.uniform(0, 6.28), rnd.uniform(0.02, 0.1)
        dot(img, (0.46 + math.cos(a) * r, 0.47 + math.sin(a) * r * 0.9), 0.004, (120, 80, 170), alpha=200)


# ---------------------------------------------------------------- plant cell
CHLOROPLASTS = [((0.22, 0.2), 0.3), ((0.5, 0.15), 0.0), ((0.78, 0.2), -0.4), ((0.84, 0.5), 1.4), ((0.8, 0.8), 0.5),
                ((0.5, 0.85), 0.0), ((0.2, 0.8), -0.5), ((0.17, 0.55), 1.5)]


def build_plant_cell(img):
    wall = [(0.08, 0.06), (0.92, 0.06), (0.92, 0.94), (0.08, 0.94)]
    S = img.width
    lay = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(lay).rounded_rectangle([0.07 * S, 0.05 * S, 0.93 * S, 0.95 * S], int(0.06 * S), fill=(255, 255, 255, 255))
    blob(img, wall, (120, 168, 78), mask=lay.getchannel("A"), gloss=0.2, rim=0.3, texture=0.2, outline=0)  # cell wall
    ImageDraw.Draw(img).rounded_rectangle([0.07 * S, 0.05 * S, 0.93 * S, 0.95 * S], int(0.06 * S), outline=(66, 100, 40, 255),
                                          width=max(1, int(S * 0.004)))
    lay = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(lay).rounded_rectangle([0.11 * S, 0.09 * S, 0.89 * S, 0.91 * S], int(0.045 * S), fill=(255, 255, 255, 255))
    blob(img, wall, (226, 242, 200), mask=lay.getchannel("A"), gloss=0.1, rim=0.25, outline=0)  # membrane + cytoplasm
    ImageDraw.Draw(img).rounded_rectangle([0.11 * S, 0.09 * S, 0.89 * S, 0.91 * S], int(0.045 * S), outline=(150, 120, 90, 255),
                                          width=max(1, int(S * 0.004)))
    vac = [(0.36, 0.28), (0.6, 0.25), (0.74, 0.32), (0.76, 0.55), (0.72, 0.74), (0.5, 0.78), (0.33, 0.72), (0.3, 0.5)]
    blob(img, vac, (196, 222, 246), gloss=0.35, rim=0.3, outline=0.6, ow=0.005, alpha=0.95)  # central vacuole
    for c, rot in CHLOROPLASTS:
        blob(img, _ellipse_pts(c[0], c[1], 0.055, 0.03, rot=rot, n=32), (70, 160, 70), smooth=False, gloss=0.35, texture=0.1)
        ca, sa = math.cos(rot), math.sin(rot)
        for u in (-0.03, -0.01, 0.01, 0.03):  # grana stacks
            dot(img, (c[0] + u * ca, c[1] + u * sa), 0.008, (30, 100, 40))
    _mito(img, (0.25, 0.65), 1.0)
    _mito(img, (0.66, 0.86), 0.2)
    blob(img, _ellipse_pts(0.23, 0.38, 0.075, 0.07, n=40, wobble=0.03, seed=3), (176, 132, 214), smooth=False, gloss=0.3,
         texture=0.25, outline=0.5, ow=0.006)  # nucleus pushed to the side by the vacuole
    sphere(img, (0.24, 0.37), 0.024, (110, 70, 160))


# ---------------------------------------------------------------- digestive system (front view)
OESOPHAGUS = [(0.5, 0.0), (0.51, 0.15), (0.57, 0.3)]
LIVER = [(0.16, 0.3), (0.3, 0.23), (0.48, 0.24), (0.6, 0.28), (0.56, 0.34), (0.42, 0.41), (0.28, 0.45), (0.17, 0.41)]
STOMACH = [(0.56, 0.28), (0.66, 0.26), (0.77, 0.3), (0.81, 0.39), (0.76, 0.48), (0.66, 0.53), (0.55, 0.54), (0.48, 0.51),
           (0.5, 0.47), (0.6, 0.45), (0.66, 0.39), (0.6, 0.33)]
PANCREAS = [(0.44, 0.53), (0.56, 0.55), (0.7, 0.53), (0.76, 0.55), (0.7, 0.58), (0.56, 0.59), (0.45, 0.58)]
COLON = [(0.29, 0.88), (0.27, 0.72), (0.27, 0.6), (0.38, 0.6), (0.5, 0.62), (0.62, 0.6), (0.74, 0.6), (0.75, 0.75),
         (0.74, 0.86), (0.64, 0.91), (0.55, 0.92), (0.53, 0.99)]
SMALL_INT = [(0.48, 0.52), (0.44, 0.58), (0.4, 0.66), (0.62, 0.66), (0.66, 0.71), (0.37, 0.71), (0.35, 0.76), (0.66, 0.76),
             (0.66, 0.81), (0.37, 0.81), (0.36, 0.86), (0.3, 0.86)]


def build_digestive(img):
    tube(img, COLON, 0.075, (222, 168, 136), end_cut="none")
    S = img.width
    P = _spline(COLON, closed=False, n=10)
    d = _arclen(P)
    for k in range(1, int(d[-1] / 0.035)):  # haustra (pouches) of the large intestine
        a, b = _at(P, d, k * 0.035 - 0.002), _at(P, d, k * 0.035 + 0.002)
        ux, uy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(ux, uy) or 1
        nx, ny = -uy / n * 0.034, ux / n * 0.034
        strokes(img, [(a[0] - nx, a[1] - ny), (a[0] + nx, a[1] + ny)], (170, 110, 90), 0.004, smooth=False, alpha=200)
    tube(img, [(0.28, 0.88), (0.29, 0.93), (0.31, 0.96)], 0.022, (222, 168, 136), end_cut="none")  # appendix
    tube(img, SMALL_INT, 0.045, (236, 160, 150), end_cut="none")
    blob(img, PANCREAS, (240, 200, 130), texture=0.3, gloss=0.2)
    tube(img, OESOPHAGUS, 0.045, (222, 140, 136), end_cut="start")
    blob(img, STOMACH, (230, 148, 140), texture=0.12, gloss=0.3, rim=0.45)
    strokes(img, [(0.6, 0.33), (0.7, 0.32), (0.76, 0.38), (0.72, 0.45), (0.62, 0.48)], (196, 110, 106), 0.004, alpha=150)  # rugae hint
    blob(img, LIVER, (140, 58, 46), texture=0.15, gloss=0.3, rim=0.45)
    blob(img, _ellipse_pts(0.33, 0.45, 0.028, 0.042, rot=0.3, n=30), (96, 150, 70), smooth=False, gloss=0.4)  # gall bladder
    del S


# ---------------------------------------------------------------- liver (front view)
LIVER = [(0.08, 0.38), (0.14, 0.26), (0.3, 0.18), (0.5, 0.17), (0.7, 0.2), (0.86, 0.26), (0.95, 0.32), (0.9, 0.38),
         (0.75, 0.45), (0.6, 0.52), (0.48, 0.6), (0.34, 0.66), (0.2, 0.66), (0.11, 0.58)]
LIVER_IVC = [(0.42, 0.02), (0.42, 0.3)]
LIVER_IVC_LOW = [(0.44, 0.98), (0.44, 0.6)]
PORTAL = [(0.58, 0.98), (0.56, 0.8), (0.52, 0.6)]
HEP_ARTERY = [(0.72, 0.98), (0.64, 0.8), (0.55, 0.6)]
BILE_DUCT = [(0.47, 0.6), (0.45, 0.72), (0.48, 0.84), (0.5, 0.98)]
GALL = (0.35, 0.68)


def build_liver(img):
    tube(img, LIVER_IVC, 0.07, (82, 98, 188), end_cut="start")
    tube(img, LIVER_IVC_LOW, 0.07, (82, 98, 188), end_cut="start")
    tube(img, PORTAL, 0.06, (118, 96, 176), end_cut="start")
    tube(img, HEP_ARTERY, 0.03, (206, 50, 56), end_cut="start")
    tube(img, [(0.39, 0.72), (0.45, 0.76)], 0.022, (92, 160, 76), end_cut="none", gloss=False)  # cystic duct
    tube(img, BILE_DUCT, 0.026, (92, 160, 76), end_cut="end")
    blob(img, _ellipse_pts(GALL[0], GALL[1], 0.045, 0.075, rot=0.4, n=32), (98, 156, 74), smooth=False, gloss=0.45)
    blob(img, LIVER, (150, 60, 48), texture=0.18, gloss=0.35, rim=0.45, seed=21)
    strokes(img, [(0.52, 0.17), (0.53, 0.3), (0.52, 0.45), (0.5, 0.58)], (110, 40, 34), 0.006, alpha=220)  # falciform ligament
    for path in ([(0.2, 0.3), (0.3, 0.42), (0.28, 0.55)], [(0.66, 0.26), (0.78, 0.32)], [(0.38, 0.25), (0.42, 0.42)]):
        strokes(img, path, (175, 82, 70), 0.004, alpha=150)  # surface veins


# ---------------------------------------------------------------- DNA (drawn every frame, it rotates)
DNA_BASES = "ATGCGATCCGTAAGCTTGCA"
DNA_COL = {"A": (66, 176, 90), "T": (226, 70, 70), "G": (250, 196, 40), "C": (64, 132, 230)}
DNA_PAIR = {"A": "T", "T": "A", "G": "C", "C": "G"}


def build_dna(img):
    return img


def _dna_y(i):
    return 0.06 + i * (0.88 / (len(DNA_BASES) - 1))


def draw_dna(c, U, size, t):
    rot = t * 0.9
    amp = 0.17
    turn = 0.44
    pts = []
    for i, b in enumerate(DNA_BASES):
        y = _dna_y(i)
        ph = 2 * math.pi * y / turn + rot
        pts.append((y, ph, b))
    strand = []
    for j in range(161):
        y = 0.06 + j * 0.88 / 160
        ph = 2 * math.pi * y / turn + rot
        strand.append((y, ph))
    w = size * 0.022
    cols = [(232, 130, 40), (120, 80, 200)]

    def seg_draw(front):
        for s_i, off in enumerate((0, math.pi)):
            for (y0, p0), (y1, p1) in zip(strand, strand[1:]):
                z = math.cos(p0 + off)
                if (z >= 0) != front:
                    continue
                a = U((0.5 + amp * math.sin(p0 + off), y0))
                b = U((0.5 + amp * math.sin(p1 + off), y1))
                c.line([a, b], shade(cols[s_i], 0.75 + 0.3 * z) + (255,), w * (0.8 + 0.25 * z))

    seg_draw(False)
    for y, ph, b in pts:  # base pairs: two coloured halves meeting in the middle (hydrogen bonds)
        x1, x2 = 0.5 + amp * math.sin(ph), 0.5 + amp * math.sin(ph + math.pi)
        z = math.cos(ph)
        k = 0.8 + 0.2 * abs(z)
        A, M, B = U((x1, y)), U((0.5, y)), U((x2, y))
        c.line([A, M], shade(DNA_COL[b], k) + (255,), w * 0.7)
        c.line([M, B], shade(DNA_COL[DNA_PAIR[b]], k) + (255,), w * 0.7)
        c.circle(M, w * 0.18, (255, 255, 255, 200))
    seg_draw(True)
    for y, ph, _ in pts:  # phosphate groups on the backbones
        for off, col in ((0, cols[0]), (math.pi, cols[1])):
            z = math.cos(ph + off)
            p = U((0.5 + amp * math.sin(ph + off), y))
            r = w * (0.62 + 0.18 * z)
            c.circle(p, r, shade(col, 0.85 + 0.25 * z) + (255,), outline=shade(col, 0.5) + (255,), w=1.2)
            c.circle((p[0] - r * 0.3, p[1] - r * 0.3), r * 0.35, (255, 255, 255, 140))


def _dna_anchor(i, side):
    """Label anchor on base pair i: 'l'/'r' half, or the backbone."""
    def f(t):
        ph = 2 * math.pi * _dna_y(i) / 0.44 + t * 0.9
        x1 = 0.5 + 0.17 * math.sin(ph)
        if side == "bb":
            return (x1, _dna_y(i))
        x2 = 1 - x1
        return ((x1 + 0.5) / 2 if side == "l" else (x2 + 0.5) / 2, _dna_y(i))
    return f


# ---------------------------------------------------------------- registry
ORGANS = {
    "heart": dict(
        build=build_heart, motion="beat",
        aliases=["human heart", "cardiac", "circulatory system", "blood circulation", "double circulation"],
        parts=[
            ("right atrium", ["right atrium", "right auricle"], (0.33, 0.5), HEART_RA),
            ("right ventricle", ["right ventricle"], (0.43, 0.7), HEART_RV),
            ("left atrium", ["left atrium", "left auricle"], (0.67, 0.47), HEART_LA),
            ("left ventricle", ["left ventricle"], (0.65, 0.72), HEART_LV),
            ("aorta", ["aorta"], (0.71, 0.18), ("path", HEART_AORTA, 0.085)),
            ("pulmonary artery", ["pulmonary arter", "pulmonary trunk"], (0.8, 0.25), ("path", HEART_PA, 0.07)),
            ("pulmonary veins", ["pulmonary vein"], (0.9, 0.44), ("path", HEART_PV1, 0.05)),
            ("vena cava", ["vena cava", "venae cavae", "superior vena", "inferior vena"], (0.36, 0.12), ("path", HEART_SVC, 0.075)),
            ("septum", ["septum"], (0.535, 0.7), ("path", HEART_SEPTUM, 0.03)),
            ("tricuspid valve", ["tricuspid"], (0.35, 0.61), None),
            ("bicuspid (mitral) valve", ["bicuspid", "mitral"], (0.66, 0.57), None),
            ("aortic valve", ["aortic valve", "semilunar"], (0.53, 0.47), None),
        ],
        groups={"atria": ["right atrium", "left atrium"], "auricles": ["right atrium", "left atrium"],
                "ventricles": ["right ventricle", "left ventricle"], "chambers": ["right atrium", "right ventricle", "left atrium", "left ventricle"],
                "valves": ["tricuspid valve", "bicuspid (mitral) valve", "aortic valve"],
                "lungs": ["pulmonary artery", "pulmonary veins"], "body": ["aorta", "vena cava"]},
        default=["right atrium", "right ventricle", "left atrium", "left ventricle", "aorta", "vena cava"],
        flows=[  # deoxygenated blood in blue, oxygenated in red
            dict(style="cells", col=BLOOD_BLUE, path=HEART_SVC[:2] + [(0.34, 0.44), (0.33, 0.52), (0.36, 0.62), (0.44, 0.7), (0.48, 0.62),
                                                                    (0.47, 0.48), (0.49, 0.36), (0.57, 0.29), (0.7, 0.26), (0.87, 0.25)]),
            dict(style="cells", col=BLOOD_BLUE, path=HEART_IVC[:2] + [(0.32, 0.6), (0.36, 0.64), (0.43, 0.72), (0.48, 0.62), (0.47, 0.48),
                                                                    (0.49, 0.36), (0.52, 0.3), (0.42, 0.27), (0.16, 0.27)]),
            dict(style="cells", col=BLOOD_RED, path=[(0.95, 0.38), (0.84, 0.39), (0.7, 0.46), (0.65, 0.52), (0.66, 0.62), (0.65, 0.77),
                                                     (0.58, 0.7), (0.55, 0.56), (0.53, 0.44), (0.51, 0.27), (0.55, 0.15), (0.64, 0.12),
                                                     (0.71, 0.17), (0.74, 0.27), (0.75, 0.37)]),
        ],
    ),
    "lungs": dict(
        build=build_lungs, motion="breathe",
        aliases=["respiratory system", "respiration in humans", "human respiratory", "breathing system"],
        parts=[
            ("trachea", ["trachea", "windpipe", "wind pipe"], (0.5, 0.14), ("path", TRACHEA, 0.075)),
            ("bronchi", ["bronchus", "bronchi "], (0.41, 0.4), ("path", BRONCHUS_R, 0.05)),
            ("bronchioles", ["bronchiole"], (0.68, 0.55), None),
            ("alveoli", ["alveol", "air sac"], ALVEOLI_AT, ("circle", 0.06)),
            ("right lung", ["right lung"], (0.25, 0.62), LUNG_R),
            ("left lung", ["left lung"], (0.76, 0.66), LUNG_L),
            ("diaphragm", ["diaphragm"], (0.5, 0.905), ("path", DIAPHRAGM, 0.045)),
            ("larynx", ["larynx", "voice box"], (0.5, 0.04), None),
        ],
        groups={"lungs": ["right lung", "left lung"], "airway": ["trachea", "bronchi", "bronchioles"]},
        default=["trachea", "bronchi", "bronchioles", "alveoli", "right lung", "diaphragm"],
        flows=[dict(style="air", col=(150, 210, 255), path=TRACHEA + BRONCHUS_R[1:] + [(0.31, 0.56), ALVEOLI_AT]),
               dict(style="air", col=(150, 210, 255), path=TRACHEA + BRONCHUS_L[1:] + [(0.68, 0.56), (0.73, 0.72)])],
    ),
    "brain": dict(
        build=build_brain, motion="none",
        aliases=["human brain", "nervous system", "cerebrum", "central nervous"],
        parts=[
            ("cerebrum", ["cerebrum", "cerebral"], (0.55, 0.22), CEREBRUM),
            ("frontal lobe", ["frontal"], (0.25, 0.35), LOBES["frontal lobe"]),
            ("parietal lobe", ["parietal"], (0.62, 0.25), LOBES["parietal lobe"]),
            ("temporal lobe", ["temporal"], (0.48, 0.58), LOBES["temporal lobe"]),
            ("occipital lobe", ["occipital"], (0.85, 0.45), LOBES["occipital lobe"]),
            ("cerebellum", ["cerebellum", "little brain"], (0.78, 0.7), CEREBELLUM),
            ("brain stem", ["brain stem", "brainstem", "medulla", "pons"], (0.6, 0.78), ("path", BRAINSTEM, 0.085)),
            ("spinal cord", ["spinal cord"], (0.585, 0.93), None),
        ],
        groups={"lobes": ["frontal lobe", "parietal lobe", "temporal lobe", "occipital lobe"],
                "forebrain": ["cerebrum"], "hindbrain": ["cerebellum", "brain stem"]},
        default=["cerebrum", "frontal lobe", "parietal lobe", "temporal lobe", "occipital lobe", "cerebellum", "brain stem"],
        flows=[dict(style="spark", col=(255, 236, 120), path=p) for p in (
            [(0.2, 0.45), (0.3, 0.3), (0.45, 0.2), (0.6, 0.18)], [(0.75, 0.25), (0.7, 0.4), (0.55, 0.5), (0.4, 0.55)],
            [(0.35, 0.2), (0.4, 0.35), (0.6, 0.35), (0.8, 0.4)], [(0.6, 0.95), (0.6, 0.66), (0.5, 0.5), (0.3, 0.4)])],
    ),
    "eye": dict(
        build=build_eye, motion="none",
        aliases=["human eye", "eyes", "eyeball", "eye ball"],
        parts=[
            ("cornea", ["cornea"], (0.19, 0.42), None),
            ("iris", ["iris"], (0.28, 0.37), ("circle", 0.04)),
            ("pupil", ["pupil"], (0.275, 0.5), ("circle", 0.035)),
            ("lens", ["lens", "crystalline"], (0.325, 0.5), _ellipse_pts(0.325, 0.5, 0.04, 0.095, n=24)),
            ("ciliary muscles", ["ciliary"], (0.33, 0.715), ("circle", 0.035)),
            ("aqueous humour", ["aqueous"], (0.24, 0.6), None),
            ("vitreous humour", ["vitreous"], (0.56, 0.62), None),
            ("retina", ["retina"], (0.6, 0.235), None),
            ("choroid", ["choroid"], (0.73, 0.27), None),
            ("sclera", ["sclera"], (0.5, 0.2), None),
            ("fovea (yellow spot)", ["fovea", "yellow spot", "macula"], (0.845, 0.46), ("circle", 0.03)),
            ("blind spot", ["blind spot", "optic disc"], (0.83, 0.585), ("circle", 0.03)),
            ("optic nerve", ["optic nerve"], (0.92, 0.62), ("path", [(0.82, 0.58), (0.9, 0.61), (0.98, 0.64)], 0.09)),
        ],
        groups={"humour": ["aqueous humour", "vitreous humour"]},
        default=["cornea", "iris", "pupil", "lens", "retina", "optic nerve"],
        flows=[dict(style="light", col=(255, 214, 60), path=[(0.0, y0), (0.2, y1), (0.33, y2), (0.845, 0.46)])
               for y0, y1, y2 in ((0.41, 0.43, 0.455), (0.5, 0.5, 0.5), (0.59, 0.57, 0.545))],
    ),
    "kidney": dict(
        build=build_kidney, motion="none",
        aliases=["excretory system", "nephron", "nephrons", "urinary system", "excretion in humans"],
        parts=[
            ("renal cortex", ["cortex"], (0.75, 0.25), None),
            ("medulla (pyramids)", ["medulla", "pyramid"], (0.7, 0.5), None),
            ("renal pelvis", ["pelvis", "calyx", "calyces"], (0.51, 0.5), None),
            ("ureter", ["ureter"], (0.42, 0.88), ("path", [(0.44, 0.58), (0.4, 0.75), (0.43, 0.98)], 0.04)),
            ("renal artery", ["renal artery", "artery"], (0.14, 0.41), ("path", [(0.02, 0.4), (0.25, 0.42), (0.44, 0.46)], 0.045)),
            ("renal vein", ["renal vein", "vein"], (0.14, 0.53), ("path", [(0.02, 0.52), (0.25, 0.53), (0.44, 0.53)], 0.055)),
            ("capsule", ["capsule"], (0.6, 0.095), None),
            ("nephrons (filter units)", ["nephron", "glomerul", "bowman", "filter"], (0.79, 0.62), None),
        ],
        groups={"blood vessels": ["renal artery", "renal vein"]},
        default=["renal cortex", "medulla (pyramids)", "renal pelvis", "ureter", "renal artery", "renal vein"],
        flows=[dict(style="cells", col=BLOOD_RED, path=[(0.02, 0.4), (0.25, 0.42), (0.44, 0.46)], spacing=0.05),
               dict(style="cells", col=BLOOD_BLUE, path=[(0.44, 0.53), (0.25, 0.53), (0.02, 0.52)], spacing=0.05),
               dict(style="drops", col=(240, 210, 70), path=[(0.5, 0.55), (0.44, 0.6), (0.4, 0.75), (0.43, 0.98)], spacing=0.09)],
    ),
    "neuron": dict(
        build=build_neuron, motion="none",
        aliases=["neurons", "nerve cell", "nerve cells", "neurone", "nerve impulse", "nerve fibre", "nerve fiber", "synapse"],
        parts=[
            ("dendrites", ["dendrite"], (0.1, 0.22), None),
            ("cell body", ["cell body", "cyton", "soma"], (0.24, 0.24), _ellipse_pts(0.21, 0.3, 0.08, 0.075, n=24)),
            ("nucleus", ["nucleus"], (0.21, 0.3), ("circle", 0.03)),
            ("axon", ["axon"], (0.45, 0.47), ("path", AXON, 0.022)),
            ("myelin sheath", ["myelin", "schwann"], (0.6, 0.6), None),
            ("node of Ranvier", ["ranvier", "node"], (0.354, 0.43), ("circle", 0.02)),
            ("axon terminals", ["axon terminal", "nerve ending", "synap", "terminal"], (0.86, 0.86), ("circle", 0.07)),
        ],
        groups={},
        default=["dendrites", "cell body", "nucleus", "axon", "myelin sheath", "axon terminals"],
        flows=[dict(style="spark", col=(255, 236, 90), path=[(0.17, 0.12), SOMA] + AXON + [(0.86, 0.85)], speed=0.35)],
    ),
    "animal cell": dict(
        build=build_animal_cell, motion="none",
        aliases=["cell", "cells", "human cell", "cell structure", "eukaryotic cell", "cell organelles", "animal cells"],
        parts=[
            ("cell membrane", ["cell membrane", "plasma membrane"], (0.86, 0.6), None),
            ("cytoplasm", ["cytoplasm"], (0.42, 0.79), None),
            ("nucleus", ["nucleus"], (0.43, 0.5), _ellipse_pts(0.46, 0.47, 0.13, 0.12, n=24)),
            ("nucleolus", ["nucleolus"], (0.48, 0.45), ("circle", 0.045)),
            ("mitochondria", ["mitochondri", "powerhouse"], CELL_MITO[0][0], ("circle", 0.07)),
            ("endoplasmic reticulum", ["endoplasmic", "reticulum"], (0.64, 0.38), None),
            ("golgi apparatus", ["golgi"], (0.76, 0.5), ("circle", 0.07)),
            ("ribosomes", ["ribosome"], (0.66, 0.72), None),
            ("lysosome", ["lysosome", "suicide bag"], (0.33, 0.24), ("circle", 0.03)),
            ("vacuole", ["vacuole"], (0.28, 0.58), ("circle", 0.04)),
            ("centrosome", ["centrosome", "centriole"], (0.615, 0.25), ("circle", 0.03)),
        ],
        groups={"organelles": ["nucleus", "mitochondria", "endoplasmic reticulum", "golgi apparatus", "ribosomes"]},
        default=["cell membrane", "cytoplasm", "nucleus", "mitochondria", "endoplasmic reticulum", "golgi apparatus", "lysosome"],
        flows=[dict(style="drift", col=(120, 110, 170), path=_ellipse_pts(0.5, 0.5, 0.33, 0.3, n=24), spacing=0.05, speed=0.03)],
    ),
    "plant cell": dict(
        build=build_plant_cell, motion="none",
        aliases=["plant cells", "leaf cell", "cell wall"],
        parts=[
            ("cell wall", ["cell wall", "cellulose"], (0.92, 0.35), None),
            ("cell membrane", ["cell membrane", "plasma membrane"], (0.89, 0.66), None),
            ("cytoplasm", ["cytoplasm"], (0.35, 0.86), None),
            ("vacuole", ["vacuole", "tonoplast", "cell sap"], (0.55, 0.52), ("circle", 0.2)),
            ("chloroplast", ["chloroplast", "chlorophyll"], CHLOROPLASTS[2][0], ("circle", 0.06)),
            ("nucleus", ["nucleus"], (0.23, 0.38), ("circle", 0.075)),
            ("mitochondria", ["mitochondri"], (0.25, 0.65), ("circle", 0.06)),
        ],
        groups={"organelles": ["nucleus", "chloroplast", "mitochondria", "vacuole"]},
        default=["cell wall", "cell membrane", "cytoplasm", "vacuole", "chloroplast", "nucleus", "mitochondria"],
        flows=[dict(style="drift", col=(60, 140, 60), path=[(0.18, 0.16), (0.82, 0.16), (0.84, 0.84), (0.16, 0.84), (0.18, 0.16)],
                    spacing=0.07, speed=0.03)],
    ),
    "digestive system": dict(
        build=build_digestive, motion="none",
        aliases=["digestion", "alimentary canal", "stomach", "intestine", "intestines", "small intestine", "large intestine",
                 "human digestive", "nutrition in humans", "digestive tract"],
        parts=[
            ("oesophagus", ["oesophagus", "esophagus", "food pipe", "gullet"], (0.51, 0.13), ("path", OESOPHAGUS, 0.045)),
            ("liver", ["liver", "bile"], (0.28, 0.33), LIVER),
            ("gall bladder", ["gall bladder", "gallbladder"], (0.33, 0.46), ("circle", 0.04)),
            ("stomach", ["stomach", "gastric"], (0.72, 0.37), STOMACH),
            ("pancreas", ["pancrea"], (0.66, 0.56), PANCREAS),
            ("small intestine", ["small intestine", "villi", "duodenum", "ileum"], (0.52, 0.73), ("path", SMALL_INT, 0.045)),
            ("large intestine", ["large intestine", "colon"], (0.75, 0.74), ("path", COLON, 0.075)),
            ("appendix", ["appendix"], (0.3, 0.94), ("circle", 0.03)),
            ("rectum and anus", ["rectum", "anus"], (0.54, 0.96), None),
        ],
        groups={"intestines": ["small intestine", "large intestine"], "glands": ["liver", "pancreas"]},
        default=["oesophagus", "liver", "stomach", "pancreas", "small intestine", "large intestine"],
        flows=[dict(style="food", col=(196, 150, 70), path=OESOPHAGUS + [(0.64, 0.36), (0.7, 0.42), (0.6, 0.49), (0.5, 0.5)]
                    + SMALL_INT[1:] + COLON[1:], spacing=0.16, speed=0.06)],
    ),
    "liver": dict(
        build=build_liver, motion="none",
        aliases=["human liver", "hepatic", "livers"],
        parts=[
            ("right lobe", ["right lobe"], (0.24, 0.42), [(0.08, 0.38), (0.14, 0.26), (0.3, 0.18), (0.52, 0.17), (0.5, 0.58),
                                                         (0.34, 0.66), (0.2, 0.66), (0.11, 0.58)]),
            ("left lobe", ["left lobe"], (0.74, 0.3), [(0.52, 0.17), (0.7, 0.2), (0.86, 0.26), (0.95, 0.32), (0.9, 0.38),
                                                       (0.75, 0.45), (0.6, 0.52), (0.5, 0.58)]),
            ("gall bladder", ["gall bladder", "gallbladder"], GALL, ("circle", 0.06)),
            ("bile duct", ["bile duct", "duct"], (0.49, 0.9), ("path", BILE_DUCT, 0.026)),
            ("hepatic portal vein", ["portal vein", "portal"], (0.57, 0.86), ("path", PORTAL, 0.06)),
            ("hepatic artery", ["hepatic artery"], (0.69, 0.92), ("path", HEP_ARTERY, 0.03)),
            ("inferior vena cava", ["vena cava"], (0.42, 0.08), ("path", LIVER_IVC, 0.07)),
            ("falciform ligament", ["falciform"], (0.53, 0.3), None),
        ],
        groups={"lobes": ["right lobe", "left lobe"], "bile": ["gall bladder", "bile duct"]},
        default=["right lobe", "left lobe", "gall bladder", "bile duct", "hepatic portal vein", "hepatic artery", "inferior vena cava"],
        flows=[dict(style="cells", col=(118, 96, 176), path=PORTAL, spacing=0.05),
               dict(style="cells", col=BLOOD_RED, path=HEP_ARTERY, spacing=0.05),
               dict(style="cells", col=BLOOD_BLUE, path=[(0.42, 0.3), (0.42, 0.02)], spacing=0.05),
               dict(style="drops", col=(120, 190, 80), path=BILE_DUCT, spacing=0.07)],
    ),
    "dna": dict(
        build=build_dna, draw=draw_dna, motion="none",
        aliases=["double helix", "deoxyribonucleic acid", "gene", "genes", "chromosome", "chromosomes", "heredity", "genetic material"],
        parts=[
            ("sugar-phosphate backbone", ["backbone", "sugar", "phosphate"], _dna_anchor(13, "bb"), None),
            ("base pair", ["base pair", "nitrogen base", "nitrogenous", "bases"], (0.5, _dna_y(16)), None),
            ("adenine (A)", ["adenine"], _dna_anchor(5, "l"), None),
            ("thymine (T)", ["thymine"], _dna_anchor(5, "r"), None),
            ("guanine (G)", ["guanine"], _dna_anchor(9, "l"), None),
            ("cytosine (C)", ["cytosine"], _dna_anchor(9, "r"), None),
            ("hydrogen bonds", ["hydrogen bond"], (0.5, _dna_y(2)), None),
        ],
        groups={},
        default=["sugar-phosphate backbone", "base pair", "adenine (A)", "thymine (T)", "guanine (G)", "cytosine (C)"],
        flows=[],
    ),
}


def organ_names():
    return sorted(ORGANS)


NOT_BIOLOGY = ("neural net", "artificial neur", "solar cell", "dry cell", "fuel cell", "electrochemical", "galvanic",
               "voltaic", "battery", "cell phone", "mobile phone", "cell tower", "photo cell", "photocell", "load cell",
               "memory cell", "spreadsheet", "storage cell", "excel cell")


def _not_biology(text):
    t = _words(text)
    return any(" " + p in t for p in NOT_BIOLOGY)


def _words(text):
    return " " + re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()) + " "


def find_organ(text):
    """The organ mentioned first in a text ('the human heart pumps ...' -> 'heart'), or None."""
    t = _words(text)
    best = None
    for key, o in ORGANS.items():
        for w in {key, key + "s", key.rstrip("s")} | set(o["aliases"]):
            p = t.find(" " + w + " ")
            if p >= 0 and (best is None or p < best[0]):
                best = (p, key)
    return best[1] if best else None


def organ_in(text):
    """The organ a biology text is about; None for look-alike words in other subjects ('neural network', 'solar cell')."""
    return None if _not_biology(text) else find_organ(text)


def resolve_organ(name):
    """Map a free-form name ('human heart', 'lung', 'nerve_cell') to an organ key, or None ('solar_cell' -> None)."""
    t = _words(name)
    if not t.strip() or _not_biology(t):
        return None
    return find_organ(t)


def default_parts(organ):
    return list(ORGANS[organ]["default"])


def part_names(organ):
    return [p[0] for p in ORGANS[organ]["parts"]]


def match_parts(organ, text, groups=True):
    """Parts named in a piece of text, in the order they are mentioned (group words like 'atria' expand)."""
    o = ORGANS[organ]
    t = " " + str(text).lower().replace("-", " ") + " "
    hits = []
    for name, words, _, _ in o["parts"]:
        pos = [t.find(w) for w in words if t.find(w) >= 0]
        if pos:
            hits.append((min(pos), name))
    named = {n for _, n in hits}
    for g, members in (o.get("groups", {}) if groups else {}).items():
        p = t.find(g)
        if p >= 0:
            for j, m in enumerate(members):
                if m not in named:
                    hits.append((p + j * 0.01, m))
                    named.add(m)
    return [n for _, n in sorted(hits)]


# ====================================================================== rendering
_BASE = {}
_SCALED = {}
_HL = {}


def _base(organ, S):
    key = (organ, S)
    if key not in _BASE:
        img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        ORGANS[organ]["build"](img)
        _BASE[key] = img
        _SCALED.clear()
    return _BASE[key]


def _scaled(organ, S, k):
    k = round(k / 0.004) * 0.004
    if abs(k - 1) < 1e-6:
        return _base(organ, S)
    key = (organ, S, k)
    if key not in _SCALED:
        if len(_SCALED) > 24:
            _SCALED.clear()
        b = _base(organ, S)
        _SCALED[key] = b.resize((max(1, int(S * k)), max(1, int(S * k))), Image.BILINEAR)
    return _SCALED[key]


def _highlight(organ, part, S):
    """Yellow tint over one part, clipped to the drawing (None for organs drawn every frame)."""
    key = (organ, part, S)
    if key not in _HL:
        spec = next((p for p in ORGANS[organ]["parts"] if p[0] == part), None)
        base = _base(organ, S).getchannel("A")
        if spec is None or callable(spec[2]) or not base.getbbox():
            _HL[key] = None
            return None
        m = Image.new("L", (S, S), 0)
        geo = spec[3]
        d = ImageDraw.Draw(m)
        if isinstance(geo, tuple) and geo[0] == "path":
            d.line(_px(_spline(geo[1], closed=False), S), fill=255, width=int(geo[2] * S * 1.05), joint="curve")
        elif isinstance(geo, list):
            d.polygon(_px(_spline(geo), S), fill=255)
        else:
            x, y = spec[2]
            r = (geo[1] if isinstance(geo, tuple) else 0.035) * S
            d.ellipse([x * S - r, y * S - r, x * S + r, y * S + r], fill=255)
        alpha = np.asarray(m, np.float32) * (np.asarray(base, np.float32) / 255)
        glow = np.asarray(Image.fromarray(alpha.astype(np.uint8)).filter(ImageFilter.GaussianBlur(S * 0.012)), np.float32)
        a = np.clip(alpha * 0.42 + np.clip(glow - alpha, 0, 255) * 1.6, 0, 255)
        out = np.zeros((S, S, 4), np.uint8)
        out[..., 0], out[..., 1], out[..., 2] = 255, 226, 60
        out[..., 3] = a.astype(np.uint8)
        _HL[key] = Image.fromarray(out, "RGBA")
    return _HL[key]


def _beat(t):
    """Lub-dub: two quick contractions every 0.9 s."""
    ph = t % 0.9
    return 0.03 * math.exp(-((ph - 0.08) / 0.05) ** 2) + 0.018 * math.exp(-((ph - 0.3) / 0.06) ** 2)


def _breath(t):
    """0 (breathed out) .. 1 (breathed in), one breath every 3.2 s."""
    return 0.5 - 0.5 * math.cos(t * 2 * math.pi / 3.2)


def _motion(o, t):
    m = o["motion"]
    if m == "beat":
        return 1 - _beat(t) * 0.8
    if m == "breathe":
        return 0.975 + 0.05 * _breath(t)
    return 1.0


def _label_layout(items, top, bottom, gap):
    """Spread label y positions (sorted) so they do not overlap, keeping them near their anchors."""
    ys = [y for y, _ in items]
    for _ in range(40):
        moved = False
        for i in range(1, len(ys)):
            if ys[i] - ys[i - 1] < gap:
                push = (gap - (ys[i] - ys[i - 1])) / 2
                ys[i - 1] -= push
                ys[i] += push
                moved = True
        ys = [min(bottom, max(top, y)) for y in ys]
        if not moved:
            break
    return ys


def layout_size(el, H, W):
    """(drawing box side, label column width) in output pixels; shared with the schema's footprint estimate."""
    side = not 0.32 < el["pos"][0] < 0.68
    return H * (0.56 if side else 0.66), (0.2 * W if el.get("labels") else 0)


def draw_anatomy(c, el, st, ctx):
    W, H = ctx["W"], ctx["H"]
    organ = el["name"]
    o = ORGANS[organ]
    side = not 0.32 < el["pos"][0] < 0.68
    box = H * (0.56 if side else 0.66) * st["scale"]
    labels = el.get("labels", [])
    px = 0.029 * H
    lab_w = max([c.tlen(l, px) for l in labels] + [0]) + px * 1.4
    half = box / 2 + (lab_w + 0.03 * W if labels else 0)
    cx = min(W * 0.97 - half, max(W * 0.03 + half, st["x"])) if 2 * half < W * 0.94 else W / 2
    cy = st["y"]
    S = int(box * c.ss)
    if S < 8:
        return
    t = st["t"]
    k = _motion(o, t)
    im = _scaled(organ, S, k)
    c.paste_native(im, (cx, cy))
    x0, y0 = cx - box * k / 2, cy - box * k / 2

    def U(p):
        return (x0 + p[0] * box * k, y0 + p[1] * box * k)

    if o.get("draw"):  # organs drawn fresh every frame (rotating DNA)
        o["draw"](c, U, box * k, t)
    hl = el.get("highlight")
    if hl:
        h = _highlight(organ, hl, S)
        if h is not None:
            if abs(k - 1) > 1e-6:
                h = h.resize(im.size, Image.BILINEAR)
            c.paste_native(h, (cx, cy))
    _animate(c, el, o, U, box * k, t)

    # labels: one by one, left column for parts on the left half, right column for the rest
    if not labels:
        return
    parts = {p[0]: p for p in o["parts"]}

    def anchor(name):
        a = parts[name][2]
        return a(t) if callable(a) else a

    n = len(labels)
    shown = labels[:max(0, min(n, int(st["reveal"] * (n + 0.999))))] if st["reveal"] < 1 else labels
    if not shown:
        return
    gap = px * 1.75
    cols = {"l": [], "r": []}
    for name in shown:
        cols["l" if anchor(name)[0] < 0.5 else "r"].append((U(anchor(name))[1], name))
    for a, b in (("l", "r"), ("r", "l")):  # balance: move the most central items out of a crowded column
        while len(cols[a]) > len(cols[b]) + 2:
            mv = min(cols[a], key=lambda it: abs(anchor(it[1])[0] - 0.5))
            cols[a].remove(mv)
            cols[b].append(mv)
    light = ctx["text"][0] < 128
    pill = (255, 255, 255, 228) if light else (20, 22, 32, 215)
    ink = (30, 32, 44) if light else (245, 245, 250)
    line_c = (60, 64, 80, 220) if light else (230, 232, 240, 220)
    for side_k, items in cols.items():
        if not items:
            continue
        items.sort()
        ys = _label_layout(items, y0 + px, y0 + box * k - px, gap)
        for (_, name), ly in zip(items, ys):
            ax, ay = U(anchor(name))
            tw = c.tlen(name, px)
            if side_k == "l":
                lx = x0 - 0.02 * W
                tx0, tx1 = lx - tw - px * 0.9, lx
                ex = min(x0 + box * k * 0.06, ax)
            else:
                lx = x0 + box * k + 0.02 * W
                tx0, tx1 = lx, lx + tw + px * 0.9
                ex = max(x0 + box * k * 0.94, ax)
            c.line([(ax, ay), (ex, ly), (lx, ly)], line_c, 2)
            c.circle((ax, ay), 4.5, (255, 255, 255), outline=(30, 30, 40), w=1.5)
            is_hl = name == hl
            c.rrect([tx0, ly - px * 0.78, tx1, ly + px * 0.78], px * 0.4, fill=(255, 214, 60, 240) if is_hl else pill,
                    outline=(60, 64, 80, 120) if light else None, w=1)
            c.text(((tx0 + tx1) / 2, ly), name, px, (30, 30, 40) if is_hl else ink, anchor="mm")


def _animate(c, el, o, U, size, t):
    """Moving things inside the organ: blood cells, air, nerve impulses, light rays, food, urine."""
    if not o.get("flows"):
        return
    if "_flows" not in el:
        el["_flows"] = []
        for f in o["flows"]:
            P = _spline(f["path"], closed=False, n=8)
            el["_flows"].append((f, P, _arclen(P)))
    for f, P, d in el["_flows"]:
        style, col, L = f["style"], tuple(f["col"]), d[-1]
        spacing = f.get("spacing", 0.06)
        if style == "light":  # ray drawn up to the photon front, photons running along it
            front = min(L, t * 0.5)
            pts = [U(_at(P, d, s)) for s in np.linspace(0, front, 40)]
            if len(pts) > 1:
                c.line(pts, col + (150,), max(2, size * 0.006))
            for j in range(int(front / 0.08)):
                s = (j * 0.08 + t * 0.25) % max(0.01, front)
                c.circle(U(_at(P, d, s)), max(2.5, size * 0.007), (255, 250, 210, 240))
            continue
        if style == "spark":  # one impulse with a fading tail, repeating
            speed = f.get("speed", 0.3)
            head = (t * speed + f["path"][0][0]) % (L + 0.3)
            for j in range(10):
                s = head - j * 0.012
                if 0 <= s <= L:
                    r = max(2.0, size * (0.009 - j * 0.0007))
                    c.circle(U(_at(P, d, s)), r * 2.2, col + (int(60 - j * 5),))
                    c.circle(U(_at(P, d, s)), r, col + (int(250 - j * 22),))
            continue
        if style == "air":  # air moves in while breathing in, out while breathing out
            shift = _breath(t) * 0.3
            r = max(2.5, size * 0.008)
            for j in range(int(L / spacing)):
                s = j * spacing + shift
                if s <= L:
                    c.circle(U(_at(P, d, s)), r, col + (220,), outline=(255, 255, 255, 220), w=1)
            continue
        speed = f.get("speed", 0.16 * (1 + 4 * _beat(t)) if o["motion"] == "beat" else 0.12)
        r = max(3.0, size * {"food": 0.015, "drops": 0.011, "drift": 0.006}.get(style, 0.011))
        for j in range(int(L / spacing)):
            s = (j * spacing + t * speed) % L
            x, y = U(_at(P, d, s))
            if style == "food":
                c.ellipse([x - r * 1.2, y - r * 0.85, x + r * 1.2, y + r * 0.85], col + (240,), outline=shade(col, 0.6) + (255,), w=1.5)
            elif style == "drift":
                c.circle((x, y), r, col + (150,))
            else:
                c.circle((x, y), r, col + (235,), outline=shade(col, 0.55) + (255,), w=1.2)
                c.circle((x - r * 0.3, y - r * 0.3), r * 0.35, (255, 255, 255, 150))
