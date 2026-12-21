"""Configurable session retention.

`NEURAL_SESSION_RETENTION_DAYS` (default 0 = keep everything) removes sessions
whose `run_stats.ended_ts` is older than the window. Deletion goes through the
same `delete_session` path as the explicit endpoint, so every dependent table
is cleared together.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from config.config import load_config
from src.analysis.logger import ResultLogger
from src.core.analysis_service import delete_session


def retention_days() -> int:
    try:
        raw = (os.environ.get("VIDEO_RETENTION_DAYS", "").strip()
               or os.environ.get("NEURAL_SESSION_RETENTION_DAYS", "").strip()
               or "0")
        return max(0, int(raw))
    except ValueError:
        return 0


def upload_retention_hours() -> int:
    try:
        return max(0, int(os.environ.get("NEURAL_UPLOAD_RETENTION_HOURS", "24")))
    except ValueError:
        return 24


def audit_retention_days() -> int:
    try:
        return max(0, int(os.environ.get("NEURAL_AUDIT_RETENTION_DAYS", "365")))
    except ValueError:
        return 365


def retention_config() -> dict:
    """The effective retention policy, with the variable that controls it."""
    return {
        "session_retention_days": retention_days(),
        "session_variable": ("VIDEO_RETENTION_DAYS"
                             if os.environ.get("VIDEO_RETENTION_DAYS", "").strip()
                             else "NEURAL_SESSION_RETENTION_DAYS"),
        "upload_retention_hours": upload_retention_hours(),
        "upload_variable": "NEURAL_UPLOAD_RETENTION_HOURS",
        "audit_retention_days": audit_retention_days(),
        "audit_variable": "NEURAL_AUDIT_RETENTION_DAYS",
        "sessions_enabled": retention_days() > 0,
        "note": ("0 days keeps sessions until an operator deletes them. "
                 "Retention only deletes persisted rows and uploaded files; "
                 "scene profiles, cameras, accounts and their calibration "
                 "are kept. Expired sign-in sessions are always removed; "
                 "audit rows follow NEURAL_AUDIT_RETENTION_DAYS."),
    }


def run_retention() -> dict:
    """Delete expired sessions, stale uploads and old audit rows."""
    from src.api.uploads import cleanup_stale
    sessions = purge_expired_sessions()
    uploads = cleanup_stale(min_age_s=upload_retention_hours() * 3600)
    auth_sessions = 0
    audit_rows = 0
    try:
        from src.auth import store as auth_store
        now = datetime.now(timezone.utc)
        auth_sessions = auth_store.purge_expired_sessions_before(
            now.isoformat(timespec="seconds"))
        days = audit_retention_days()
        if days > 0:
            cutoff = (now - timedelta(days=days)).isoformat(
                timespec="seconds")
            audit_rows = auth_store.purge_audit_before(cutoff)
    except Exception:                                  # noqa: BLE001
        pass
    return {**sessions, "uploads_removed": uploads,
            "auth_sessions_removed": auth_sessions,
            "audit_rows_removed": audit_rows,
            "config": retention_config()}


def purge_expired_sessions(days: int | None = None) -> dict:
    days = retention_days() if days is None else max(0, int(days))
    if days <= 0:
        return {"enabled": False, "days": 0, "deleted": []}
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(
        timespec="seconds")
    db = load_config().paths.db
    log = ResultLogger(db, session="__retention__")
    try:
        rows = log._conn.execute(
            "SELECT session FROM run_stats WHERE ended_ts IS NOT NULL"
            " AND ended_ts < ?", (cutoff,)).fetchall()
    finally:
        log.close()
    deleted = []
    for (session,) in rows:
        delete_session(db, session)
        deleted.append(session)
    return {"enabled": True, "days": days, "deleted": deleted}
