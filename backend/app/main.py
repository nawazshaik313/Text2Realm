"""FastAPI application.  Run:  uvicorn backend.app.main:app --reload --port 8000"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_config
from .routes import health, videos


def create_app() -> FastAPI:
    cfg = get_config()
    app = FastAPI(title="text2video-local", version="0.1.0",
                  docs_url="/docs" if cfg.app_env != "production" else None, redoc_url=None)
    app.add_middleware(CORSMiddleware, allow_origins=[cfg.frontend_origin], allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["*"])
    app.include_router(health.router)
    app.include_router(videos.router)
    return app


app = create_app()
