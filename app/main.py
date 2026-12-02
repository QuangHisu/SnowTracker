"""ASGI entry point and application lifecycle. Run uvicorn app.main:app."""

from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import register_error_handlers
from app.api.routes import router
from app.bootstrap import build_service
from app.config import Settings


def create_app(settings: Settings | None = None):
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app):
        async with httpx.AsyncClient(
            timeout=settings.request_timeout_seconds, follow_redirects=True
        ) as client:
            app.state.http_client = client
            app.state.service = build_service(settings, client)
            yield

    app = FastAPI(
        title="SnowTracker Server",
        version="1.0.0",
        lifespan=lifespan,
        description="Montréal winter route comparison. Demo mode is synthetic; live estimates are not pavement measurements.",
    )
    app.state.settings = settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Authorization"],
    )
    register_error_handlers(app)
    app.include_router(router)

    @app.middleware("http")
    async def no_store(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/health")
    def health():
        return {"status": "ok", "mode": settings.app_mode, "version": "1.0.0"}

    return app


app = create_app()
