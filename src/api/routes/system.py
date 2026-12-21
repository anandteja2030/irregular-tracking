"""Health and runtime/system status."""
from __future__ import annotations

import platform
import sys
import time
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from config.config import load_config
from src.api import API_VERSION
from src.api.probe import VIDEO_EXTENSIONS
from src.api.settings import settings as api_settings
from src.api.uploads import ALLOWED_EXTENSIONS, ALLOWED_MIME_TYPES
from src.video.object_detector import get_object_detector

router = APIRouter(tags=["system"])


def _pkg(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def _database_status() -> dict:
    """Persistence facts an operator needs before choosing a deployment."""
    import sqlite3
    from pathlib import Path

    from src.analysis.migrations import migration_status
    from src.api.retention import retention_config

    cfg = load_config()
    path = Path(cfg.paths.db)
    base = {
        "engine": "sqlite",
        "file": path.name,
        "recommendation": (
            "SQLite suits one API instance on a persistent disk. Use "
            "PostgreSQL for several workers, services or concurrent "
            "operators; serverless temporary storage is never safe."),
        "retention": retention_config(),
    }
    if not path.is_file():
        return {**base, "exists": False, "note": "Created on first write."}
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5.0)
        try:
            migrations = migration_status(conn)
            journal = conn.execute("PRAGMA journal_mode").fetchone()[0]
            user_version = conn.execute("PRAGMA user_version").fetchone()[0]
        finally:
            conn.close()
    except sqlite3.DatabaseError as exc:
        return {**base, "exists": True, "error": str(exc)}
    return {**base, "exists": True, "journal_mode": journal,
            "user_version": int(user_version), "migrations": migrations,
            "wal_present": path.with_name(path.name + "-wal").is_file(),
            "backup": "scripts/backup_db.py (online, consistent copy)"}


def _rtsp_status() -> dict:
    """Measured RTSP capability of this runtime, with its deployment limits."""
    try:
        from src.ingest.rtsp import has_rtsp_backend, list_cameras, secrets_status
        from src.api.rtsp import manager as rtsp_manager
        available = has_rtsp_backend()
        cameras = list_cameras()
        secrets = secrets_status()
        active = len(rtsp_manager.list())
    except Exception as exc:                           # noqa: BLE001
        return {"available": False, "optional": True, "error": str(exc)}
    return {
        "available": available,
        "optional": True,
        "deployment_dependent": True,
        "configured_count": len(cameras),
        "cameras": [camera["camera_id"] for camera in cameras],
        "active_captures": active,
        "secrets": secrets,
        "serverless_note": (
            "RTSP needs a long-lived worker on a server, container or edge "
            "device. Serverless platforms such as Vercel cannot ingest an "
            "RTSP stream."),
        "credentials_note": (
            "Stream URLs and passwords stay in server-side configuration and "
            "are never returned by this API or shown in the console."),
    }


def _performance_status() -> dict:
    """Stage 13: measured live counters and configured resource limits."""
    from src.api.jobs import manager as job_manager
    from src.api.live import MAX_LIVE_FRAMES, MAX_LIVE_SESSIONS
    from src.api.live import manager as live_manager
    from src.api.rtsp import (MAX_RTSP_FRAMES, MAX_RTSP_SESSIONS,
                              manager as rtsp_manager)
    from src.core.analysis_service import MAX_PREVIEW_FRAMES
    from src.observability.performance import performance

    jobs = job_manager.stats()
    live = live_manager.active()
    rtsp = rtsp_manager.list()
    live_tracks = 0
    for item in live:
        counts = item.get("counts") or {}
        live_tracks += int(counts.get("objects_now") or 0)
    rtsp_tracks = sum(int(item.get("tracks_seen") or 0) for item in rtsp)
    limits = {
        "job_workers": jobs["workers"],
        "max_queued_jobs": jobs["max_queued"],
        "max_live_sessions": int(MAX_LIVE_SESSIONS),
        "max_rtsp_sessions": int(MAX_RTSP_SESSIONS),
        "max_live_frames": int(MAX_LIVE_FRAMES),
        "max_rtsp_frames": int(MAX_RTSP_FRAMES),
        "max_preview_frames": int(MAX_PREVIEW_FRAMES),
        "max_frames_cap": int(api_settings.max_frames_cap),
        "inference_stride_file": int(api_settings.inference_stride_file),
        "inference_stride_live": int(api_settings.inference_stride_live),
        "live_frames": "synchronous request processing; HTTP is the backpressure",
        "rtsp_frames": "read inline per frame; no growing frame queue",
    }
    active = {
        "jobs": jobs["active"],
        "jobs_running": jobs["running"],
        "jobs_queued": jobs["queued"],
        "live_captures": len(live),
        "rtsp_captures": len(rtsp),
        "active_cameras": len(live) + len(rtsp),
        "active_tracks": live_tracks + rtsp_tracks,
    }
    queues = {"jobs": jobs}
    return performance.snapshot(limits=limits, active=active, queues=queues)


@router.get("/performance", summary="Measured performance and resource limits")
def performance_status() -> dict:
    return _performance_status()


