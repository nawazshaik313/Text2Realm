"""FastAPI application.  Run:  uvicorn backend.app.main:app --reload --port 8000"""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.sessions import SessionMiddleware

from .config import get_config
from .routes import account, auth, health, study, videos

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def create_app() -> FastAPI:
    cfg = get_config()
    app = FastAPI(
        title="text2video-local",
        version="0.1.0",
        docs_url="/docs" if cfg.app_env != "production" else None,
        redoc_url=None,
    )
    allowed = {cfg.frontend_origin.rstrip("/"), cfg.public_api_url.rstrip("/")}

    @app.middleware("http")
    async def same_origin_writes(request: Request, call_next):
        # CSRF guard on top of SameSite cookies: a page on another site cannot make changes with your login.
        origin = request.headers.get("origin")
        if request.method in UNSAFE and origin and origin.rstrip("/") not in allowed:
            return JSONResponse({"detail": "Request from an unknown site was blocked"}, status_code=403)
        return await call_next(request)

    # Holds only the OAuth state while Google sign-in is in progress (10 minutes).
    app.add_middleware(
        SessionMiddleware,
        secret_key=cfg.signing_key,
        session_cookie="t2v_oauth",
        max_age=600,
        same_site="lax",
        https_only=cfg.production,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[cfg.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(videos.router)
    app.include_router(account.router)
    app.include_router(study.router)
    return app


app = create_app()
