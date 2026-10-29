"""Sign-up, login, cookies, refresh rotation, logout everywhere, password reset, Google linking, rate limits."""

import json
import re
from datetime import timedelta

import pytest
from fastapi import HTTPException

from backend.app import auth
from backend.app.models import AuthSession, User, Video

from .conftest import PASSWORD, new_client


def signup(c, email="b@example.com", password=PASSWORD, name="B"):
    return c.post("/auth/signup", json={"name": name, "email": email, "password": password})


def test_signup_sets_httponly_cookies_and_me_works(anon):
    r = signup(anon, email="  New@Example.COM ")
    assert r.status_code == 201, r.text
    assert r.json()["email"] == "new@example.com" and r.json()["has_password"] is True
    cookies = r.headers.get_list("set-cookie")
    access = next(c for c in cookies if c.startswith("t2v_access="))
    refresh = next(c for c in cookies if c.startswith("t2v_refresh="))
    assert "HttpOnly" in access and "samesite=lax" in access.lower() and "Path=/" in access
    assert "HttpOnly" in refresh and "Path=/auth" in refresh
    assert anon.get("/auth/me").json()["email"] == "new@example.com"


def test_password_is_hashed_with_argon2(anon, db):
    signup(anon)
    user = db.query(User).filter_by(email="b@example.com").one()
    assert user.password_hash.startswith("$argon2id$") and PASSWORD not in user.password_hash


@pytest.mark.parametrize(
    "email,password,field",
    [
        ("not-an-email", PASSWORD, "email"),
        ("b@example.com", "short1", "password"),
        ("b@example.com", "onlyletters", "password"),
        ("b@example.com", "password1", "password"),
    ],
)
def test_signup_explains_what_is_wrong(anon, email, password, field):
    r = signup(anon, email=email, password=password)
    assert r.status_code == 422 and r.json()["detail"]["field"] == field and r.json()["detail"]["message"]


def test_duplicate_email_is_rejected(client):
    r = signup(client, email="A@example.com")
    assert r.status_code == 409 and "already exists" in r.json()["detail"]["message"]


def test_login_and_wrong_password(app, client):
    with new_client(app) as c:
        bad = c.post("/auth/login", json={"email": "a@example.com", "password": "wrong password 1"})
        assert bad.status_code == 401 and bad.json()["detail"]["message"].startswith("Email or password is incorrect")
        assert c.post("/auth/login", json={"email": "nobody@example.com", "password": PASSWORD}).status_code == 401
        assert c.get("/auth/me").status_code == 401
        assert c.post("/auth/login", json={"email": "A@Example.com", "password": PASSWORD}).status_code == 200
        assert c.get("/auth/me").status_code == 200


def test_api_needs_login(anon):
    assert anon.get("/api/videos").status_code == 401
    assert anon.post("/api/videos", data={"options": json.dumps({"topic": "x"})}).status_code == 401


def test_forged_or_expired_access_token_is_refused(client, monkeypatch):
    client.cookies.set("t2v_access", "not.a.jwt", path="/")
    assert client.get("/auth/me").status_code == 401
    client.cookies.clear()
    from backend.app.config import get_config

    monkeypatch.setattr(get_config(), "access_token_minutes", -1)
    client.post("/auth/login", json={"email": "a@example.com", "password": PASSWORD})
    assert client.get("/auth/me").status_code == 401  # expired at once
    monkeypatch.setattr(get_config(), "access_token_minutes", 15)
    assert client.post("/auth/refresh").status_code == 200  # the refresh token still works
    assert client.get("/auth/me").status_code == 200


def test_refresh_rotates_and_reused_old_token_ends_the_login(client, db, monkeypatch):
    old = client.cookies.get("t2v_refresh")
    assert client.post("/auth/refresh").status_code == 200
    new = client.cookies.get("t2v_refresh")
    assert new and new != old
    # a second request with the old token inside the grace window (two tabs) still works
    with new_client(client.app) as tab:
        tab.cookies.set("t2v_refresh", old, path="/auth")
        assert tab.post("/auth/refresh").status_code == 200
    # long after: the old token coming back means it was copied -> the whole login ends
    monkeypatch.setattr(auth, "ROTATION_GRACE", timedelta(seconds=-1))
    with new_client(client.app) as thief:
        thief.cookies.set("t2v_refresh", old, path="/auth")
        r = thief.post("/auth/refresh")
        assert r.status_code == 401 and any(c.startswith('t2v_refresh=""') for c in r.headers.get_list("set-cookie"))
    assert client.post("/auth/refresh").status_code == 401


def test_logout_ends_this_browser_only(app, client):
    with new_client(app) as other:
        other.post("/auth/login", json={"email": "a@example.com", "password": PASSWORD})
        assert client.post("/auth/logout").json() == {"ok": True}
        assert client.get("/auth/me").status_code == 401 and client.post("/auth/refresh").status_code == 401
        assert other.get("/auth/me").status_code == 200


def test_logout_everywhere_also_kills_live_access_tokens(app, client):
    with new_client(app) as other:
        other.post("/auth/login", json={"email": "a@example.com", "password": PASSWORD})
        assert other.get("/auth/me").status_code == 200
        assert client.post("/auth/logout-all").status_code == 200
        assert other.get("/auth/me").status_code == 401  # its access token is still unexpired
        assert other.post("/auth/refresh").status_code == 401


def reset_link(capsys_or_list):
    return re.search(r"reset-password\?token=([\w-]+)", "".join(capsys_or_list)).group(1)