def _readiness() -> tuple[bool, dict]:
    """Stage 15: model and database readiness, separate from /health.

    /health only proves the process answers. /ready also proves the detector
    loaded its model files and the database is reachable and migrated.
    """
    import os
    import sqlite3

    from src.analysis.migrations import migration_status

    cfg = load_config()
    db_ok = False
    # Public payload: booleans and schema numbers only. No file path, no
    # exception text. Authenticated operators get the detail from /status.
    db_detail: dict = {}
    try:
        path = Path(cfg.paths.db)
        if not path.is_file():
            db_detail["reason"] = "database file does not exist"
        else:
            conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5.0)
            try:
                conn.execute("SELECT 1").fetchone()
                status = migration_status(conn)
            finally:
                conn.close()
            pending = status.get("pending") or []
            db_ok = not pending
            db_detail.update({"current": status.get("current"),
                              "pending": pending})
    except Exception:                                  # noqa: BLE001
        db_detail["reason"] = "database is not reachable"

    detector = get_object_detector()
    model_ok = bool(detector.available)
    model_detail = {
        "name": "YOLOv4-tiny (COCO)",
        "available": model_ok,
        "backend": detector.backend,
        "load_ms": detector.load_ms,
        "input_size": int(cfg.detector.input_size),
        "note": "Model files are loaded once per process; /health does not "
                "prove the detector loaded. This check does.",
    }
    if not model_ok:
        model_detail["reason"] = "detector model is not loaded"
    ready = bool(db_ok and model_ok)
    environment = (os.environ.get("ENVIRONMENT", "").strip()
                   or os.environ.get("NEURAL_ENV", "").strip()
                   or "development")
    return ready, {
        "status": "ready" if ready else "not_ready",
        "environment": environment,
        "checks": {"database": {"ok": db_ok, **db_detail},
                   "model": model_detail},
    }


@router.get("/ready", summary="Readiness: database and detector model")
def ready() -> JSONResponse:
    ok, payload = _readiness()
    return JSONResponse(status_code=200 if ok else 503, content=payload)


def _detector_status(cfg) -> dict:
    """Measured detector capability: what it is, and what it will not name."""
    detector = get_object_detector()
    allowed = detector.allowed_classes
    supported = detector.supported_classes
    return {
        "model": "YOLOv4-tiny (COCO)",
        "backend": "OpenCV DNN, CPU",
        "available": detector.available,
        "unavailable_reason": detector.error,
        # `classes` stays the allow-list for older clients. The complete list the
        # model file really knows is `supported_classes`.
        "classes": allowed,
        "allowed_classes": allowed,
        "supported_classes": supported,
        "supported_class_count": len(supported),
        "classes_all": not allowed,
        "classes_note": (
            "Empty allow-list: every COCO class the model knows can become a "
            "track." if not allowed else
            "Detections outside this allow-list are not tracked. Only classes "
            "the model names are reported; the colour/contour engine used for "
            "synthetic clips reports no class at all."),
        "confidence": cfg.detector.confidence,
        "uncertain_confidence": cfg.detector.uncertain_confidence,
        "uncertain_note": (
            "Detector scores between uncertain_confidence and confidence are "
            "kept as objects with an unknown class and their real score. "
            "They are never given an invented label."),
        "nms_iou": cfg.detector.nms_iou,
        "input_size": cfg.detector.input_size,
    }


@router.get("/health", summary="Liveness probe")
def health(request: Request) -> dict:
    """Always cheap: no disk I/O, no config reads beyond the app start time."""
    started = getattr(request.app.state, "started_monotonic", time.monotonic())
    return {
        "status": "ok",
        "version": API_VERSION,
        "uptime_s": round(time.monotonic() - started, 1),
    }


@router.get("/system", summary="Runtime, dependency and storage status")
def system_status() -> dict:
    """Measured environment facts only - no invented capability flags."""
    cfg = load_config()
    db_path = Path(cfg.paths.db)
    samples_dir = Path(cfg.paths.samples)
    output_dir = Path(cfg.paths.output)

    db_bytes = db_path.stat().st_size if db_path.is_file() else 0
    try:
        samples = sorted(p for p in samples_dir.iterdir()
                         if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS)
    except OSError:
        samples = []
    try:
        output_files = [p for p in output_dir.iterdir() if p.is_file()]
    except OSError:
        output_files = []

    return {
        "version": API_VERSION,
        "python": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "packages": {
            "fastapi": _pkg("fastapi"),
            "pydantic": _pkg("pydantic"),
            "numpy": _pkg("numpy"),
            "opencv-python": _pkg("opencv-python")
            or _pkg("opencv-python-headless"),
            "scikit-learn": _pkg("scikit-learn"),
            "pandas": _pkg("pandas"),
            "scipy": _pkg("scipy"),
        },
        "storage": {
            "db": {"path": str(db_path), "exists": db_path.is_file(),
                   "bytes": db_bytes},
            "samples": {"path": str(samples_dir), "exists": samples_dir.is_dir(),
                        "videos": len(samples),
                        "bytes": sum(p.stat().st_size for p in samples)},
            "output": {"path": str(output_dir), "exists": output_dir.is_dir(),
                       "files": len(output_files),
                       "bytes": sum(p.stat().st_size for p in output_files)},
        },
        "runtime": {"executable": sys.executable, "pid": __import__("os").getpid()},
        # Display-safe runtime limits. These are the same values enforced by
        # the upload stream and job admission checks, not illustrative defaults.
        "limits": {
            "max_upload_bytes": api_settings.max_upload_bytes,
            "upload_ttl_s": api_settings.upload_ttl_s,
            "max_workers": api_settings.max_workers,
            "max_frames_cap": api_settings.max_frames_cap,
        },
        "formats": {
            "extensions": sorted(ALLOWED_EXTENSIONS),
            "mime_types": sorted(ALLOWED_MIME_TYPES),
        },
        # What the detector can name, stated instead of assumed. `available`
        # is a real load result (the shared detector instance), not a flag.
        "detector": _detector_status(cfg),
        "database": _database_status(),
        # Stage 8.3: RTSP is optional and deployment-dependent. `available` is
        # a real backend probe, and `configured_count` counts server-side
        # aliases only. Passwords are never included.
        "rtsp": _rtsp_status(),
        "configuration": {
            "writable": True,
            "persistence": "process_local",
            "resets_on_restart": True,
            "paths_read_only": True,
        },
    }
