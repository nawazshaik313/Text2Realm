"""Request dependencies. Every route that touches user data depends on current_user."""

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .auth import ACCESS_COOKIE
from .db import get_db
from .models import User, Video
from .security import read_access_token


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """The signed-in user from the access cookie. 401 tells the browser to call /auth/refresh and retry once."""
    claims = read_access_token(request.cookies.get(ACCESS_COOKIE, ""))
    user = db.get(User, claims["sub"]) if claims else None
    if user is None or claims.get("tv") != user.token_version:
        raise HTTPException(401, "Please sign in")
    return user


def owned_video(video_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Video:
    """The video, only if it belongs to the signed-in user. Others get 404, so ids cannot be probed."""
    video = db.get(Video, video_id)
    if video is None or video.user_id != user.id:
        raise HTTPException(404, "Video not found")
    return video