def test_forgot_and_reset_password(app, client, monkeypatch):
    sent = []
    monkeypatch.setattr("backend.app.routes.auth.send_email", lambda to, subject, body: sent.append(body))
    for email in ("a@example.com", "nobody@example.com"):  # same answer whether or not the account exists
        r = client.post("/auth/forgot", json={"email": email})
        assert r.status_code == 200 and "If an account exists" in r.json()["message"]
    assert len(sent) == 1
    token = reset_link(sent)
    with new_client(app) as c:
        assert c.post("/auth/reset", json={"token": token, "password": "short"}).status_code == 422
        r = c.post("/auth/reset", json={"token": token, "password": "brand new pass 7"})
        assert r.status_code == 200 and c.get("/auth/me").status_code == 200
        assert c.post("/auth/reset", json={"token": token, "password": "another pass 8"}).status_code == 400  # used
    assert client.get("/auth/me").status_code == 401  # the old browser was signed out
    assert (
        client.post("/auth/login", json={"email": "a@example.com", "password": "brand new pass 7"}).status_code == 200
    )


def test_dev_reset_email_is_printed(client, capsys):
    client.post("/auth/forgot", json={"email": "a@example.com"})
    out = capsys.readouterr().out
    assert "SMTP_HOST is empty" in out and "http://localhost:3000/reset-password?token=" in out


def test_change_password(client):
    r = client.post("/auth/change-password", json={"current_password": "nope", "new_password": "fresh pass 99"})
    assert r.status_code == 400 and r.json()["detail"]["field"] == "current_password"
    r = client.post("/auth/change-password", json={"current_password": PASSWORD, "new_password": "fresh pass 99"})
    assert r.status_code == 200 and client.get("/auth/me").status_code == 200


def test_login_is_rate_limited(client, monkeypatch):
    from backend.app.config import get_config

    monkeypatch.setattr(get_config(), "login_failures_per_15min", 3)
    codes = [
        client.post("/auth/login", json={"email": "a@example.com", "password": "bad pass 1"}).status_code
        for _ in range(4)
    ]
    assert codes == [401, 401, 401, 429]
    r = client.post("/auth/login", json={"email": "a@example.com", "password": PASSWORD})
    assert r.status_code == 429 and "Retry-After" in r.headers  # even the right password waits


def test_video_creation_is_rate_limited(client, monkeypatch):
    from backend.app.config import get_config

    monkeypatch.setattr(get_config(), "max_queued_videos", 2)
    make = lambda: client.post("/api/videos", data={"options": json.dumps({"topic": "Ohm's law"})}).status_code
    assert [make(), make(), make()] == [201, 201, 429]


def test_each_user_sees_only_their_videos(app, client):
    vid = client.post("/api/videos", data={"options": json.dumps({"topic": "mine"})}).json()["id"]
    with new_client(app) as b:
        signup(b)
        assert b.get("/api/videos").json() == []
        assert b.get(f"/api/videos/{vid}").status_code == 404
        assert b.get(f"/api/videos/{vid}/events").status_code == 404


def test_cross_site_writes_are_blocked(client):
    r = client.post("/auth/logout-all", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    assert client.post("/auth/logout", headers={"Origin": "http://localhost:3000"}).status_code == 200


GOOGLE = {"sub": "g-123", "email": "a@example.com", "email_verified": True, "name": "A G", "picture": "https://p/x.png"}


def test_google_links_to_existing_verified_account(client, db):
    u = db.query(User).filter_by(email="a@example.com").one()
    u.email_verified = True
    db.commit()
    linked = auth.google_user(db, dict(GOOGLE))
    assert linked.id == u.id and linked.google_id == "g-123" and linked.password_hash is not None
    assert auth.google_user(db, {**GOOGLE, "email": "changed@example.com"}).id == u.id  # found by Google id


def test_google_takes_over_unverified_password_account(client, db):
    """Someone signed up with this email without owning it: Google proves ownership, their password is removed."""
    linked = auth.google_user(db, dict(GOOGLE))
    assert linked.password_hash is None and linked.email_verified
    assert client.get("/auth/me").status_code == 401


def test_google_new_user_and_unverified_email(db, env):
    new = auth.google_user(db, {**GOOGLE, "sub": "g-9", "email": "New@Gmail.com"})
    assert new.email == "new@gmail.com" and new.name == "A G" and new.avatar_url
    with pytest.raises(HTTPException, match="not verified"):
        auth.google_user(db, {**GOOGLE, "sub": "g-10", "email": "x@example.com", "email_verified": False})


def test_google_routes(anon, monkeypatch):
    assert anon.get("/auth/providers").json() == {"password": True, "google": False}
    assert anon.get("/auth/google/login", follow_redirects=False).status_code == 404
    from backend.app.config import get_config

    monkeypatch.setattr(get_config(), "google_client_id", "id.apps.googleusercontent.com")
    monkeypatch.setattr(get_config(), "google_client_secret", "secret")
    assert anon.get("/auth/providers").json()["google"] is True

    class FakeGoogle:
        async def authorize_access_token(self, request):
            return {"userinfo": {**GOOGLE, "sub": "g-55", "email": "g@example.com"}}

    monkeypatch.setattr("backend.app.routes.auth._google", lambda: FakeGoogle())
    r = anon.get("/auth/google/callback", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "http://localhost:3000/library"
    assert anon.get("/auth/me").json()["google_linked"] is True


@pytest.mark.parametrize(
    "path,expected",
    [("/create", "/create"), ("//evil.com", "/library"), ("https://evil.com", "/library"), (None, "/library")],
)
def test_google_next_only_allows_own_pages(path, expected):
    from backend.app.routes.auth import safe_next

    assert safe_next(path) == expected


def test_deleting_user_removes_sessions(client, db):
    u = db.query(User).filter_by(email="a@example.com").one()
    db.delete(u)
    db.commit()
    assert db.query(AuthSession).count() == 0 and db.query(Video).count() == 0
