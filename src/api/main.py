"""FastAPI application for NEURAL COMMAND.

Run locally:
    .venv/bin/uvicorn src.api.main:app --reload --port 8000

Phase 1 exposes only the foundation - health, system status, configuration and
bundled sources. Analysis jobs, uploads, sessions and media arrive in later
phases; the computer-vision engine and its API are untouched.

Endpoints are documented at the root (`/health`, `/system`, `/config`,
`/sources`) and mirrored under `/api/v1/...` for the future React client. The
versioned mirror is intentionally excluded from the OpenAPI schema so each
operation appears exactly once.
"""
from __future__ import annotations

import os
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.api import API_VERSION
from src.profiles import PROJECT_SUBTITLE, PROJECT_TITLE
from src.api.middleware import RequestBodyLimitMiddleware
from src.api.routes import admin as admin_routes
from src.api.routes import anomalies as anomaly_routes
from src.api.routes import config as config_routes
from src.api.routes import evaluation as evaluation_routes
from src.api.routes import jobs as job_routes
from src.api.routes import live as live_routes
from src.api.routes import media as media_routes
from src.api.routes import project as project_routes
from src.api.routes import scene as scene_routes
from src.api.routes import sessions as session_routes
from src.api.routes import sources as source_routes
from src.api.routes import system as system_routes
from src.api.routes import tracks as track_routes
from src.api.routes import videos as video_routes
from src.api.routes import zones as zone_routes
from src.api.security import SecurityMiddleware

_DEFAULT_ORIGINS = ("http://localhost:5173,http://127.0.0.1:5173,"
                    "http://localhost:3000,http://127.0.0.1:3000")

_TAGS_METADATA = [
    {"name": "system", "description": "Liveness and measured runtime status."},
    {"name": "project", "description": "Project identity, scope and the four "
                                    "surveillance profiles (read-only)."},
    {"name": "config", "description": "Engine configuration: read, patch, reset."},
    {"name": "sources", "description": "Bundled sample footage with real metadata."},
    {"name": "videos", "description": "Validated video uploads."},
    {"name": "jobs", "description": "Background analysis jobs and progress."},
    {"name": "live", "description": "Live webcam capture: per-frame tracking and "
                                "stopping a capture into a persisted session."},
    {"name": "sessions", "description": "Persisted sessions: metadata, counts, summary."},
    {"name": "tracks", "description": "Tracked objects, observations and trajectories."},
    {"name": "anomalies", "description": "Suspicious/Irregular events and evidence."},
    {"name": "zones", "description": "Typed zones, geometry and lifecycle events."},
    {"name": "media", "description": "Preview frame media and availability metadata."},
    {"name": "scene", "description": "Calibration, movement baseline and deviations."},
    {"name": "evaluation", "description": "Ground-truth metrics, CSV and report exports."},
]


@asynccontextmanager
async def _lifespan(app: FastAPI):
    """Sweep expired uploads on start; cancel active jobs on shutdown."""
    from src.api.jobs import manager
    from src.api.live import manager as live_manager
    from src.api.uploads import cleanup_stale
    try:
        cleanup_stale(active_refs=manager.active_upload_refs())
    except OSError:
        pass
    # Optional retention: 0 keeps every session (the historical behaviour).
    try:
        from src.api.retention import purge_expired_sessions
        purge_expired_sessions()
    except Exception:                                  # noqa: BLE001
        pass
    yield
    manager.cancel_all()
    live_manager.cancel_all()
    manager.wait_idle(timeout=2.0)


