"""Signed-in sessions: two httpOnly cookies.

t2v_access   short-lived JWT (15 min), sent with every request
t2v_refresh  random token (30 days), sent only to /auth; swapped for a new one on every refresh
"""

from datetime import timedelta

from fastapi import HTTPException, Request, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .config import get_config
from .models import AuthSession, User, new_id, utcnow
from .ratelimit import client_ip
from .security import as_utc, make_access_token, new_token, normalize_email, token_hash

ACCESS_COOKIE, REFRESH_COOKIE = "t2v_access", "t2v_refresh"
REFRESH_PATH = "/auth"
ROTATION_GRACE = timedelta(seconds=30)  # two tabs refreshing at once both succeed


def _cookie_args() -> dict:
    return {"httponly": True, "samesite": "lax", "secure": get_config().production}


def set_cookies(response: Response, access: str, refresh: str) -> None:
    cfg = get_config()
    response.set_cookie(ACCESS_COOKIE, access, max_age=cfg.access_token_minutes * 60, path="/", **_cookie_args())
    response.set_cookie(
        REFRESH_COOKIE, refresh, max_age=cfg.refresh_token_days * 86400, path=REFRESH_PATH, **_cookie_args()
    )


def clear_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/", **_cookie_args())
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH, **_cookie_args())


def start_session(db: Session, user: User, request: Request, response: Response, family: str | None = None) -> None:
    """Sign `user` in on this browser (a new login, or the next token of an existing one)."""
    token = new_token()
    db.add(
        AuthSession(
            user_id=user.id,
            family=family or new_id(),
            token_hash=token_hash(token),
            user_agent=request.headers.get("user-agent", "")[:300],
            ip=client_ip(request),
            expires_at=utcnow() + timedelta(days=get_config().refresh_token_days),
        )
    )
    if family is None:
        user.last_login = utcnow()
    db.commit()
    set_cookies(response, make_access_token(user.id, user.token_version), token)


def refresh_session(db: Session, token: str | None, request: Request, response: Response) -> User:
    unauthorized = HTTPException(401, "Your session has ended. Please sign in again.")
    s = db.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash(token))) if token else None
    if s is None or s.revoked_at is not None or as_utc(s.expires_at) < utcnow():
        raise unauthorized
    if s.rotated_at is not None and utcnow() - as_utc(s.rotated_at) > ROTATION_GRACE:
        # An old refresh token came back: it was probably copied. End this whole login everywhere it is used.
        end_family(db, s.family)
        raise unauthorized
    user = db.get(User, s.user_id)
    if user is None:
        raise unauthorized
    s.rotated_at = s.rotated_at or utcnow()
    start_session(db, user, request, response, family=s.family)
    return user


def end_family(db: Session, family: str) -> None:
    db.execute(
        update(AuthSession)
        .where(AuthSession.family == family, AuthSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    db.commit()


def end_session(db: Session, token: str | None) -> None:
    """Log out this browser."""
    if not token:
        return
    s = db.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash(token)))
    if s is not None:
        end_family(db, s.family)


def end_all_sessions(db: Session, user: User) -> None:
    """Log out everywhere: refresh tokens stop working and so do access tokens already handed out."""
    user.token_version += 1
    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    db.commit()


def google_user(db: Session, info: dict) -> User:
    """Find or create the user for a Google sign-in, linking to an existing account with the same email."""
    email = normalize_email(info.get("email", ""))
    if not info.get("sub") or not email:
        raise HTTPException(400, "Google did not return an email address")
    if not info.get("email_verified"):
        raise HTTPException(400, "Your Google email address is not verified")
    user = db.scalar(select(User).where(User.google_id == info["sub"]))
    if user is None:
        user = db.scalar(select(User).where(User.email == email))
        if user is not None:
            if not user.email_verified:
                # The password account was never proven to own this address, so whoever made it may not be the
                # real owner. Google has now proven ownership: drop that password and sign out its sessions.
                user.password_hash = None
                end_all_sessions(db, user)
            user.google_id = info["sub"]
        else:
            user = User(email=email, google_id=info["sub"], name=(info.get("name") or email.split("@")[0])[:120])
            db.add(user)
    user.email_verified = True
    user.avatar_url = user.avatar_url or info.get("picture")
    user.name = user.name or (info.get("name") or "")[:120]
    db.commit()
    return user


def user_out(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "avatar_url": user.avatar_url,
        "email_verified": user.email_verified,
        "has_password": user.password_hash is not None,
        "google_linked": user.google_id is not None,
        "created_at": as_utc(user.created_at).isoformat() if user.created_at else None,
    }
