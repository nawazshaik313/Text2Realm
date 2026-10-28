"""Request dependencies. Every route that touches user data depends on current_user."""
from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_config
from .db import get_db
from .models import User, Video

DEV_EMAIL = "local@localhost"


def current_user(db: Session = Depends(get_db)) -> User:
    # Phase A1 placeholder: with DEV_SINGLE_USER=true every request is the one local user.
    # Phase A3 replaces this with the signed-in user from the session cookie.
    if not get_config().dev_single_user:
        raise HTTPException(401, "Please sign in")
    user = db.scalar(select(User).where(User.email == DEV_EMAIL))
    if user is None:
        user = User(email=DEV_EMAIL, name="Local user", email_verified=True)
        db.add(user)
        db.commit()
    return user


def owned_video(video_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Video:
    """The video, only if it belongs to the signed-in user. Others get 404, so ids cannot be probed."""
    video = db.get(Video, video_id)
    if video is None or video.user_id != user.id:
        raise HTTPException(404, "Video not found")
    return video
