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
        return max(0, int(os.environ.get("NEURAL_SESSION_RETENTION_DAYS", "0")))
    except ValueError:
        return 0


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
