"""Background worker: takes queued videos from the database and runs the pipeline.

Run:  python -m backend.worker

Each job runs in its own child process, so a crash or out-of-memory kill cannot take the worker down, memory is
freed between videos, and the Claude key is only present for jobs that allow Claude. MAX_CONCURRENT_JOBS (default 1)
sets how many videos are made at the same time.
"""

import json
import logging
import multiprocessing as mp
import os
import signal
import socket
import subprocess
import time
import traceback

from .app import db as dbmod
from .app import jobs
from .app.config import get_config
from .app.models import Video, VideoStatus, utcnow
from .app.results import save_run_records
from .app.secretbox import decrypt
from .app.storage import get_storage

log = logging.getLogger("worker")

RESOLUTIONS = {"480": (854, 480), "720": (1280, 720), "1080": (1920, 1080)}


def pipeline_settings(video: Video, folder: str, inputs: list[str]):
    """Turn the options chosen in the browser into pipeline Settings."""
    from text2video.pipeline import Settings

    cfg = get_config()
    o = video.options or {}
    claude = o.get("model_mode") == "qwen_claude"
    voice = o.get("voice") or "af_heart"
    w, h = RESOLUTIONS.get(str(o.get("resolution", "720")), RESOLUTIONS["720"])
    return Settings(
        model=cfg.ollama_model,
        host=cfg.ollama_host,
        provider="ollama",
        fallback="auto" if claude else "none",
        fallback_model=cfg.claude_fallback_model,
        review="auto" if claude else "off",
        duration=int(o.get("duration") or 0),
        audience=video.audience or "general",
        language=o.get("language") or "English",
        quiz=o.get("quiz") or "auto",
        inputs=inputs,
        voice=voice,
        lang="hi" if voice.startswith("h") else ("en-gb" if voice.startswith("b") else "en-us"),
        width=w,
        height=h,
        quality="draft" if o.get("draft") else "high",
        gif=bool(o.get("gif")),
        captions=o.get("captions", True),
        music=o.get("music", True),
        workers=cfg.render_workers,
        models_dir=str(cfg.models_path),
        out_dir=folder,
        extra={"out_folder": folder},
    )


def make_thumbnail(video_file: str, out: str, at: float) -> bool:
    r = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-ss",
            f"{at:.2f}",
            "-i",
            video_file,
            "-frames:v",
            "1",
            "-vf",
            "scale=640:-2",
            out,
        ],
        capture_output=True,
    )
    return r.returncode == 0 and os.path.exists(out)


def run_job(video_id: str, db_url: str | None = None) -> None:
    """Child process: run the pipeline for one video and save the results."""
    from text2video.pipeline import run as run_pipeline

    dbmod.configure(db_url)
    cfg = get_config()
    db = dbmod.SessionLocal()
    video = db.get(Video, video_id)
    prefix = f"{video.user_id}/{video.id}"
    storage = get_storage()
    folder = storage.work_dir(prefix)
    uploads = folder / "uploads"
    inputs = sorted(str(p) for p in uploads.iterdir()) if uploads.is_dir() else []

    # Offline-first: Claude is only reachable for jobs that asked for it. The user's own key wins over the server's.
    os.environ.pop("ANTHROPIC_API_KEY", None)
    if (video.options or {}).get("model_mode") == "qwen_claude":
        key = decrypt(video.user.claude_key_encrypted) or cfg.anthropic_api_key
        if key:
            os.environ["ANTHROPIC_API_KEY"] = key

    logfile = open(folder / "log.txt", "a", encoding="utf-8")  # noqa: SIM115 -- closed in the finally below

    def plog(msg):
        logfile.write(f"{msg}\n")
        logfile.flush()

    def on_event(event):
        jobs.record_event(db, video_id, event)

    settings = pipeline_settings(video, str(folder), inputs)
    edited = (video.options or {}).get("plan_key")  # a new version from the scene editor: render only, no LLM
    try:
        if edited:
            with open(storage.work_dir(edited.rsplit("/", 1)[0]) / edited.rsplit("/", 1)[1], encoding="utf-8") as f:
                res = run_pipeline(plan=json.load(f), settings=settings, log=plog, on_event=on_event)
        else:
            res = run_pipeline(topic=video.topic or None, settings=settings, log=plog, on_event=on_event)
        rel = lambda p: f"{prefix}/{os.path.relpath(p, folder)}" if p else None  # noqa: E731
        with open(res["plan"], encoding="utf-8") as f:
            plan = json.load(f)
        with open(res["timeline"], encoding="utf-8") as f:
            timeline = json.load(f)
        duration = sum(s.get("duration", 0) for s in timeline.get("scenes", []))
        thumb = str(folder / "thumbnail.jpg")
        first = (timeline.get("scenes") or [{}])[0]
        has_thumb = make_thumbnail(res["video"], thumb, min(duration * 0.5, first.get("duration", 3) * 0.6 or 1.5))
        storage.publish(prefix)
        db.refresh(video)
        video.title = (plan.get("title") or video.title or "")[:200]
        video.subject = plan.get("subject")
        video.duration_s = round(duration, 2)
        video.video_path, video.plan_path, video.srt_path = rel(res["video"]), rel(res["plan"]), rel(res["subtitles"])
        video.gif_path = rel(res.get("gif"))
        video.thumbnail_path = rel(thumb) if has_thumb else None
        video.status, video.progress, video.stage_message = VideoStatus.DONE, 100, "Done"
        video.finished_at = utcnow()
        save_run_records(db, video, plan, timeline)  # same transaction: "done" always comes with its records
        db.commit()
        jobs.record_event(db, video_id, {"stage": "finished", "status": "done"})
        add_study_kit(db, video, plan, settings, plog)
    except Exception as e:  # the browser shows this message; the full traceback stays in log.txt
        plog(traceback.format_exc())
        db.rollback()
        jobs.finish_failed(db, video_id, f"{type(e).__name__}: {e}", cfg.job_max_attempts, retry=False)
    finally:
        logfile.close()
        db.close()


