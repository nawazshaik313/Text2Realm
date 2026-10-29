import os
import subprocess

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture()
def env(tmp_path, monkeypatch):
    """A fresh database (built with the real migrations) and storage folder for each test."""
    from backend.app import db as dbmod
    from backend.app import storage as storagemod
    from backend.app.config import get_config

    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-test-secret-key-0123456789")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    get_config.cache_clear()
    storagemod.set_storage(None)
    engine = dbmod.configure(url)
    command.upgrade(AlembicConfig(os.path.join(ROOT, "backend", "alembic.ini")), "head")
    yield tmp_path
    engine.dispose()
    storagemod.set_storage(None)
    get_config.cache_clear()


PASSWORD = "correct horse 42"


@pytest.fixture(autouse=True)
def no_model_for_study_kit(monkeypatch):
    """Tests never call Ollama: the study-kit model step fails, so the kit is built from the plan."""

    def offline(*a, **k):
        raise RuntimeError("no model in tests")

    monkeypatch.setattr("backend.app.study.make_study_kit", offline)


@pytest.fixture()
def app(env):
    from backend.app.main import create_app

    return create_app()


def new_client(app):
    from fastapi.testclient import TestClient

    return TestClient(app)


@pytest.fixture()
def anon(app):
    """A browser that is not signed in."""
    with new_client(app) as c:
        yield c


@pytest.fixture()
def client(app):
    """A browser signed in as a@example.com."""
    with new_client(app) as c:
        r = c.post("/auth/signup", json={"name": "A", "email": "a@example.com", "password": PASSWORD})
        assert r.status_code == 201, r.text
        yield c


@pytest.fixture()
def db(env):
    from backend.app.db import SessionLocal

    with SessionLocal() as s:
        yield s


@pytest.fixture(scope="session")
def tiny_mp4(tmp_path_factory):
    path = tmp_path_factory.mktemp("media") / "tiny.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=320x180:d=2",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
    )
    return path
