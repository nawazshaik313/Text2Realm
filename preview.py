#!/usr/bin/env python3
"""Quick visual check of a plan without voice or encoding: saves a contact sheet of every scene.

  python preview.py examples/water_cycle.json            -> preview.png
"""
import json
import sys
from PIL import Image

from text2video.schema import normalize_plan
from text2video.video import render_frame


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "examples/water_cycle.json"
    out = sys.argv[2] if len(sys.argv) > 2 else "preview.png"
    plan, warns = normalize_plan(json.load(open(path)))
    for w in warns:
        print("note:", w)
    cfg = dict(W=1280, H=720, fps=24, ss=2, theme=plan["theme"], accent=plan["accent"], captions=True)
    thumbs = []
    for sc in plan["scenes"]:
        words = len(sc["narration"].split())
        sc["duration"] = max(3.0, words / 2.6 + 1.3)
        sc["_captions"] = [(0, sc["duration"], sc["narration"][:90])]
        thumbs.append(render_frame(sc, cfg, sc["duration"] * 0.8).resize((640, 360)))
    cols = 2
    rows = (len(thumbs) + 1) // 2
    sheet = Image.new("RGB", (640 * cols, 360 * rows), "white")
    for i, im in enumerate(thumbs):
        sheet.paste(im, ((i % cols) * 640, (i // cols) * 360))
    sheet.save(out)
    print("saved", out)


if __name__ == "__main__":
    main()
