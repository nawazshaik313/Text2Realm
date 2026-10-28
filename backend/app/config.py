"""All configuration comes from environment variables (and a local .env file). See .env.example."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]  # the text2video-local folder


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    app_env: str = "development"                     # development | production
    database_url: str = "sqlite:///./data/app.db"    # or postgresql+psycopg://user:pass@host/db
    storage_backend: str = "local"                   # local (S3-compatible later)
    storage_dir: Path = Path("./storage")
    models_dir: Path = Path("./models")              # Kokoro voice files

    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "qwen3:8b"
    claude_fallback_model: str = "claude-sonnet-5-5"
    anthropic_api_key: str = ""                      # optional; only used for "Qwen + Claude fallback" jobs

    max_concurrent_jobs: int = 1                     # 16 GB Mac: one video at a time
    render_workers: int = 4                          # frame-render processes inside one job
    worker_poll_seconds: float = 2.0
    job_stale_seconds: int = 180                     # a running job without a heartbeat this long is requeued
    job_max_attempts: int = 2
    max_upload_mb: int = 50

    frontend_origin: str = "http://localhost:3000"
    # Phase A1 only: every request acts as one local user. Replaced by real login in phase A3.
    dev_single_user: bool = False

    def resolve(self, p: Path) -> Path:
        return p if p.is_absolute() else (ROOT / p).resolve()

    @property
    def storage_path(self) -> Path:
        return self.resolve(self.storage_dir)

    @property
    def models_path(self) -> Path:
        return self.resolve(self.models_dir)

    @property
    def db_url(self) -> str:
        """A relative SQLite path is taken relative to the project folder, wherever the process was started."""
        prefix = "sqlite:///"
        if self.database_url.startswith(prefix) and not self.database_url.startswith(prefix + "/"):
            rel = self.database_url[len(prefix):]
            if rel != ":memory:":
                return prefix + str(self.resolve(Path(rel)))
        return self.database_url


@lru_cache
def get_config() -> Config:
    cfg = Config()
    if cfg.app_env == "production" and cfg.dev_single_user:
        raise RuntimeError("DEV_SINGLE_USER must not be enabled in production")
    return cfg
