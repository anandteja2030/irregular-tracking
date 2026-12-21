"""Operational reset: erase every tracked session and its artifacts."""
from __future__ import annotations

from fastapi import APIRouter, Query

from config.config import load_config
from src.analysis.logger import ResultLogger
from src.api.purge import purge_all
from src.api.retention import retention_config, run_retention
from src.core.analysis_service import delete_session

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post(
    "/reset",
    summary="Erase every persisted session and in-memory artifact",
    description=(
        "Cancels running analysis jobs and live captures, deletes every row "
        "from the analysis database, clears retained preview frames, "
        "trajectories and evidence, removes uploaded videos and empties the "
        "finished-job history. This cannot be undone."),
    responses={200: {"description": "Measured counts of everything removed"}})
def reset_everything() -> dict:
    return {"purged": purge_all()}


@router.get("/audit", summary="Recent operator actions")
def audit_log(limit: int = Query(default=100, ge=1, le=1000)) -> dict:
    log = ResultLogger(load_config().paths.db, session="__audit__")
    try:
        rows = log.audit_rows(limit)
    finally:
        log.close()
    return {"count": len(rows), "entries": rows}


@router.get("/retention", summary="Effective retention policy")
def retention_status() -> dict:
    return {"retention": retention_config(),
            "note": ("Run retention from this endpoint or at process start; "
                     "the schedule is an operator choice, not a hidden job.")}


@router.post("/retention/run",
             summary="Delete expired sessions and stale uploads now")
def retention_run() -> dict:
    return {"retention": run_retention()}


@router.get("/database", summary="Database schema, migrations and integrity")
def database_status() -> dict:
    """Measured SQLite facts: version, migrations, indexes and quick check."""
    import sqlite3
    from pathlib import Path

    from src.analysis.migrations import migration_status

    path = Path(load_config().paths.db)
    if not path.is_file():
        return {"exists": False, "path_name": path.name,
                "note": "The database file is created on first write."}
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        tables = [row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
            " AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        indexes = [row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index'"
            " AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        counts = {}
        for table in tables:
            try:
                counts[table] = int(conn.execute(
                    f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            except sqlite3.DatabaseError:
                continue
        journal = conn.execute("PRAGMA journal_mode").fetchone()[0]
        quick = conn.execute("PRAGMA quick_check").fetchone()[0]
        sqlite_version = conn.execute("SELECT sqlite_version()").fetchone()[0]
        user_version = conn.execute("PRAGMA user_version").fetchone()[0]
        migrations = migration_status(conn)
    finally:
        conn.close()
    wal = path.with_name(path.name + "-wal")
    return {
        "exists": True,
        "path_name": path.name,
        "bytes": path.stat().st_size,
        "wal_present": wal.is_file(),
        "journal_mode": journal,
        "sqlite_version": sqlite_version,
        "user_version": int(user_version),
        "migrations": migrations,
        "quick_check": quick,
        "tables": tables,
        "indexes": indexes,
        "row_counts": counts,
        "retention": retention_config(),
        "backup_note": ("Use scripts/backup_db.py for a consistent online "
                        "copy. Do not copy a live WAL database with cp."),
        "deployment_note": ("SQLite is a single-instance choice. For multiple "
                            "workers or operators use PostgreSQL; do not put "
                            "the database on an ephemeral filesystem."),
    }


@router.delete("/sessions/{session_id}",
               summary="Delete one session and every dependent row")
def delete_one_session(session_id: str) -> dict:
    removed = delete_session(load_config().paths.db, session_id)
    return {"deleted": True, "session": session_id, "removed": removed}
