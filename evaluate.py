#!/usr/bin/env python3
"""Evaluate a generated video: CLIPScore per scene + requirement checklist.

  pip install -r requirements-eval.txt
  python evaluate.py output/<run-folder>

CLIPScore = 100 * max(cos(image_embedding, text_embedding), 0) using openai/clip-vit-base-patch32,
computed on the middle frame of every scene against that scene's visual description (or narration).
"""
import json
import os
import subprocess
import sys
import tempfile


def frame_at(video, t, path):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1", path], check=True)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    folder = sys.argv[1]
    tl = json.load(open(os.path.join(folder, "timeline.json")))
    video = os.path.join(folder, "video.mp4")
    scenes = tl["scenes"]
    total = sum(s["duration"] for s in scenes)

    scores = None
    try:
        import torch
        from PIL import Image
        from transformers import CLIPModel, CLIPProcessor
        model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32").eval()
        proc = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
        scores = []
        with tempfile.TemporaryDirectory() as d:
            for i, s in enumerate(scenes):
                p = os.path.join(d, f"{i}.png")
                frame_at(video, s["start_time"] + s["duration"] * 0.6, p)
                text = (s.get("visual") or s["narration"])[:300]
                inp = proc(text=[text], images=Image.open(p), return_tensors="pt", padding=True, truncation=True)
                with torch.no_grad():
                    o = model(**inp)
                img = o.image_embeds / o.image_embeds.norm(dim=-1, keepdim=True)
                txt = o.text_embeds / o.text_embeds.norm(dim=-1, keepdim=True)
                scores.append(round(100 * max(float((img * txt).sum()), 0), 2))
    except ImportError:
        print("(CLIPScore skipped: pip install -r requirements-eval.txt)")

    checks = {
        "duration 20-120 s": 20 <= total <= 120,
        "has an opening scene with a title": any(e["type"] == "title" for e in scenes[0]["elements"]),
        "every scene has narration": all(s["narration"] for s in scenes),
        "every scene has visuals": all(s["elements"] for s in scenes),
        "at least 3 scenes": len(scenes) >= 3,
        "visual variety (>=3 element types)": len({e["type"] for s in scenes for e in s["elements"]}) >= 3,
    }
    report = {"video": video, "total_seconds": round(total, 2), "scenes": len(scenes),
              "clipscore_per_scene": scores, "clipscore_mean": round(sum(scores) / len(scores), 2) if scores else None,
              "checklist": checks, "checklist_score": f"{sum(checks.values())}/{len(checks)}"}
    print(json.dumps(report, indent=2))
    with open(os.path.join(folder, "evaluation.json"), "w") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
