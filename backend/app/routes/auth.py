"""Email/password and Google sign-in, refresh, logout (this browser / everywhere) and password reset."""

from datetime import timedelta
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import ratelimit
from ..auth import (
    REFRESH_COOKIE,
    clear_cookies,
    end_all_sessions,
    end_session,
    google_user,
    refresh_session,
    start_session,
    user_out,
)
from ..config import get_config
from ..db import get_db
from ..deps import current_user
from ..mailer import send_email
from ..models import PasswordReset, User, utcnow
from ..security import (
    EMAIL_RE,
    as_utc,
    hash_password,
    new_token,
    normalize_email,
    password_problems,
    token_hash,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])
QUARTER_HOUR, HOUR = timedelta(minutes=15), timedelta(hours=1)


def field_error(field: str, message: str, code: int = 422) -> HTTPException:
    """Errors the form can show next to the right input: {"message": ..., "field": ...}."""
    return HTTPException(code, {"message": message, "field": field})


def check_new_password(password: str, email: str) -> None:
    problems = password_problems(password, email)
    if problems:
        raise field_error("password", ". ".join(problems) + ".")


class SignupIn(BaseModel):
    name: str = Field("", max_length=120)
    email: str = Field(max_length=320)
    password: str = Field(max_length=256)


class LoginIn(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=256)


class ForgotIn(BaseModel):
    email: str = Field(max_length=320)


class ResetIn(BaseModel):
    token: str = Field(max_length=200)
    password: str = Field(max_length=256)


class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class DeleteAccountIn(BaseModel):
    confirm_email: str = Field(max_length=320)
    password: str = Field("", max_length=256)


class ChangePasswordIn(BaseModel):
    current_password: str = Field("", max_length=256)
    new_password: str = Field(max_length=256)


@router.get("/providers")
def providers():
    """Which sign-in buttons the login page should show."""
    return {"password": True, "google": get_config().google_enabled}


