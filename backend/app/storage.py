"""File storage behind a small interface.

Keys look like "<user_id>/<video_id>/video.mp4". LocalStorage keeps them under STORAGE_DIR; an S3-compatible backend
can implement the same methods later (work_dir = temporary folder, publish = upload it, response = presigned redirect).
"""

import shutil
from abc import ABC, abstractmethod
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse, Response

from .config import get_config


class Storage(ABC):
    @abstractmethod
    def work_dir(self, prefix: str) -> Path:
        """A local folder the worker can write a job's files into."""

    @abstractmethod
    def publish(self, prefix: str) -> None:
        """Make the files written to work_dir(prefix) durable (no-op for local storage)."""

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @abstractmethod
    def save_bytes(self, key: str, data: bytes) -> None: ...

    @abstractmethod
    def delete_prefix(self, prefix: str) -> None: ...

    @abstractmethod
    def copy_prefix(self, src: str, dst: str) -> list[str]:
        """Copy every file under src to dst; returns the new keys."""

    @abstractmethod
    def response(self, key: str, filename: str, media_type: str | None = None, inline: bool = True) -> Response:
        """HTTP response that sends the file. Callers must check ownership first."""


class LocalStorage(Storage):
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if p != self.root and self.root not in p.parents:  # no "../" escapes
            raise ValueError(f"invalid storage key: {key}")
        return p

    def work_dir(self, prefix):
        p = self._path(prefix)
        p.mkdir(parents=True, exist_ok=True)
        return p

    def publish(self, prefix):
        pass

    def exists(self, key):
        return self._path(key).is_file()

    def save_bytes(self, key, data):
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def delete_prefix(self, prefix):
        p = self._path(prefix)
        if p != self.root:
            shutil.rmtree(p, ignore_errors=True)

    def copy_prefix(self, src, dst):
        s, d = self._path(src), self._path(dst)
        if not s.is_dir():
            return []
        shutil.copytree(s, d, dirs_exist_ok=True)
        return [f"{dst}/{p.relative_to(d)}" for p in sorted(d.rglob("*")) if p.is_file()]

    def response(self, key, filename, media_type=None, inline=True):
        p = self._path(key)
        if not p.is_file():
            raise HTTPException(404, "File not found")
        return FileResponse(
            p, media_type=media_type, filename=filename, content_disposition_type="inline" if inline else "attachment"
        )


_storage: Storage | None = None


def get_storage() -> Storage:
    global _storage
    if _storage is None:
        cfg = get_config()
        if cfg.storage_backend != "local":
            raise RuntimeError(f"STORAGE_BACKEND={cfg.storage_backend} is not implemented yet (use local)")
        _storage = LocalStorage(cfg.storage_path)
    return _storage


def set_storage(storage: Storage | None):
    """For tests."""
    global _storage
    _storage = storage
