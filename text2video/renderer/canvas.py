"""Supersampled drawing canvas built on Pillow.

All coordinates passed to Canvas methods are in *output* pixels (e.g. 1280x720).
Internally everything is drawn `ss` times larger and downsampled at the end,
which gives smooth anti-aliased edges.
"""
import os
from PIL import Image, ImageDraw, ImageFont

# ------------------------------------------------------------------ colours
NAMED = {
    "red": (230, 57, 70), "orange": (244, 140, 40), "yellow": (250, 204, 21), "green": (46, 170, 90),
    "blue": (52, 120, 246), "purple": (140, 82, 220), "pink": (236, 72, 153), "teal": (20, 170, 160),
    "cyan": (34, 200, 230), "white": (250, 250, 250), "black": (20, 20, 24), "gray": (140, 140, 150),
    "grey": (140, 140, 150), "brown": (140, 90, 50), "gold": (240, 190, 40), "navy": (30, 45, 110),
    "lime": (130, 210, 60), "violet": (150, 90, 230), "silver": (190, 195, 205), "maroon": (128, 30, 40),
}


def rgb(c, default=(255, 255, 255)):
    """Parse '#RRGGBB', '#RGB', a colour name or a tuple into an (r, g, b) tuple."""
    if c is None:
        return default
    if isinstance(c, (list, tuple)) and len(c) >= 3:
        return tuple(int(v) for v in c[:3])
    if isinstance(c, str):
        s = c.strip().lower()
        if s in NAMED:
            return NAMED[s]
        s = s.lstrip("#")
        if len(s) == 3:
            s = "".join(ch * 2 for ch in s)
        if len(s) == 6:
            try:
                return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
            except ValueError:
                pass
    return default


def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c[:3])


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def rgba(c, a=255):
    c = rgb(c)
    return (c[0], c[1], c[2], max(0, min(255, int(a))))


# ------------------------------------------------------------------ fonts
_BOLD = [
    os.environ.get("T2V_FONT_BOLD", ""),
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Verdana Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]
_REGULAR = [
    os.environ.get("T2V_FONT", ""),
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Verdana.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/arial.ttf",
]
_MONO = [
    os.environ.get("T2V_FONT_MONO", ""),
    "/System/Library/Fonts/Menlo.ttc",
    "/System/Library/Fonts/Monaco.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
    "/usr/share/fonts/dejavu/DejaVuSansMono.ttf",
    "C:/Windows/Fonts/consola.ttf",
]
_UNICODE = [  # fallback for symbols Arial lacks (∝, ⇒, ...)
    os.environ.get("T2V_FONT_UNICODE", ""),
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "C:/Windows/Fonts/seguisym.ttf",
]
_FONT_CACHE = {}
_CMAP_CACHE = {}


def _first_existing(paths):
    for p in paths:
        if p and os.path.exists(p):
            return p
    return None


def get_font(px, bold=True):
    """bold=True/False for the UI font, bold="mono" for the code font."""
    px = max(6, int(px))
    key = (px, bold)
    if key not in _FONT_CACHE:
        path = _first_existing(_MONO if bold == "mono" else _BOLD if bold else _REGULAR)
        try:
            _FONT_CACHE[key] = ImageFont.truetype(path, px) if path else ImageFont.load_default(size=px)
        except Exception:
            _FONT_CACHE[key] = ImageFont.load_default()
    return _FONT_CACHE[key]


def _cmap(path):
    if path not in _CMAP_CACHE:
        try:
            from fontTools.ttLib import TTFont
            _CMAP_CACHE[path] = set(TTFont(path, fontNumber=0, lazy=True).getBestCmap())
        except Exception:
            _CMAP_CACHE[path] = None  # unknown coverage -> never switch fonts
    return _CMAP_CACHE[path]


def font_for(txt, px, bold=True):
    """The UI font, or a Unicode fallback font when `txt` has characters the UI font cannot draw."""
    font = get_font(px, bold)
    if bold == "mono" or str(txt).isascii():
        return font
    cmap = _cmap(getattr(font, "path", None))
    if cmap is None or all(ord(ch) in cmap or ch.isspace() for ch in str(txt)):
        return font
    alt = _first_existing(_UNICODE)
    if not alt:
        return font
    key = (max(6, int(px)), "unicode")
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = ImageFont.truetype(alt, key[0])
    return _FONT_CACHE[key]


