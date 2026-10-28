"""Frame rendering (parallel, one process per scene) and FFmpeg assembly."""
import os
import shutil
import subprocess
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context

from .renderer import SceneRenderer


def need_ffmpeg():
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg not found. Install it: macOS `brew install ffmpeg`, Ubuntu `sudo apt install ffmpeg`, "
                           "Windows `winget install ffmpeg`.")


def _encoder_args(crf=20):
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p"]


def render_scene(args):
    """Worker: render one scene to a silent mp4. Top-level so it works with spawn on macOS/Windows."""
    scene, cfg, path = args
    r = SceneRenderer(scene, cfg["W"], cfg["H"], cfg["ss"], cfg["theme"], cfg["accent"], cfg["captions"])
    fps = cfg["fps"]
    n = int(round(scene["duration"] * fps))
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{cfg['W']}x{cfg['H']}", "-r", str(fps), "-i", "-", *_encoder_args(), path],
                         stdin=subprocess.PIPE)
    try:
        for i in range(n):
            p.stdin.write(r.frame(i / fps).tobytes())
    finally:
        p.stdin.close()
        p.wait()
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg failed while encoding {path}")
    return path


def render_frame(scene, cfg, t):
    """Single preview frame (PIL image) - handy for debugging a scene."""
    return SceneRenderer(scene, cfg["W"], cfg["H"], cfg["ss"], cfg["theme"], cfg["accent"], cfg["captions"]).frame(t)


def render_video(plan, cfg, workdir, progress=None, workers=4):
    need_ffmpeg()
    os.makedirs(workdir, exist_ok=True)
    jobs = [(sc, cfg, os.path.join(workdir, f"scene_{i:02d}.mp4")) for i, sc in enumerate(plan["scenes"])]
    done = 0
    if workers > 1 and len(jobs) > 1:
        with ProcessPoolExecutor(max_workers=min(workers, len(jobs)), mp_context=get_context("spawn")) as ex:
            futs = [ex.submit(render_scene, j) for j in jobs]
            for f in as_completed(futs):
                f.result()
                done += 1
                if progress:
                    progress("render", done / len(jobs), f"rendered {done}/{len(jobs)} scenes")
    else:
        for j in jobs:
            render_scene(j)
            done += 1
            if progress:
                progress("render", done / len(jobs), f"rendered {done}/{len(jobs)} scenes")
    lst = os.path.join(workdir, "scenes.txt")
    with open(lst, "w") as f:
        for _, _, p in jobs:
            f.write(f"file '{os.path.abspath(p)}'\n")
    out = os.path.join(workdir, "video_silent.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out], check=True)
    return out


def mux(video, audio, srt, out):
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", audio]
    if srt and os.path.exists(srt):
        cmd += ["-i", srt, "-map", "0:v", "-map", "1:a", "-map", "2:s", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng"]
    else:
        cmd += ["-map", "0:v", "-map", "1:a"]
    # no -shortest: the subtitle track ends before the video and would cut it
    cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)
    return out


def make_gif(video, out, fps=10, width=640, max_seconds=60):
    """High-quality GIF (palette-based). GIFs get big, so it is scaled down and capped in length."""
    vf = f"fps={fps},scale={width}:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=160:stats_mode=diff[p];[b][p]paletteuse=dither=sierra2_4a"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-t", str(max_seconds), "-i", video, "-vf", vf, "-loop", "0", out], check=True)
    return out
