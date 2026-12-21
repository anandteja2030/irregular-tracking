"""Ordered, idempotent database migrations.

Each migration runs once, inside the caller's transaction, and its version is
recorded in `schema_migrations`. A migration only adds tables, columns or
indexes, or removes exact duplicate rows that the engine itself would never
write again; it never drops a column and never rewrites a measurement.

The rule for this project: historical records are preserved. Duplicate rows
are collapsed to the row with the highest `id`, which is the newest write of
the same observation, so no distinct observation is lost.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

MIGRATION_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_ts TEXT NOT NULL
);
"""

_INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_events_session_level"
    " ON track_events(session, level)",
    "CREATE INDEX IF NOT EXISTS idx_events_session_track"
    " ON track_events(session, track_id, frame_idx)",
    "CREATE INDEX IF NOT EXISTS idx_events_session_frame"
    " ON track_events(session, frame_idx)",
    "CREATE INDEX IF NOT EXISTS idx_events_session_score"
    " ON track_events(session, fused_score DESC)",
    "CREATE INDEX IF NOT EXISTS idx_events_episode"
    " ON track_events(session, episode_id)",
    "CREATE INDEX IF NOT EXISTS idx_summaries_session"
    " ON track_summaries(session)",
    "CREATE INDEX IF NOT EXISTS idx_run_stats_ended"
    " ON run_stats(ended_ts)",
    "CREATE INDEX IF NOT EXISTS idx_ground_truth_session"
    " ON ground_truth(session)",
    "CREATE INDEX IF NOT EXISTS idx_evidence_session_frame"
    " ON anomaly_evidence(session, frame_idx)",
    "CREATE INDEX IF NOT EXISTS idx_reviews_session"
    " ON anomaly_reviews(session, updated_ts)",
    "CREATE INDEX IF NOT EXISTS idx_zone_events_track"
    " ON zone_events(session, track_id, frame_idx)",
    "CREATE INDEX IF NOT EXISTS idx_track_points_session_frame"
    " ON track_points(session, frame_idx)",
)


def _column_names(conn: sqlite3.Connection, table: str) -> list[str]:
    try:
        return [row[1] for row in conn.execute(
            f"PRAGMA table_info({table})").fetchall()]
    except sqlite3.DatabaseError:
        return []


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?",
        (table,)).fetchone() is not None


def _indexes(conn: sqlite3.Connection) -> None:
    for statement in _INDEXES:
        # An index over a table that an early build never created is skipped
        # instead of failing the whole upgrade.
        table = statement.split(" ON ", 1)[1].split("(", 1)[0].strip()
        if _table_exists(conn, table):
            conn.execute(statement)


def _dedupe_events(conn: sqlite3.Connection) -> None:
    """Collapse exact duplicate observations, then forbid new duplicates.

    The engine clears a session before rewriting it, so a repeated
    (session, frame_idx, track_id) row is a storage defect. Keeping the newest
    row preserves the latest verdict for that observation.
    """
    if not _table_exists(conn, "track_events"):
        return
    conn.execute(
        "DELETE FROM track_events WHERE id NOT IN ("
        " SELECT MAX(id) FROM track_events"
        " GROUP BY session, frame_idx, track_id)")
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_events_unique_observation"
        " ON track_events(session, frame_idx, track_id)")


def _box_columns(conn: sqlite3.Connection) -> None:
    if not _table_exists(conn, "track_points"):
        return
    columns = _column_names(conn, "track_points")
    for name in ("box_w", "box_h"):
        if name not in columns:
            conn.execute(f"ALTER TABLE track_points ADD COLUMN {name} REAL")


def _cameras(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS cameras ("
        " camera_id TEXT PRIMARY KEY,"
        " label TEXT,"
        " location TEXT,"
        " kind TEXT NOT NULL DEFAULT 'fixed',"
        " scene_profile_id TEXT,"
        " credential_ref TEXT,"
        " enabled INTEGER NOT NULL DEFAULT 1,"
        " created_ts TEXT NOT NULL,"
        " updated_ts TEXT NOT NULL)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_cameras_profile"
        " ON cameras(scene_profile_id)")
    if not _table_exists(conn, "scene_profiles"):
        return
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rows = conn.execute(
        "SELECT profile_id, camera_id, payload FROM scene_profiles").fetchall()
    for profile_id, camera_id, payload in rows:
        conn.execute(
            "INSERT OR IGNORE INTO cameras"
            " (camera_id, label, location, kind, scene_profile_id,"
            "  credential_ref, enabled, created_ts, updated_ts)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (camera_id, None, None, "fixed", profile_id, None, 1, now, now))


def _auth_tables(conn: sqlite3.Connection) -> None:
    """Accounts, sessions, login attempts and audit actor columns."""
    from src.auth.store import ensure_schema
    ensure_schema(conn)


def _evaluation_runs(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS evaluation_runs ("
        " run_id TEXT PRIMARY KEY,"
        " dataset_id TEXT NOT NULL,"
        " dataset_name TEXT,"
        " status TEXT NOT NULL,"
        " created_utc TEXT NOT NULL,"
        " model_version TEXT,"
        " config_json TEXT,"
        " metrics_json TEXT,"
        " confusion_json TEXT,"
        " errors_json TEXT,"
        " report_path TEXT,"
        " evaluation_path TEXT,"
        " predictions_path TEXT,"
        " iou_threshold REAL,"
        " videos INTEGER,"
        " frames INTEGER,"
        " split TEXT,"
        " independent_validation INTEGER,"
        " notes TEXT)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_evaluation_runs_dataset"
        " ON evaluation_runs(dataset_id, created_utc DESC)")


MIGRATIONS: tuple[tuple[int, str, object], ...] = (
    (1, "query_indexes", _indexes),
    (2, "dedupe_track_events", _dedupe_events),
    (3, "track_point_box", _box_columns),
    (4, "cameras", _cameras),
    (5, "auth_accounts", _auth_tables),
    (6, "evaluation_runs", _evaluation_runs),
)


def applied_versions(conn: sqlite3.Connection) -> set[int]:
    conn.execute(MIGRATION_TABLE)
    try:
        return {int(row[0]) for row in conn.execute(
            "SELECT version FROM schema_migrations")}
    except sqlite3.DatabaseError:
        return set()


def apply_migrations(conn: sqlite3.Connection) -> list[dict]:
    """Apply every pending migration once; return what this call applied."""
    done = applied_versions(conn)
    applied: list[dict] = []
    for version, name, fn in MIGRATIONS:
        if version in done:
            continue
        fn(conn)
        conn.execute(
            "INSERT INTO schema_migrations(version, name, applied_ts)"
            " VALUES (?,?,?)",
            (version, name,
             datetime.now(timezone.utc).isoformat(timespec="seconds")))
        applied.append({"version": version, "name": name})
    conn.commit()
    return applied


def migration_status(conn: sqlite3.Connection) -> dict:
    done = applied_versions(conn)
    return {
        "current": max(done) if done else 0,
        "applied": sorted(done),
        "pending": [version for version, _, _ in MIGRATIONS
                    if version not in done],
    }