def create_app() -> FastAPI:
    app = FastAPI(
        title="NEURAL COMMAND API",
        version=API_VERSION,
        summary=PROJECT_SUBTITLE,
        description=(
            "CCTV surveillance backend for object detection, tracking, "
            "movement intelligence, scene-aware anomaly detection and "
            "evidence-backed human review, built on the existing OpenCV "
            "pipeline, Kalman/Hungarian tracking, scene calibration and "
            "rule + Isolation Forest scoring. Session, track, anomaly, "
            "scene, evaluation and media analytics return the session's "
            "persisted results; fields that were never recorded are null "
            "with an explanation. `GET /project` states the project scope, "
            "the four application profiles and the implementation state of "
            "each analytical stage."),
        openapi_tags=_TAGS_METADATA,
        lifespan=_lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    app.state.started_monotonic = time.monotonic()

    origins = [o.strip() for o in
               os.environ.get("NEURAL_ALLOWED_ORIGINS", _DEFAULT_ORIGINS).split(",")
               if o.strip()]
    # Add the body guard first so CORS is the outer layer and can decorate its
    # 413 responses with the same headers as every other API response. The
    # optional token gate sits inside CORS and outside the body guard.
    app.add_middleware(RequestBodyLimitMiddleware)
    app.add_middleware(SecurityMiddleware)
    app.add_middleware(CORSMiddleware, allow_origins=origins,
                       allow_methods=["*"], allow_headers=["*"])

    routers = (system_routes.router, config_routes.router,
               project_routes.router, source_routes.router)
    for router in routers:
        app.include_router(router)
    for router in routers:                    # versioned mirror for the SPA
        app.include_router(router, prefix="/api/v1", include_in_schema=False)
    for router in (video_routes.router, job_routes.router,
                   live_routes.router, admin_routes.router):
        app.include_router(router, prefix="/api/v1")
        app.include_router(router, prefix="", include_in_schema=False)
    analytics_routers = (session_routes.router, track_routes.router,
                         anomaly_routes.router, media_routes.router,
                         scene_routes.router, evaluation_routes.router,
                         zone_routes.router)
    for router in analytics_routers:
        app.include_router(router, prefix="/api/v1")
        app.include_router(router, prefix="", include_in_schema=False)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request,
                                exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={
            "error": {
                "code": "validation_error",
                "message": "Request validation failed.",
                "detail": jsonable_encoder(exc.errors()),
            }
        })

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request,
                          exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail
        if isinstance(detail, dict) and "error" in detail:
            content = detail
        else:
            content = {"error": {"code": f"http_{exc.status_code}",
                                 "message": str(detail)}}
        return JSONResponse(status_code=exc.status_code,
                            content=jsonable_encoder(content),
                            headers=getattr(exc, "headers", None))

    # --- Bundled console ---------------------------------------------------
    # A production image builds the React console into frontend/dist and this
    # process serves it, so one container is the whole application. Without a
    # build nothing is mounted and the API surface is exactly as before (the
    # console runs on Vite in development).
    console_root = _ROOT / "frontend" / "dist"
    console_index = console_root / "index.html"
    if (console_root / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=console_root / "assets"),
                  name="console-assets")

    # Client-side routes the console owns; any other unknown path stays a JSON
    # 404 so an unknown API endpoint never returns index.html.
    console_routes = {"", "video-studio", "tracks", "anomalies", "scene",
                      "zones", "evaluation", "settings"}

    def _console_file(path: str) -> Path | None:
        """A built file inside frontend/dist, or None (also blocks traversal)."""
        candidate = (console_root / path).resolve()
        if console_root.resolve() in candidate.parents and candidate.is_file():
            return candidate
        return None

    @app.get("/", include_in_schema=False)
    def root(request: Request):
        # A browser gets the console; an API client keeps the documented JSON
        # root, so the health/docs contract is unchanged.
        if console_index.is_file() and "text/html" in request.headers.get(
                "accept", ""):
            return FileResponse(console_index,
                                headers={"Cache-Control": "no-store"})
        return {"name": "NEURAL COMMAND API", "version": API_VERSION,
                "docs": "/docs", "openapi": "/openapi.json",
                "health": "/health"}

    @app.middleware("http")
    async def console_deep_link(request: Request, call_next):
        """Serve the console shell for a browser deep link.

        Some legacy API aliases share a name with a console page (`/zones`,
        `/anomalies`). A browser navigation accepts text/html, so it gets the
        SPA shell and the client-side router; an API client that accepts JSON
        still reaches the legacy endpoint. No API contract changes.
        """
        path = request.url.path.strip("/")
        browser = "text/html" in request.headers.get("accept", "")
        first = path.split("/", 1)[0]
        if (request.method == "GET" and browser and console_index.is_file()
                and not path.startswith(("api/", "assets/"))
                and first in console_routes):
            return FileResponse(console_index,
                                headers={"Cache-Control": "no-store"})
        return await call_next(request)

    if console_index.is_file():
        @app.get("/{full_path:path}", include_in_schema=False)
        def console(full_path: str):
            static = _console_file(full_path)
            if static is not None:
                return FileResponse(static)
            if full_path.split("/", 1)[0] not in console_routes:
                raise HTTPException(status_code=404, detail="Not Found")
            return FileResponse(console_index,
                                headers={"Cache-Control": "no-store"})

    return app


app = create_app()