@router.post("/signup", status_code=201)
def signup(body: SignupIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip_key = f"signup:ip:{ratelimit.client_ip(request)}"
    ratelimit.check(
        db,
        ip_key,
        get_config().signups_per_hour_per_ip,
        HOUR,
        "Too many new accounts from this network. Try again in an hour.",
    )
    email = normalize_email(body.email)
    if not EMAIL_RE.match(email):
        raise field_error("email", "Enter a valid email address.")
    check_new_password(body.password, email)
    if db.scalar(select(User).where(User.email == email)):
        raise field_error("email", "An account with this email already exists. Sign in instead.", 409)
    user = User(email=email, name=body.name.strip() or email.split("@")[0], password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    ratelimit.hit(db, ip_key)
    start_session(db, user, request, response)
    return user_out(user)


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    cfg = get_config()
    email = normalize_email(body.email)
    email_key, ip_key = f"login:email:{email}", f"login:ip:{ratelimit.client_ip(request)}"
    message = "Too many failed sign-ins. Wait 15 minutes or reset your password."
    ratelimit.check(db, email_key, cfg.login_failures_per_15min, QUARTER_HOUR, message)
    ratelimit.check(db, ip_key, cfg.login_failures_per_15min * 3, QUARTER_HOUR, message)
    user = db.scalar(select(User).where(User.email == email))
    if not verify_password(body.password, user.password_hash if user else None):
        ratelimit.hit(db, email_key, ip_key)
        hint = " This account uses Google sign-in." if user is not None and user.password_hash is None else ""
        raise field_error("password", "Email or password is incorrect." + hint, 401)
    ratelimit.clear(db, email_key)
    start_session(db, user, request, response)
    return user_out(user)


@router.post("/refresh")
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    try:
        return user_out(refresh_session(db, request.cookies.get(REFRESH_COOKIE), request, response))
    except HTTPException as e:
        out = JSONResponse({"detail": e.detail}, status_code=e.status_code)
        clear_cookies(out)  # a dead refresh token is removed from the browser
        return out


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_out(user)


@router.patch("/me")
def update_me(body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.name = body.name.strip()
    db.commit()
    return user_out(user)


@router.delete("/me")
def delete_me(
    body: DeleteAccountIn, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    """Deletes the account, every video and file it made, its ratings and quiz answers. Cannot be undone."""
    if normalize_email(body.confirm_email) != user.email:
        raise field_error("confirm_email", "Type your email address exactly to confirm.", 400)
    if user.password_hash is not None and not verify_password(body.password, user.password_hash):
        raise field_error("password", "Your password is incorrect.", 400)
    from ..models import Video, VideoStatus
    from ..storage import get_storage

    busy = db.scalar(select(Video.id).where(Video.user_id == user.id, Video.status.in_(VideoStatus.ACTIVE)))
    if busy:
        raise HTTPException(409, "A video is being made right now. Wait for it to finish, then delete the account.")
    get_storage().delete_prefix(user.id)
    db.delete(user)
    db.commit()
    clear_cookies(response)
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    end_session(db, request.cookies.get(REFRESH_COOKIE))
    clear_cookies(response)
    return {"ok": True}


@router.post("/logout-all")
def logout_all(response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    end_all_sessions(db, user)
    clear_cookies(response)
    return {"ok": True}


@router.post("/forgot")
def forgot(body: ForgotIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Always the same answer, so this cannot be used to find out who has an account."""
    email = normalize_email(body.email)
    answer = {"ok": True, "message": "If an account exists for that email, a reset link is on its way."}
    email_key, ip_key = f"reset:email:{email}", f"reset:ip:{ratelimit.client_ip(request)}"
    limit = get_config().reset_emails_per_hour
    ratelimit.check(db, ip_key, limit * 5, HOUR, "Too many reset requests. Try again in an hour.")
    ratelimit.hit(db, ip_key)
    user = db.scalar(select(User).where(User.email == email)) if EMAIL_RE.match(email) else None
    if user is None or ratelimit.count(db, email_key, HOUR) >= limit:
        return answer
    token = new_token()
    minutes = get_config().reset_token_minutes
    db.add(
        PasswordReset(user_id=user.id, token_hash=token_hash(token), expires_at=utcnow() + timedelta(minutes=minutes))
    )
    db.commit()
    ratelimit.hit(db, email_key)
    link = f"{get_config().frontend_origin}/reset-password?token={token}"
    background.add_task(
        send_email,
        user.email,
        "Reset your text2video password",
        f"Hi {user.name or ''},\n\nSomeone asked to reset the password for this account. "
        f"Open this link within {minutes} minutes to choose a new one:\n\n{link}\n\n"
        "If it was not you, ignore this email; your password stays the same.\n",
    )
    return answer


@router.post("/reset")
def reset(body: ResetIn, request: Request, response: Response, db: Session = Depends(get_db)):
    row = db.scalar(select(PasswordReset).where(PasswordReset.token_hash == token_hash(body.token)))
    if row is None or row.used_at is not None or as_utc(row.expires_at) < utcnow():
        raise field_error("token", "This reset link is invalid or has expired. Ask for a new one.", 400)
    user = db.get(User, row.user_id)
    check_new_password(body.password, user.email)
    user.password_hash = hash_password(body.password)
    user.email_verified = True  # opening the emailed link proves they own the address
    row.used_at = utcnow()
    end_all_sessions(db, user)  # a reset signs out every other browser, including an attacker's
    start_session(db, user, request, response)
    return user_out(user)


@router.post("/change-password")
def change_password(
    body: ChangePasswordIn,
    request: Request,
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Google-only accounts can set a first password without a current one."""
    if user.password_hash is not None and not verify_password(body.current_password, user.password_hash):
        raise field_error("current_password", "Your current password is incorrect.", 400)
    check_new_password(body.new_password, user.email)
    user.password_hash = hash_password(body.new_password)
    end_all_sessions(db, user)
    start_session(db, user, request, response)
    return user_out(user)


# ---------------------------------------------------------------- Google (OpenID Connect via Authlib)


def _google():
    from authlib.integrations.starlette_client import OAuth

    cfg = get_config()
    if not cfg.google_enabled:
        raise HTTPException(404, "Google sign-in is not set up (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET)")
    oauth = OAuth()
    oauth.register(
        "google",
        client_id=cfg.google_client_id,
        client_secret=cfg.google_client_secret,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )
    return oauth.google


def safe_next(path: str | None) -> str:
    """Only paths on our own frontend, never //other.site or https://other.site."""
    return path if path and path.startswith("/") and not path.startswith("//") and "\\" not in path else "/library"


@router.get("/google/login")
async def google_login(request: Request, next: str | None = None):
    client = _google()
    request.session["next"] = safe_next(next)
    return await client.authorize_redirect(
        request, f"{get_config().public_api_url}/auth/google/callback", prompt="select_account"
    )


@router.get("/google/callback")
async def google_callback(request: Request, db: Session = Depends(get_db)):
    from authlib.integrations.starlette_client import OAuthError

    client = _google()
    front = get_config().frontend_origin
    try:
        token = await client.authorize_access_token(request)
        info = token.get("userinfo") or await client.userinfo(token=token)
        user = google_user(db, dict(info))
    except (OAuthError, HTTPException) as e:
        reason = e.detail if isinstance(e, HTTPException) else "Google sign-in was cancelled or failed"
        return RedirectResponse(f"{front}/login?error={quote(str(reason))}", status_code=303)
    response = RedirectResponse(front + safe_next(request.session.pop("next", None)), status_code=303)
    start_session(db, user, request, response)
    return response
