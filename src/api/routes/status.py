"""Operator-facing system status (Stage 16).

One authenticated endpoint answers the operational questions: is the backend
up, is the database healthy, did the model load, what is processing now, are
cameras connected, when did the last analysis succeed, what failed, is storage
healthy, when was the last backup, and what security posture is active.

It never returns a stack trace, a credential or an absolute file path. Only
authenticated accounts with ``system:read`` can call it.
"""
from __future__ import annotations

import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Request

from config.config import load_config
from src.api import API_VERSION
from src.api.backups import disk_usage, maintenance_state
from src.api.jobs import ACTIVE_STATES, manager as job_manager
from src.api.live import manager as live_manager
from src.api.monitoring import error_summary
from src.api.origins import allowed_origins
from src.api.retention import retention_config
from src.api.rtsp import manager as rtsp_manager
from src.auth import store
from src.video.object_detector import get_object_detector

router = APIRouter(tags=["system"])

_MAX_SCAN = 20_000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _dir_bytes(path: Path) -> dict:
    """Bounded size scan; a huge directory reports what it measured."""
    total = 0
    files = 0
    try:
        for root, _dirs, names in os.walk(path):
            for name in names:
                try:
                    total += (Path(root) / name).stat().st_size
                    files += 1
                except OSError:
                    continue
                if files >= _MAX_SCAN:
                    return {"bytes": total, "files": files,
                            "truncated": True}
    except OSError as exc:
        return {"bytes": 0, "files": 0,
                "error": f"{type(exc).__name__}"}
    return {"bytes": total, "files": files, "truncated": False}


def _database() -> dict:
    from src.analysis.migrations import migration_status

    path = Path(load_config().paths.db)
    detail: dict = {
        "engine": "sqlite",
        "file": path.name,
        "exists": path.is_file(),
        "ok": False,
    }
    if not path.is_file():
        detail["note"] = "The database file is created on first write."
        return detail
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5.0)
        try:
            conn.execute("SELECT 1").fetchone()
            status = migration_status(conn)
            journal = conn.execute("PRAGMA journal_mode").fetchone()[0]
        finally:
            conn.close()
        pending = status.get("pending") or []
        detail.update({
            "ok": not pending,
            "schema": status.get("current"),
            "pending": pending,
            "journal_mode": journal,
            "bytes": path.stat().st_size,
            "wal_present": path.with_name(path.name + "-wal").is_file(),
        })
    except Exception as exc:                           # noqa: BLE001
        detail["error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
    return detail


def _model() -> dict:
    detector = get_object_detector()
    cfg = load_config()
    return {
        "ok": bool(detector.available),
        "name": "YOLOv4-tiny (COCO)",
        "available": bool(detector.available),
        "backend": detector.backend,
        "load_ms": detector.load_ms,
        "input_size": int(cfg.detector.input_size),
        "error": detector.error,
        "note": ("Model files load once per process. /health does not prove "
                 "the detector loaded; this check does."),
    }


def _jobs() -> dict:
    stats = job_manager.stats()
    _total, jobs = job_manager.list(limit=200)
    active = [job for job in jobs if job["state"] in ACTIVE_STATES]
    failed = [job for job in jobs if job["state"] == "failed"]
    completed = [job for job in jobs if job["state"] == "completed"]
    return {
        "active": len(active),
        "queued": stats.get("queued", 0),
        "running": stats.get("running", 0),
        "workers": stats.get("workers"),
        "max_queued": stats.get("max_queued"),
        "active_jobs": [
            {"job_id": job["job_id"], "session_id": job["session_id"],
             "state": job["state"], "stage": job["stage"],
             "processed": job["progress"]["processed"],
             "percent": job["progress"]["percent"]}
            for job in active[:10]
        ],
        "recent_completed": [
            {"job_id": job["job_id"], "session_id": job["session_id"],
             "ended_ts": job["timings"]["ended_ts"]}
            for job in completed[:5]
        ],
        "failures": [
            {"job_id": job["job_id"], "session_id": job["session_id"],
             "ended_ts": job["timings"]["ended_ts"],
             "code": (job.get("error") or {}).get("code"),
             "message": (job.get("error") or {}).get("message")}
            for job in failed[:10]
        ],
        "failure_count": len(failed),
    }


def _cameras() -> dict:
    try:
        from src.api.routes.cameras import _all as all_cameras
        cameras = all_cameras()
    except Exception as exc:                           # noqa: BLE001
        return {"ok": False, "total": 0, "items": [],
                "error": f"{type(exc).__name__}: {str(exc)[:160]}"}
    counts: dict[str, int] = {}
    for camera in cameras:
        state = camera.get("state") or {}
        connection = state.get("connection", "unknown")
        counts[connection] = counts.get(connection, 0) + 1
    return {
        "ok": True,
        "total": len(cameras),
        "streaming": counts.get("streaming", 0),
        "processing": sum(1 for c in cameras
                          if (c.get("state") or {}).get("processing")),
        "by_connection": counts,
        "items": [
            {"camera_id": camera["camera_id"],
             "label": camera.get("label"),
             "kind": camera.get("kind"),
             "enabled": camera.get("enabled"),
             "connection": (camera.get("state") or {}).get("connection"),
             "last_session_ts": camera.get("last_session_ts")}
            for camera in cameras[:20]
        ],
    }


def _last_analysis() -> dict | None:
    path = Path(load_config().paths.db)
    if not path.is_file():
        return None
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT session, source, kind, frames, ended_ts FROM run_stats"
                " WHERE ended_ts IS NOT NULL ORDER BY ended_ts DESC LIMIT 1"
            ).fetchone()
        finally:
            conn.close()
    except sqlite3.DatabaseError:
        return None
    if row is None:
        return None
    return {"session": row["session"], "source": row["source"],
            "kind": row["kind"], "frames": row["frames"],
            "ended_ts": row["ended_ts"]}


