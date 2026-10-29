"""All configuration comes from environment variables (and a local .env file). See .env.example."""

import os
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]  # the text2video-local folder


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    app_env: str = "development"  # development | production
    database_url: str = "sqlite:///./data/app.db"  # or postgresql+psycopg://user:pass@host/db
    storage_backend: str = "local"  # local (S3-compatible later)
    storage_dir: Path = Path("./storage")
    models_dir: Path = Path("./models")  # Kokoro voice files

    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "qwen3:8b"
    claude_fallback_model: str = "claude-sonnet-5-5"
    anthropic_api_key: str = ""  # optional; only used for "Qwen + Claude fallback" jobs

    max_concurrent_jobs: int = 1  # 16 GB Mac: one video at a time
    render_workers: int = 4  # frame-render processes inside one job
    worker_poll_seconds: float = 2.0
    job_stale_seconds: int = 180  # a running job without a heartbeat this long is requeued
    job_max_attempts: int = 2
    max_upload_mb: int = 50

    frontend_origin: str = "http://localhost:3000"
    public_api_url: str = "http://localhost:8000"  # this API as the browser sees it (Google redirect URI)

    # Login. SECRET_KEY signs access tokens; required in production (a dev key is generated in data/).
    secret_key: str = ""
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    reset_token_minutes: int = 30
    trust_proxy: bool = False  # true only behind Caddy/nginx: read the client IP from X-Forwarded-For

    google_client_id: str = ""  # Google login is shown only when both are set
    google_client_secret: str = ""

    smtp_host: str = ""  # empty: emails (password reset links) are printed to the log
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "text2video <no-reply@localhost>"
    smtp_starttls: bool = True

    # Comma-separated emails that may export every user's study data (pseudonymised) as CSV.
    researcher_emails: str = ""

    # Rate limits
    login_failures_per_15min: int = 10  # per email; 3x that per IP
    signups_per_hour_per_ip: int = 10
    reset_emails_per_hour: int = 3  # per email
    videos_per_hour: int = 10  # per user
    max_queued_videos: int = 3  # per user, waiting or running

    @property
    def production(self) -> bool:
        return self.app_env == "production"

    @property
    def google_enabled(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def signing_key(self) -> str:
        if self.secret_key:
            return self.secret_key
        # Development only: a random key kept in data/ so logins survive a restart.
        path = ROOT / "data" / "dev-secret-key"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(secrets.token_urlsafe(48))
        return path.read_text().strip()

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
            rel = self.database_url[len(prefix) :]
            if rel != ":memory:":
                return prefix + str(self.resolve(Path(rel)))
        return self.database_url


@lru_cache
def get_config() -> Config:
    cfg = Config()
    if cfg.production and len(cfg.secret_key) < 32:
        raise RuntimeError("Set SECRET_KEY (at least 32 random characters) in production")
    return cfg