# ------------------------------------------------------------------ canvas
class Canvas:
    def __init__(self, W, H, ss=2):
        self.W, self.H, self.ss = W, H, ss
        self.img = None
        self._d = None
        self._stack = []

    # --- lifecycle
    def begin(self, base):
        self.img = base.copy()
        self._d = ImageDraw.Draw(self.img, "RGBA")
        self._stack = []

    def result(self):
        img = self.img.convert("RGB") if self.img.mode != "RGB" else self.img
        if self.ss != 1:
            img = img.resize((self.W, self.H), Image.LANCZOS)
        return img

    def push_layer(self):
        layer = Image.new("RGBA", self.img.size, (0, 0, 0, 0))
        self._stack.append((self.img, self._d))
        self.img = layer
        self._d = ImageDraw.Draw(layer, "RGBA")

    def pop_layer(self, opacity=1.0, rot=0.0, center=None):
        layer = self.img
        self.img, self._d = self._stack.pop()
        if rot:
            c = None if center is None else (center[0] * self.ss, center[1] * self.ss)
            layer = layer.rotate(rot, resample=Image.BICUBIC, center=c)
        if opacity < 0.999:
            a = layer.getchannel("A").point(lambda v: int(v * max(0.0, opacity)))
            layer.putalpha(a)
        if self.img.mode == "RGBA":
            self.img.alpha_composite(layer)
        else:
            self.img.paste(layer, (0, 0), layer)
        self._d = ImageDraw.Draw(self.img, "RGBA")

    # --- helpers
    def _pts(self, pts):
        s = self.ss
        if pts and isinstance(pts[0], (tuple, list)):
            return [(p[0] * s, p[1] * s) for p in pts]
        return [v * s for v in pts]

    def _box(self, b):
        x0, y0, x1, y1 = b
        s = self.ss
        return [min(x0, x1) * s, min(y0, y1) * s, max(x0, x1) * s, max(y0, y1) * s]

    def _w(self, w):
        return max(1, int(round(w * self.ss)))

    # --- primitives
    def line(self, pts, fill, w=1):
        self._d.line(self._pts(pts), fill=fill, width=self._w(w), joint="curve")

    def circle(self, c, r, fill=None, outline=None, w=1):
        self._d.ellipse(self._box([c[0] - r, c[1] - r, c[0] + r, c[1] + r]), fill=fill, outline=outline, width=self._w(w))

    def cap(self, a, b, fill, w):
        """Thick line with round ends (used for limbs)."""
        self.line([a, b], fill, w)
        self.circle(a, w / 2, fill)
        self.circle(b, w / 2, fill)

    def ellipse(self, box, fill=None, outline=None, w=1):
        self._d.ellipse(self._box(box), fill=fill, outline=outline, width=self._w(w))

    def rect(self, box, fill=None, outline=None, w=1):
        self._d.rectangle(self._box(box), fill=fill, outline=outline, width=self._w(w))

    def rrect(self, box, r, fill=None, outline=None, w=1):
        b = self._box(box)
        r = max(0, min(int(r * self.ss), int((b[2] - b[0]) / 2), int((b[3] - b[1]) / 2)))
        self._d.rounded_rectangle(b, r, fill=fill, outline=outline, width=self._w(w))

    def poly(self, pts, fill, outline=None, w=1):
        if len(pts) >= 3:
            self._d.polygon(self._pts(pts), fill=fill, outline=outline, width=self._w(w))

    def chord(self, box, a0, a1, fill):
        self._d.chord(self._box(box), a0, a1, fill=fill)

    def pieslice(self, box, a0, a1, fill):
        self._d.pieslice(self._box(box), a0, a1, fill=fill)

    def arc(self, box, a0, a1, fill, w=1):
        self._d.arc(self._box(box), a0, a1, fill=fill, width=self._w(w))

    def paste_image(self, im, box):
        """Paste a PIL image fitted inside box (output pixel coords)."""
        x0, y0, x1, y1 = self._box(box)
        im = im.convert("RGBA")
        bw, bh = int(x1 - x0), int(y1 - y0)
        k = min(bw / im.width, bh / im.height)
        im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
        px = int(x0 + (bw - im.width) / 2)
        py = int(y0 + (bh - im.height) / 2)
        if self.img.mode == "RGBA":
            self.img.alpha_composite(im, (px, py))
        else:
            self.img.paste(im, (px, py), im)

    def paste_native(self, im, center):
        """Paste an image already rendered at supersampled resolution, centred on (x, y) output coords."""
        x, y = center[0] * self.ss - im.width / 2, center[1] * self.ss - im.height / 2
        if self.img.mode == "RGBA":
            self.img.alpha_composite(im, (int(x), int(y)))
        else:
            self.img.paste(im, (int(x), int(y)), im)

    # --- text
    def tlen(self, txt, px, bold=True):
        return font_for(txt, px * self.ss, bold).getlength(txt) / self.ss

    def text(self, xy, txt, px, fill, bold=True, anchor="la", stroke=0, stroke_fill=None):
        self._d.text((xy[0] * self.ss, xy[1] * self.ss), txt, font=font_for(txt, px * self.ss, bold), fill=fill,
                     anchor=anchor, stroke_width=int(stroke * self.ss), stroke_fill=stroke_fill)

    def wrap(self, txt, px, maxw, bold=True):
        words = str(txt).split()
        lines, cur = [], ""
        for w in words:
            trial = (cur + " " + w).strip()
            if self.tlen(trial, px, bold) <= maxw or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines or [""]

    def text_block(self, cx, cy, txt, px, fill, maxw, bold=True, align="center", lh=1.22,
                   stroke=0, stroke_fill=None, max_lines=None, lines=None):
        """Draw wrapped text centred on (cx, cy). Returns (width, height)."""
        lines = lines if lines is not None else self.wrap(txt, px, maxw, bold)
        if max_lines and len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = lines[-1].rstrip(".,; ") + "…"
        h = len(lines) * px * lh
        w = max(self.tlen(l, px, bold) for l in lines)
        y = cy - h / 2 + px * lh / 2
        for l in lines:
            if align == "left":
                self.text((cx - w / 2, y), l, px, fill, bold, anchor="lm", stroke=stroke, stroke_fill=stroke_fill)
            else:
                self.text((cx, y), l, px, fill, bold, anchor="mm", stroke=stroke, stroke_fill=stroke_fill)
            y += px * lh
        return w, h