def add_study_kit(db, video: Video, plan: dict, settings, log) -> None:
    """After the video is ready (the viewer can already watch it): quiz, flashcards and summary."""
    from text2video.audiences import resolve
    from text2video.pipeline import build_router

    from .app.models import LlmUsage, Story
    from .app.study import kit_from_plan, make_study_kit

    story = db.get(Story, video.id)
    parent = db.get(Story, video.parent_video_id) if video.parent_video_id else None
    if (video.options or {}).get("plan_key") and parent and parent.study_json:
        kit = {**parent.study_json, "made_by": "copied"}  # an edited render keeps the original's kit
    else:
        router = build_router(settings, log)
        try:
            kit = {
                **make_study_kit(router, plan, settings.language, resolve(video.audience)[1]["label"]),
                "made_by": "model",
            }
        except Exception as e:  # never fail a finished video over its study kit
            log(f"study kit: model failed ({e}); using the plan")
            kit = {**kit_from_plan(plan), "made_by": "plan"}
        for c in router.calls:
            db.add(
                LlmUsage(
                    video_id=video.id,
                    model=str(c.get("model"))[:80],
                    provider=c.get("provider", "ollama"),
                    step="study kit",
                    tokens_in=c.get("tokens_in", 0) or 0,
                    tokens_out=c.get("tokens_out", 0) or 0,
                    seconds=c.get("seconds", 0.0) or 0.0,
                    attempts=c.get("attempts", 1) or 1,
                    ok=bool(c.get("ok", True)),
                    fell_back=bool(c.get("fell_back")),
                )
            )
    story.study_json = kit
    db.commit()
    jobs.record_event(db, video.id, {"stage": "study", "status": "done", "made_by": kit["made_by"]})


class Worker:
    def __init__(self):
        self.cfg = get_config()
        self.id = f"{socket.gethostname()}:{os.getpid()}"
        self.running: dict[str, mp.Process] = {}
        self.stopping = False
        self.ctx = mp.get_context("spawn")

    def stop(self, *_):
        self.stopping = True

    def reap(self, db):
        for vid, proc in list(self.running.items()):
            if proc.is_alive():
                continue
            proc.join()
            del self.running[vid]
            video = db.get(Video, vid)
            db.refresh(video)
            if video.status not in (VideoStatus.DONE, VideoStatus.FAILED):  # died without reporting (crash / OOM)
                outcome = jobs.finish_failed(
                    db,
                    vid,
                    f"The job process exited unexpectedly (code {proc.exitcode}).",
                    self.cfg.job_max_attempts,
                    retry=True,
                )
                log.warning("job %s crashed (exit %s): %s", vid, proc.exitcode, outcome)
            else:
                log.info("job %s finished: %s", vid, video.status)

    def loop_once(self, db):
        self.reap(db)
        for vid, outcome in jobs.requeue_stale(db, self.cfg.job_stale_seconds, self.cfg.job_max_attempts):
            if vid not in self.running:
                log.warning("stale job %s: %s", vid, outcome)
        jobs.heartbeat(db, self.running.keys())
        while not self.stopping and len(self.running) < self.cfg.max_concurrent_jobs:
            vid = jobs.claim_next(db, self.id)
            if not vid:
                break
            log.info("starting job %s", vid)
            proc = self.ctx.Process(target=run_job, args=(vid,), name=f"job-{vid[:8]}")
            proc.start()
            self.running[vid] = proc

    def serve(self):
        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)
        log.info(
            "worker %s: up to %d job(s) at a time, database %s",
            self.id,
            self.cfg.max_concurrent_jobs,
            self.cfg.db_url.split("@")[-1],
        )
        db = dbmod.SessionLocal()
        try:
            while not self.stopping:
                try:
                    self.loop_once(db)
                except Exception:
                    log.exception("worker loop error")
                    db.rollback()
                time.sleep(self.cfg.worker_poll_seconds)
            # Shutting down: stop running jobs and put them back in the queue so they restart next time.
            for vid, proc in self.running.items():
                proc.terminate()
                proc.join(10)
                jobs.release(db, vid)
                log.info("job %s returned to the queue", vid)
        finally:
            db.close()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    Worker().serve()


if __name__ == "__main__":
    main()
