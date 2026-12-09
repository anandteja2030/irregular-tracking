"""Phase 6 - persistence: SQLite event log + CSV exports.

`ResultLogger` stores one row per tracked-object observation (or at least one
per anomaly manifestation rate-limited to avoid flooding, configurable), plus:

  * track_summaries   one row per completed track (trajectory aggregates)
  * queries for the API/console: recent anomalies, per-level counts

CSV export mirrors the event table for spreadsheets.
"""
from __future__ import annotations

import csv
import json
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from src.analysis.snapshot_validation import (
    CALIBRATION_SNAPSHOT_VERSION,
    SUPPORTED_CALIBRATION_SNAPSHOT_VERSIONS,
    decode_calibration_snapshot,
    snapshot_version,
)

EVENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS track_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    session TEXT,
    frame_idx INTEGER NOT NULL,
    track_id INTEGER NOT NULL,
    level TEXT NOT NULL,              -- Normal / Suspicious / Irregular
    fused_score REAL NOT NULL,
    rule_score REAL,
    ml_score REAL,
    scene_score REAL,
    speed_px_s REAL,
    direction_deg REAL,
    why TEXT,
    camera TEXT,
    object_class TEXT,
    zone_id TEXT,
    zone_name TEXT,
    severity TEXT,
    category TEXT,
    episode_id TEXT
);
CREATE TABLE IF NOT EXISTS track_summaries (
    track_id INTEGER NOT NULL,
    session TEXT,
    color TEXT,
    shape TEXT,
    class_name TEXT,
    n_points INTEGER,
    n_seconds REAL,
    mean_speed_px_s REAL,
    max_speed_px_s REAL,
    path_length_px REAL,
    straightness REAL,
    directions TEXT,
    first_frame INTEGER,
    last_frame INTEGER,
    end_reason TEXT,
    PRIMARY KEY (session, track_id)
);
CREATE TABLE IF NOT EXISTS run_stats (
    session TEXT PRIMARY KEY,
    source TEXT,
    kind TEXT,
    synthetic INTEGER,
    frames INTEGER,
    width INTEGER,
    height INTEGER,
    fps REAL,
    wall_s REAL,
    max_frames INTEGER,
    started_ts TEXT,
    ended_ts TEXT
);
CREATE TABLE IF NOT EXISTS ground_truth (
    session TEXT NOT NULL,
    frame_idx INTEGER NOT NULL,
    track_id INTEGER NOT NULL,
    label TEXT NOT NULL,
    PRIMARY KEY (session, frame_idx, track_id)
);
CREATE TABLE IF NOT EXISTS track_points (
    session TEXT NOT NULL,
    track_id INTEGER NOT NULL,
    frame_idx INTEGER NOT NULL,
    ts_s REAL,
    x REAL,
    y REAL,
    level TEXT,
    speed_px_s REAL,
    direction_deg REAL,
    PRIMARY KEY (session, track_id, frame_idx),
    FOREIGN KEY (session) REFERENCES run_stats(session) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS calibration_snapshots (
    session TEXT PRIMARY KEY,
    schema_version INTEGER NOT NULL,
    captured_ts TEXT NOT NULL,
    payload TEXT NOT NULL,
    FOREIGN KEY (session) REFERENCES run_stats(session) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_track_points_track
    ON track_points(session, track_id, frame_idx);
CREATE INDEX IF NOT EXISTS idx_track_points_frame
    ON track_points(session, frame_idx);
CREATE INDEX IF NOT EXISTS idx_calibration_captured
    ON calibration_snapshots(captured_ts);
CREATE TABLE IF NOT EXISTS zones (
    id TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    updated_ts TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS zone_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session TEXT NOT NULL,
    zone_id TEXT,
    zone_name TEXT,
    event_type TEXT NOT NULL,
    track_id INTEGER NOT NULL,
    frame_idx INTEGER NOT NULL,
    ts_s REAL,
    dwell_s REAL,
    severity TEXT,
    payload TEXT
);
CREATE INDEX IF NOT EXISTS idx_zone_events_session
    ON zone_events(session, frame_idx);
CREATE TABLE IF NOT EXISTS anomaly_evidence (
    session TEXT NOT NULL,
    frame_idx INTEGER NOT NULL,
    track_id INTEGER NOT NULL,
    payload TEXT NOT NULL,
    created_ts TEXT NOT NULL,
    PRIMARY KEY (session, frame_idx, track_id)
);
CREATE TABLE IF NOT EXISTS anomaly_reviews (
    session TEXT NOT NULL,
    frame_idx INTEGER NOT NULL,
    track_id INTEGER NOT NULL,
    status TEXT NOT NULL,
    note TEXT,
    reviewer TEXT,
    updated_ts TEXT NOT NULL,
    PRIMARY KEY (session, frame_idx, track_id)
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    method TEXT NOT NULL,
    path TEXT NOT NULL,
    status INTEGER,
    client TEXT,
    actor TEXT
);
CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_ts TEXT NOT NULL
);
"""

# Schema version for the persistence layer. Fresh databases are created at
# this version; older databases are upgraded in place by the idempotent
# `CREATE TABLE/INDEX IF NOT EXISTS` statements above plus `_migrate_schema`.
SCHEMA_VERSION = 4

# CALIBRATION_SNAPSHOT_VERSION and SUPPORTED_CALIBRATION_SNAPSHOT_VERSIONS
# are re-exported from snapshot_validation so existing imports keep working.

# Older databases keyed track_summaries by track_id alone, so a second
# session silently overwrote the first session's rows. This rebuild keeps
# the data and upgrades the key to (session, track_id).
_MIGRATE_SUMMARIES_PK = """
ALTER TABLE track_summaries RENAME TO track_summaries_legacy;
CREATE TABLE track_summaries (
    track_id INTEGER NOT NULL,
    session TEXT,
    color TEXT,
    shape TEXT,
    class_name TEXT,
    n_points INTEGER,
    n_seconds REAL,
    mean_speed_px_s REAL,
    max_speed_px_s REAL,
    path_length_px REAL,
    straightness REAL,
    directions TEXT,
    first_frame INTEGER,
    last_frame INTEGER,
    PRIMARY KEY (session, track_id)
);
INSERT INTO track_summaries (track_id, session, color, shape, class_name,
    n_points, n_seconds, mean_speed_px_s, max_speed_px_s, path_length_px,
    straightness, directions, first_frame, last_frame)
SELECT track_id, session, color, shape, NULL, n_points, n_seconds,
    mean_speed_px_s, max_speed_px_s, path_length_px, straightness, directions,
    first_frame, last_frame
FROM track_summaries_legacy;
DROP TABLE track_summaries_legacy;
"""


class ResultLogger:
    """SQLite-backed observation + anomaly logger with CSV export."""

    def __init__(self, db_path: Path | str, session: str = "session0"):
        self.db_path = Path(db_path)
        self.session = session
        self._transaction_depth = 0
        self._conn = sqlite3.connect(self.db_path)
        # Referential integrity is enforced for the new point/snapshot tables.
        # Events and summaries predate these foreign keys and stay untouched.
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(EVENT_SCHEMA)
        self._migrate_summaries_pk()
        self._migrate_schema()
        self._conn.commit()

    def _migrate_summaries_pk(self) -> None:
        """One-time upgrade of legacy databases (idempotent, data-preserving)."""
        info = self._conn.execute("PRAGMA table_info(track_summaries)").fetchall()
        pk_cols = [row[1] for row in sorted(info, key=lambda r: r[5]) if row[5] > 0]
        if pk_cols == ["session", "track_id"]:
            return                      # fresh or already-migrated schema
        self._conn.executescript(_MIGRATE_SUMMARIES_PK)

    def _migrate_schema(self) -> None:
        """Record the persistence schema version (idempotent, data-preserving)."""
        columns = [row[1] for row in self._conn.execute(
            "PRAGMA table_info(track_summaries)").fetchall()]
        if "class_name" not in columns:
            self._conn.execute(
                "ALTER TABLE track_summaries ADD COLUMN class_name TEXT")
        if "end_reason" not in columns:
            self._conn.execute(
                "ALTER TABLE track_summaries ADD COLUMN end_reason TEXT")
        event_columns = [row[1] for row in self._conn.execute(
            "PRAGMA table_info(track_events)").fetchall()]
        for name, sql_type in (("camera", "TEXT"), ("object_class", "TEXT"),
                               ("zone_id", "TEXT"), ("zone_name", "TEXT"),
                               ("severity", "TEXT"), ("category", "TEXT"),
                               ("episode_id", "TEXT")):
            if name not in event_columns:
                self._conn.execute(
                    f"ALTER TABLE track_events ADD COLUMN {name} {sql_type}")
        current = self._conn.execute("PRAGMA user_version").fetchone()[0]
        if current < SCHEMA_VERSION:
            # Tables and indexes are already created by EVENT_SCHEMA above;
            # this marker lets future migrations tell old databases apart.
            self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    @contextmanager
    def transaction(self):
        """Group every write until the outermost context exits.

        Nested contexts join the outer transaction instead of committing:
        only the root context commits on success or rolls back on failure.
        Callers must not swallow an exception inside the block if they want
        the partial work rolled back; the exception must reach the root.
        """
        if self._conn is None:
            raise sqlite3.ProgrammingError("logger is closed")
        if self._transaction_depth:
            self._transaction_depth += 1
            try:
                yield self
            finally:
                self._transaction_depth -= 1
            return

        self._conn.execute("BEGIN IMMEDIATE")
        self._transaction_depth = 1
        try:
            yield self
        except BaseException:
            self._conn.rollback()
            raise
        else:
            try:
                self._conn.commit()
            except BaseException:
                self._conn.rollback()
                raise
        finally:
            self._transaction_depth = 0

    def _commit(self) -> None:
        """Commit standalone writes; the transaction context owns grouped ones."""
        if not self._transaction_depth:
            self._conn.commit()

    # ------------------------------------------------------------ events
    def log_event(self, frame_idx: int, entry: dict) -> None:
        """entry: the same dict shape visualization consumes, holding verdict."""
        with closing(self._conn.cursor()) as cur:
            cur.execute(
                "INSERT INTO track_events(ts_utc, session, frame_idx, track_id,"
                " level, fused_score, rule_score, ml_score, scene_score,"
                " speed_px_s, direction_deg, why, camera, object_class,"
                " zone_id, zone_name, severity, category, episode_id)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    self.session, frame_idx,
                    entry.get("track_id", 0), entry.get("level", "Normal"),
                    entry.get("fused_score", 0.0), entry.get("rule_score", 0.0),
                    entry.get("ml_score", 0.0), entry.get("scene_score", 0.0),
                    entry.get("speed_px_s", 0.0), entry.get("direction_deg"),
                    entry.get("why", ""), entry.get("camera"),
                    entry.get("class_name"), entry.get("zone_id"),
                    entry.get("zone_name"), entry.get("severity"),
                    entry.get("category"), entry.get("episode_id"),
                ))
        self._commit()

    # ------------------------------------------------------------ delete
    def clear_session_events(self, session: str) -> int:
        """Delete one session's event rows (makes re-exports idempotent)."""
        with closing(self._conn.cursor()) as cur:
            cur.execute("DELETE FROM track_events WHERE session = ?", (session,))
            n = cur.rowcount
        self._commit()
        return n

    def clear_session_summaries(self, session: str) -> int:
        """Delete one session's track-summary rows before re-writing them."""
        with closing(self._conn.cursor()) as cur:
            cur.execute("DELETE FROM track_summaries WHERE session = ?", (session,))
            n = cur.rowcount
        self._commit()
        return n

    def close_session(self, session: str) -> dict[str, int]:
        """Remove every persisted row of one session (history deletion)."""
        with closing(self._conn.cursor()) as cur:
            cur.execute("DELETE FROM track_events WHERE session = ?", (session,))
            ev = cur.rowcount
            cur.execute("DELETE FROM track_summaries WHERE session = ?", (session,))
            su = cur.rowcount
            cur.execute("DELETE FROM track_points WHERE session = ?", (session,))
            pts = cur.rowcount
            cur.execute("DELETE FROM calibration_snapshots WHERE session = ?",
                        (session,))
            cal = cur.rowcount
            cur.execute("DELETE FROM run_stats WHERE session = ?", (session,))
            cur.execute("DELETE FROM ground_truth WHERE session = ?", (session,))
            cur.execute("DELETE FROM zone_events WHERE session = ?", (session,))
            cur.execute("DELETE FROM anomaly_evidence WHERE session = ?",
                        (session,))
            cur.execute("DELETE FROM anomaly_reviews WHERE session = ?",
                        (session,))
        self._commit()
        return {"events": ev, "summaries": su, "points": pts,
                "calibrations": cal}

    # ------------------------------------------------------- trajectories
    def log_track_points(self, session: str, points: list[dict]) -> int:
        """Batch-insert one session's trajectory points in one transaction.

        The (session, track_id, frame_idx) primary key makes a retry
        idempotent: re-inserting the same observation replaces it instead of
        duplicating it. A failure anywhere in the batch rolls the whole batch
        back, so a partial trajectory is never left behind.
        """
        if not points:
            return 0
        rows = [
            (session, int(point["track_id"]), int(point["frame"]),
             float(point["ts_s"]), float(point["x"]), float(point["y"]),
             point.get("level"),
             None if point.get("speed_px_s") is None
             else float(point["speed_px_s"]),
             None if point.get("direction_deg") is None
             else float(point["direction_deg"]))
            for point in points
        ]
        try:
            self._conn.executemany(
                "INSERT OR REPLACE INTO track_points"
                " (session, track_id, frame_idx, ts_s, x, y, level,"
                "  speed_px_s, direction_deg)"
                " VALUES (?,?,?,?,?,?,?,?,?)", rows)
        except BaseException:
            if not self._transaction_depth:
                self._conn.rollback()
            raise
        self._commit()
        return len(rows)

    def clear_session_points(self, session: str) -> int:
        with closing(self._conn.cursor()) as cur:
            cur.execute("DELETE FROM track_points WHERE session = ?", (session,))
            n = cur.rowcount
        self._commit()
        return n

    def session_points(self, session: str,
                       track_id: int | None = None) -> list[dict]:
        """Persisted centroid points, ordered by track then frame."""
        sql = ("SELECT track_id, frame_idx, ts_s, x, y, level, speed_px_s,"
               " direction_deg FROM track_points WHERE session = ?")
        params: list = [session]
        if track_id is not None:
            sql += " AND track_id = ?"
            params.append(track_id)
        sql += " ORDER BY track_id, frame_idx"
        with closing(self._conn.cursor()) as cur:
            rows = cur.execute(sql, params).fetchall()
        return [{"track_id": r[0], "frame": r[1], "ts_s": r[2], "x": r[3],
                 "y": r[4], "level": r[5], "speed_px_s": r[6],
                 "direction_deg": r[7]} for r in rows]

    # -------------------------------------------------------- calibration
    def log_calibration(self, session: str, snapshot: dict) -> None:
        """Upsert the versioned calibration snapshot for one session."""
        payload = json.dumps(
            {"calibration": snapshot["calibration"],
             "parameters": snapshot.get("parameters") or {}},
            sort_keys=True, allow_nan=False)
        self._conn.execute(
            "INSERT OR REPLACE INTO calibration_snapshots"
            " (session, schema_version, captured_ts, payload)"
            " VALUES (?,?,?,?)",
            (session, int(snapshot["schema_version"]),
             str(snapshot["captured_ts"]), payload))
        self._commit()

    def clear_session_calibration(self, session: str) -> int:
        with closing(self._conn.cursor()) as cur:
            cur.execute("DELETE FROM calibration_snapshots WHERE session = ?",
                        (session,))
            n = cur.rowcount
        self._commit()
        return n

    def get_calibration(self, session: str) -> dict | None:
        """Stored snapshot, or None when absent/unreadable (never guessed).

        Uses the same central validator as the API repository so both read
        paths accept and reject exactly the same persisted documents.
        """
        with closing(self._conn.cursor()) as cur:
            row = cur.execute(
                "SELECT schema_version, captured_ts, payload"
                " FROM calibration_snapshots WHERE session = ?",
                (session,)).fetchone()
        if row is None:
            return None
        version, problem = snapshot_version(row[0])
        if problem is not None:
            return None
        snapshot, problem = decode_calibration_snapshot(
            row[2], version, row[1])
        return None if problem is not None else snapshot

    # --------------------------------------------------------- run stats
    def log_run(self, info: dict) -> None:
        """Persist processing statistics for one analysis session."""
        with closing(self._conn.cursor()) as cur:
            cur.execute(
                "INSERT OR REPLACE INTO run_stats(session, source, kind,"
                " synthetic, frames, width, height, fps, wall_s, max_frames,"
                " started_ts, ended_ts) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (info.get("session"), info.get("source"), info.get("kind"),
                 int(bool(info.get("synthetic"))), info.get("frames"),
                 info.get("width"), info.get("height"), info.get("fps"),
                 info.get("wall_s"), info.get("max_frames"),
                 info.get("started_ts"), info.get("ended_ts")))
        self._commit()

    def get_run(self, session: str) -> dict | None:
        with closing(self._conn.cursor()) as cur:
            cur.execute("SELECT session, source, kind, synthetic, frames,"
                        " width, height, fps, wall_s, max_frames, started_ts,"
                        " ended_ts FROM run_stats WHERE session = ?", (session,))
            row = cur.fetchone()
        if row is None:
            return None
        keys = ("session", "source", "kind", "synthetic", "frames", "width",
                "height", "fps", "wall_s", "max_frames", "started_ts",
                "ended_ts")
        return dict(zip(keys, row))

    # ----------------------------------------------------- session history
    def list_sessions(self) -> list[dict]:
        """Persisted sessions, newest first, with per-session event counts."""
        with closing(self._conn.cursor()) as cur:
            rows = cur.execute(
                "SELECT session, COUNT(*), MIN(ts_utc), MAX(ts_utc),"
                " SUM(CASE WHEN level != 'Normal' THEN 1 ELSE 0 END)"
                " FROM track_events GROUP BY session"
                " ORDER BY MAX(ts_utc) DESC").fetchall()
        return [{"session": r[0], "events": r[1], "first_ts": r[2],
                 "last_ts": r[3], "anomalies": r[4] or 0} for r in rows]

    def session_events(self, session: str) -> tuple[list[str], list[tuple]]:
        with closing(self._conn.cursor()) as cur:
            cur.execute("SELECT id, ts_utc, frame_idx, track_id, level,"
                        " fused_score, rule_score, ml_score, scene_score,"
                        " speed_px_s, direction_deg, why"
                        " FROM track_events WHERE session = ? ORDER BY frame_idx,"
                        " track_id", (session,))
            cols = [d[0] for d in cur.description]
            return cols, cur.fetchall()

    def session_summaries(self, session: str) -> tuple[list[str], list[tuple]]:
        with closing(self._conn.cursor()) as cur:
            cur.execute("SELECT track_id, color, shape, class_name, n_points,"
                        " n_seconds, mean_speed_px_s, max_speed_px_s,"
                        " path_length_px, straightness, directions,"
                        " first_frame, last_frame"
                        " FROM track_summaries WHERE session = ?"
                        " ORDER BY track_id", (session,))
            cols = [d[0] for d in cur.description]
            return cols, cur.fetchall()

    # --------------------------------------------------------- summaries
    def log_track_summary(self, stats, color: str | None, shape: str,
                          first_frame: int, last_frame: int,
                          class_name: str | None = None,
                          end_reason: str | None = None) -> None:
        with closing(self._conn.cursor()) as cur:
            cur.execute(
                "INSERT OR REPLACE INTO track_summaries"
                " (track_id, session, color, shape, class_name, n_points,"
                "  n_seconds, mean_speed_px_s, max_speed_px_s, path_length_px,"
                "  straightness, directions, first_frame, last_frame,"
                "  end_reason)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (stats.track_id, self.session, color, shape, class_name,
                 stats.n_points,
                 round(stats.n_seconds, 3), round(stats.mean_speed_px_s, 2),
                 round(stats.max_speed_px_s, 2), round(stats.path_length_px, 2),
                 round(stats.straightness, 4), ",".join(stats.direction_hist),
                 first_frame, last_frame, end_reason))
        self._commit()

    def track_end_reason(self, session: str, track_id: int) -> str | None:
        with closing(self._conn.cursor()) as cur:
            row = cur.execute(
                "SELECT end_reason FROM track_summaries"
                " WHERE session = ? AND track_id = ?",
                (session, int(track_id))).fetchone()
        return row[0] if row else None

    # ------------------------------------------------- zones and evidence
    def log_zone_events(self, session: str, events: list[dict]) -> int:
        """Persist zone lifecycle events for one session (idempotent per run)."""
        if not events:
            return 0
        rows = [
            (session, e.get("zone_id"), e.get("zone_name"), e.get("type"),
             int(e.get("track_id", 0)), int(e.get("frame_idx", 0)),
             e.get("ts_s"), e.get("dwell_s"), e.get("severity"),
             json.dumps(e, sort_keys=True, default=str))
            for e in events
        ]
        self._conn.executemany(
            "INSERT INTO zone_events(session, zone_id, zone_name, event_type,"
            " track_id, frame_idx, ts_s, dwell_s, severity, payload)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
        self._commit()
        return len(rows)

    def zone_events(self, session: str, limit: int = 500) -> list[dict]:
        with closing(self._conn.cursor()) as cur:
            rows = cur.execute(
                "SELECT payload FROM zone_events WHERE session = ?"
                " ORDER BY frame_idx, id LIMIT ?", (session, limit)).fetchall()
        out = []
        for (payload,) in rows:
            try:
                out.append(json.loads(payload))
            except (TypeError, json.JSONDecodeError):
                continue
        return out

    def log_evidence(self, session: str, rows: list[dict]) -> int:
        """Upsert structured evidence keyed by (session, frame, track)."""
        if not rows:
            return 0
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        payloads = []
        for r in rows:
            track_id = r.get("track_id")
            if track_id is None:
                track_id = (r.get("object") or {}).get("track_id")
            if track_id is None:
                continue
            payloads.append(
                (session, int(r["frame"]), int(track_id),
                 json.dumps(r, sort_keys=True, default=str), now))
        self._conn.executemany(
            "INSERT OR REPLACE INTO anomaly_evidence"
            " (session, frame_idx, track_id, payload, created_ts)"
            " VALUES (?,?,?,?,?)", payloads)
        self._commit()
        return len(payloads)

    def evidence_for(self, session: str, frame: int,
                     track_id: int) -> dict | None:
        with closing(self._conn.cursor()) as cur:
            row = cur.execute(
                "SELECT payload FROM anomaly_evidence"
                " WHERE session = ? AND frame_idx = ? AND track_id = ?",
                (session, int(frame), int(track_id))).fetchone()
        if row is None:
            return None
        try:
            return json.loads(row[0])
        except (TypeError, json.JSONDecodeError):
            return None

    def upsert_review(self, session: str, frame: int, track_id: int,
                      status: str, note: str | None = None,
                      reviewer: str | None = None) -> dict:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self._conn.execute(
            "INSERT INTO anomaly_reviews"
            " (session, frame_idx, track_id, status, note, reviewer, updated_ts)"
            " VALUES (?,?,?,?,?,?,?)"
            " ON CONFLICT(session, frame_idx, track_id) DO UPDATE SET"
            " status = excluded.status, note = excluded.note,"
            " reviewer = excluded.reviewer, updated_ts = excluded.updated_ts",
            (session, int(frame), int(track_id), status, note, reviewer, now))
        self._commit()
        return {"status": status, "note": note, "reviewer": reviewer,
                "updated_ts": now}

    def review_for(self, session: str, frame: int,
                   track_id: int) -> dict | None:
        with closing(self._conn.cursor()) as cur:
            row = cur.execute(
                "SELECT status, note, reviewer, updated_ts FROM anomaly_reviews"
                " WHERE session = ? AND frame_idx = ? AND track_id = ?",
                (session, int(frame), int(track_id))).fetchone()
        if row is None:
            return None
        return {"status": row[0], "note": row[1], "reviewer": row[2],
                "updated_ts": row[3]}

    def event_row(self, session: str, event_id: int) -> dict | None:
        with closing(self._conn.cursor()) as cur:
            row = cur.execute(
                "SELECT * FROM track_events WHERE session = ? AND id = ?",
                (session, int(event_id))).fetchone()
            if row is None:
                return None
            cols = [d[0] for d in cur.description]
        return dict(zip(cols, row))

    def log_audit(self, method: str, path: str, status: int | None,
                  client: str | None, actor: str | None) -> None:
        self._conn.execute(
            "INSERT INTO audit_log(ts_utc, method, path, status, client, actor)"
            " VALUES (?,?,?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"),
             method, path, status, client, actor))
        self._commit()

    def audit_rows(self, limit: int = 200) -> list[dict]:
        with closing(self._conn.cursor()) as cur:
            rows = cur.execute(
                "SELECT ts_utc, method, path, status, client, actor"
                " FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [{"ts_utc": r[0], "method": r[1], "path": r[2],
                 "status": r[3], "client": r[4], "actor": r[5]}
                for r in rows]

    # ------------------------------------------------------------ queries
    def counts_by_level(self) -> dict[str, int]:
        with closing(self._conn.cursor()) as cur:
            rows = cur.execute(
                "SELECT level, COUNT(*) FROM track_events GROUP BY level").fetchall()
        return {row[0]: row[1] for row in rows}

    def recent_anomalies(self, limit: int = 50) -> list[tuple]:
        with closing(self._conn.cursor()) as cur:
            rows = cur.execute(
                "SELECT ts_utc, frame_idx, track_id, level, fused_score,"
                " speed_px_s, direction_deg, why"
                " FROM track_events WHERE level != 'Normal'"
                " ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return rows

    # ------------------------------------------------------------- export
    def export_csv(self, csv_path: Path | str) -> Path:
        csv_path = Path(csv_path)
        with closing(self._conn.cursor()) as cur, csv_path.open("w", newline="") as fh:
            cur.execute("SELECT * FROM track_events ORDER BY id")
            cols = [d[0] for d in cur.description]
            writer = csv.writer(fh)
            writer.writerow(cols)
            writer.writerows(cur.fetchall())
        return csv_path

    def export_trajectories_csv(self, csv_path: Path | str) -> Path:
        csv_path = Path(csv_path)
        with closing(self._conn.cursor()) as cur, csv_path.open("w", newline="") as fh:
            cur.execute("SELECT * FROM track_summaries ORDER BY track_id")
            cols = [d[0] for d in cur.description]
            writer = csv.writer(fh)
            writer.writerow(cols)
            writer.writerows(cur.fetchall())
        return csv_path
