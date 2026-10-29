"""GET /health: is everything the pipeline needs available?"""

import shutil

import requests
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..config import get_config
from ..db import get_db
from ..models import Video, VideoStatus
from ..storage import get_storage

router = APIRouter(tags=["health"])

KOKORO_FILES = ("kokoro-v1.0.onnx", "voices-v1.0.bin")


def check_ollama(host: str, model: str) -> dict:
    try:
        r = requests.get(f"{host.rstrip('/')}/api/tags", timeout=3)
        r.raise_for_status()
        names = [m.get("name", "") for m in r.json().get("models", [])]
    except Exception as e:
        return {
            "reachable": False,
            "host": host,
            "model": model,
            "model_installed": False,
            "hint": "Start Ollama: `ollama serve` or open the Ollama app",
            "error": str(e)[:200],
        }
    installed = model in names or (":" not in model and any(n.split(":")[0] == model for n in names))
    out = {"reachable": True, "host": host, "model": model, "model_installed": installed, "installed_models": names}
    if not installed:
        out["hint"] = f"ollama pull {model}"
    return out


@router.get("/health")
def health(db: Session = Depends(get_db)):
    cfg = get_config()
    try:
        db.execute(text("SELECT 1"))
        counts = dict(db.execute(select(Video.status, func.count()).group_by(Video.status)).all())
        database = {"ok": True, "backend": cfg.db_url.split(":", 1)[0]}
    except Exception as e:
        counts, database = {}, {"ok": False, "error": str(e)[:200]}
    try:
        get_storage().save_bytes(".health", b"ok")
        storage = {"ok": True, "backend": cfg.storage_backend}
    except Exception as e:
        storage = {"ok": False, "error": str(e)[:200]}
    ffmpeg = shutil.which("ffmpeg")
    missing = [f for f in KOKORO_FILES if not (cfg.models_path / f).is_file()]
    ollama = check_ollama(cfg.ollama_host, cfg.ollama_model)
    body = {
        "database": database,
        "storage": storage,
        "ollama": ollama,
        "ffmpeg": {"found": bool(ffmpeg), "path": ffmpeg, **({} if ffmpeg else {"hint": "brew install ffmpeg"})},
        "kokoro": {
            "present": not missing,
            "dir": str(cfg.models_path),
            "missing": missing,
            **({"hint": "python download_models.py"} if missing else {}),
        },
        "claude": {"configured": bool(cfg.anthropic_api_key), "model": cfg.claude_fallback_model},
        "jobs": {
            "queued": counts.get(VideoStatus.QUEUED, 0),
            "running": sum(counts.get(s, 0) for s in VideoStatus.ACTIVE),
        },
    }
    # Ready to make videos with local models only. Claude is optional and never required.
    body["ok"] = bool(database["ok"] and storage["ok"] and ollama["model_installed"] and ffmpeg and not missing)
    return JSONResponse(body, status_code=200 if database["ok"] else 503)