def _storage() -> dict:
    from src.api.settings import settings as api_settings

    cfg = load_config()
    db = Path(cfg.paths.db)
    uploads = Path(api_settings.upload_dir)
    output = Path(cfg.paths.output)
    data_dir = db.parent
    writable = False
    try:
        probe = data_dir / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        writable = True
    except OSError:
        writable = False
    return {
        "ok": writable,
        "data_dir_writable": writable,
        "disk": disk_usage(data_dir),
        "database_bytes": db.stat().st_size if db.is_file() else 0,
        "uploads": _dir_bytes(uploads),
        "output": _dir_bytes(output),
        "note": ("Sizes are measured now. A write probe proves the data "
                 "directory is writable; it is removed immediately."),
    }


def _security() -> dict:
    return {
        "https_only": os.environ.get("NEURAL_HTTPS_ONLY", "").strip() == "1",
        "auth_mode": "on" if store.auth_enabled() else "off",
        "cookie_secure": store.cookie_secure(),
        "cookie_samesite": store.cookie_samesite(),
        "cors_origins": allowed_origins(),
        "rate_limit_per_min": os.environ.get("NEURAL_RATE_LIMIT_PER_MIN",
                                             "300"),
        "upload_rate_per_min": os.environ.get("NEURAL_UPLOAD_RATE_PER_MIN",
                                              "30"),
        "max_upload_mb": os.environ.get("MAX_UPLOAD_SIZE_MB", "256"),
        "note": ("Secrets are never included. Cookies are HttpOnly; CSRF is "
                 "a double-submit token."),
    }


@router.get("/status", summary="Operator system status")
def operator_status(request: Request) -> dict:
    started = getattr(request.app.state, "started_monotonic", time.monotonic())
    database = _database()
    model = _model()
    storage = _storage()
    jobs = _jobs()
    cameras = _cameras()
    last = _last_analysis()
    backend_ok = True
    overall = "ok"
    if not database.get("ok") or not model.get("ok") or not storage.get("ok"):
        overall = "degraded"
    if not database.get("exists"):
        overall = "degraded"
    return {
        "generated_ts": _now(),
        "environment": (os.environ.get("ENVIRONMENT", "").strip()
                        or os.environ.get("NEURAL_ENV", "").strip()
                        or "development"),
        "overall": overall,
        "backend": {
            "ok": backend_ok,
            "status": "online",
            "version": API_VERSION,
            "uptime_s": round(time.monotonic() - started, 1),
        },
        "database": database,
        "model": model,
        "jobs": jobs,
        "cameras": cameras,
        "last_analysis": last,
        "storage": storage,
        "retention": retention_config(),
        "maintenance": maintenance_state(),
        "errors": error_summary(),
        "security": _security(),
        "live_captures": len(live_manager.active()),
        "rtsp_captures": len(rtsp_manager.list()),
        "note": ("Every value is measured now. Missing data is null with a "
                 "reason; nothing is estimated."),
    }
