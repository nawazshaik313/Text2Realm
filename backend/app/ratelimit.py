"""Rate limits counted in the database, so they hold across several API processes and restarts."""

from datetime import timedelta

from fastapi import HTTPException, Request
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .config import get_config
from .models import RateEvent, utcnow


def client_ip(request: Request) -> str:
    if get_config().trust_proxy:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


def count(db: Session, key: str, window: timedelta) -> int:
    return (
        db.scalar(
            select(func.count(RateEvent.id)).where(RateEvent.key == key, RateEvent.created_at >= utcnow() - window)
        )
        or 0
    )


def hit(db: Session, *keys: str) -> None:
    db.add_all(RateEvent(key=k[:400]) for k in keys)
    db.commit()


def check(db: Session, key: str, limit: int, window: timedelta, message: str) -> None:
    """429 when `key` already happened `limit` times inside `window`."""
    if count(db, key, window) >= limit:
        raise HTTPException(429, message, headers={"Retry-After": str(int(window.total_seconds()))})


def clear(db: Session, key: str) -> None:
    db.execute(delete(RateEvent).where(RateEvent.key == key))
    db.commit()


def prune(db: Session, older_than: timedelta = timedelta(days=1)) -> None:
    db.execute(delete(RateEvent).where(RateEvent.created_at < utcnow() - older_than))
    db.commit()
