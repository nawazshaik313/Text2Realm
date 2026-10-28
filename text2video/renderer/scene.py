"""Turns one normalised scene (+ time t) into a video frame."""
import math
from PIL import Image
from .canvas import Canvas, rgb
from . import backgrounds as bgs
from .elements import DRAW
from .study import prepare as prepare_study

ENTRANCES = ["fade_in", "pop", "slide_left", "slide_right", "slide_up", "slide_down", "grow", "type", "draw", "none"]
LOOPS = ["none", "bounce", "float", "pulse", "spin", "sway", "shake"]
ALWAYS_REVEAL = {"flow", "chart", "arrow", "counter", "code", "network", "graph", "shape", "circuit", "anatomy"}


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_out_cubic(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_out_back(x):
    x = clamp(x)
    c1 = 1.70158
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


def reveal_duration(el):
    t = el["type"]
    if t == "flow":
        return 0.55 * len(el["steps"]) + 0.3
    if t == "chart":
        return 1.4
    if t == "arrow":
        return 0.8
    if t == "counter":
        return 1.6
    if t == "bullets":
        return 0.7 * len(el["items"])
    if t == "graph":
        return 2.2
    if t in ("shape", "circuit"):
        return 1.6
    if t == "network":
        return 0.45 * len(el["layers"]) + 0.3
    if t == "anatomy":  # labels appear one after another
        return 0.8 + 0.6 * len(el.get("labels", []))
    if t == "code":
        return min(4.0, 0.035 * len(el["code"]) + 0.4)
    if el["enter"] == "type":
        return min(2.5, 0.03 * len(el.get("text", "")) + 0.3)
    return 0.7


class SceneRenderer:
    def __init__(self, scene, W, H, ss=2, theme="dark", accent="#FFB020", captions=True):
        self.scene = scene
        self.W, self.H = W, H
        self.c = Canvas(W, H, ss)
        bg = scene.get("background", "plain")
        self.bg = bg
        self.base = bgs.build(bg, W, H, ss, theme)
        mode = bgs.text_mode(bg, theme)
        light = mode == "light"
        busy = bgs.busy(bg)
        self.ctx = dict(
            W=W, H=H, text=(255, 255, 255) if light else (25, 28, 40), accent=rgb(accent, (255, 176, 32)),
            panels=busy, panel=(0, 0, 0, 120) if light else (255, 255, 255, 180),
            stroke=2 if busy else 0, stroke_fill=((0, 0, 0) if light else (255, 255, 255)) if busy else None,
        )
        self.dur = scene["duration"]
        self.captions = captions
        for i, el in enumerate(scene["elements"]):
            el["_idx"] = i
            el["_start"] = min(el.get("start", 0.0) * self.dur, max(0.0, self.dur - 1.2))
            el["_edur"] = reveal_duration(el) if el["enter"] in ("type", "draw") else 0.7
            el["_rdur"] = reveal_duration(el)
            prepare_study(el, self.dur - el["_start"])

    # ------------------------------------------------------------------
    def state(self, el, t):
        lt = t - el["_start"]
        if lt < 0:
            return None
        W, H = self.W, self.H
        x, y = el["pos"][0] * W, el["pos"][1] * H
        moving = False
        m = el.get("motion")
        if m:
            u = (t / self.dur - m["start"]) / max(0.05, m["end"] - m["start"])
            moving = 0 < u < 1
            u = ease(u)
            x += (m["to"][0] * W - x) * u
            y += (m["to"][1] * H - y) * u
        st = dict(x=x, y=y, scale=1.0, opacity=1.0, rot=0.0, reveal=1.0, t=lt, moving=moving)
        d = el["_edur"]
        p = clamp(lt / d)
        e = el["enter"]
        if e == "fade_in":
            st["opacity"] = ease(p)
        elif e == "pop":
            st["scale"] = ease_out_back(p) if p < 1 else 1.0
            st["opacity"] = clamp(p * 3)
        elif e.startswith("slide_"):
            off = 1 - ease_out_cubic(p)
            dist = 0.35 * W if e in ("slide_left", "slide_right") else 0.3 * H
            if e == "slide_left":
                st["x"] -= dist * off
            elif e == "slide_right":
                st["x"] += dist * off
            elif e == "slide_up":
                st["y"] += dist * off
            else:
                st["y"] -= dist * off
            st["opacity"] = clamp(p * 2)
            if el["type"] == "character" and p < 1:
                st["moving"] = True
        elif e == "grow":
            st["scale"] = ease_out_cubic(p)
            st["opacity"] = clamp(p * 3)
        elif e in ("type", "draw"):
            st["reveal"] = p
        if el["type"] in ALWAYS_REVEAL and e not in ("type", "draw"):
            st["reveal"] = clamp(lt / el["_rdur"])
        w = clamp((lt - d) / 0.5)
        lp = el.get("loop", "none")
        if lp == "bounce":
            st["y"] -= abs(math.sin(lt * 4)) * 0.025 * H * w
        elif lp == "float":
            st["y"] += math.sin(lt * 2) * 0.012 * H * w
        elif lp == "pulse":
            st["scale"] *= 1 + 0.05 * math.sin(lt * 5) * w
        elif lp == "spin":
            st["rot"] = -lt * 60 * w
        elif lp == "sway":
            st["rot"] = math.sin(lt * 2) * 8 * w
        elif lp == "shake":
            st["x"] += math.sin(lt * 40) * 5 * w * (1 if (lt % 2.5) < 0.6 else 0)
        st["scale"] *= el.get("fit", 1.0)  # set by the layout pass when a diagram must shrink to fit
        return st

    # ------------------------------------------------------------------
    def frame(self, t):
        c = self.c
        c.begin(self.base)
        bgs.overlay(c, self.bg, t)
        for el in self.scene["elements"]:
            st = self.state(el, t)
            if st is None or st["opacity"] <= 0.01 or st["scale"] <= 0.02:
                continue
            fn = DRAW.get(el["type"])
            if not fn:
                continue
            layered = st["opacity"] < 0.999 or (abs(st["rot"]) > 0.01 and el["type"] != "icon")
            if layered:
                c.push_layer()
            try:
                fn(c, el, st, self.ctx)
            except Exception as exc:  # never let one bad element kill the render
                print(f"[render] skipped element {el.get('type')}: {exc}")
            if layered:
                c.pop_layer(st["opacity"], 0.0 if el["type"] == "icon" else st["rot"], (st["x"], st["y"]))
        if self.captions:
            self._caption(t)
        img = c.result()
        fi, fo = self.scene.get("_fade_in", 0.3), self.scene.get("_fade_out", 0.3)
        if t < fi:
            img = Image.blend(Image.new("RGB", img.size), img, ease(t / fi))
        elif t > self.dur - fo:
            img = Image.blend(Image.new("RGB", img.size), img, ease((self.dur - t) / fo))
        return img

    def _caption(self, t):
        for t0, t1, txt in self.scene.get("_captions", []):
            if t0 <= t < t1:
                c, H, W = self.c, self.H, self.W
                px = 0.034 * H
                lines = c.wrap(txt, px, W * 0.8, bold=False)[:2]
                w = max(c.tlen(l, px, False) for l in lines) + px * 1.4
                h = len(lines) * px * 1.25 + px * 0.6
                cy = H * 0.925
                c.rrect([W / 2 - w / 2, cy - h / 2, W / 2 + w / 2, cy + h / 2], px * 0.4, fill=(0, 0, 0, 165))
                c.text_block(W / 2, cy, "", px, (255, 255, 255), W * 0.8, bold=False, lines=lines, lh=1.25)
                break
