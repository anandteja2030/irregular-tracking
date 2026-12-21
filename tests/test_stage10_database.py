"""STAGE 10: additive migrations, retention and backups.

The migration test builds a legacy-shaped database by hand, writes duplicate
observations and an old calibration-free profile, and then upgrades it. It
checks that no distinct observation is lost and that the upgrade is idempotent.
"""
from __future__ import annotations

import hashlib
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.analysis.migrations import apply_migrations, migration_status

REPO = Path(__file__).resolve().parents[1]


def _legacy_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE track_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session TEXT NOT NULL,
            frame_idx INTEGER NOT NULL,
            track_id INTEGER NOT NULL,
            ts_utc TEXT,
            level TEXT,
            fused_score REAL,
            episode_id TEXT,
            payload TEXT
        );
        CREATE TABLE track_points (
            session TEXT NOT NULL,
            track_id INTEGER NOT NULL,
            frame_idx INTEGER NOT NULL,
            x REAL,
            y REAL,
            PRIMARY KEY (session, track_id, frame_idx)
        );
        CREATE TABLE track_summaries (session TEXT);
        CREATE TABLE run_stats (session TEXT, ended_ts TEXT);
        CREATE TABLE ground_truth (session TEXT);
        CREATE TABLE anomaly_evidence (session TEXT, frame_idx INTEGER);
        CREATE TABLE anomaly_reviews (session TEXT, updated_ts TEXT);
        CREATE TABLE zone_events (session TEXT, track_id INTEGER,
                                  frame_idx INTEGER);
        CREATE TABLE scene_profiles (
            profile_id TEXT PRIMARY KEY,
            camera_id TEXT NOT NULL UNIQUE,
            payload TEXT NOT NULL
        );
    """)
    rows = [
        ("s1", 4, 1, "normal", 0.1),
        ("s1", 4, 1, "irregular", 0.9),   # same observation, newer verdict
        ("s1", 5, 1, "normal", 0.2),
        ("s1", 4, 2, "suspicious", 0.6),
    ]
    conn.executemany(
        "INSERT INTO track_events (session, frame_idx, track_id, level,"
        " fused_score) VALUES (?,?,?,?,?)", rows)
    conn.execute(
        "INSERT INTO track_points (session, track_id, frame_idx, x, y)"
        " VALUES ('s1', 1, 4, 10.0, 20.0)")
    conn.execute(
        "INSERT INTO scene_profiles VALUES ('banking__cam-a', 'cam-a',"
        " '{\"profile_id\": \"banking__cam-a\"}')")
    conn.commit()
    conn.close()


def test_migrations_preserve_history_and_are_idempotent(tmp_path):
    db = tmp_path / "legacy.db"
    _legacy_db(db)
    conn = sqlite3.connect(db)
    try:
        assert migration_status(conn)["current"] == 0
        applied = apply_migrations(conn)
        assert [row["version"] for row in applied] == [1, 2, 3, 4, 5, 6]
        status = migration_status(conn)
        assert status["current"] == 6 and status["pending"] == []
        tables = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"users", "auth_sessions", "login_attempts",
                "evaluation_runs", "audit_log"} <= tables
        audit_columns = {row[1] for row in
                         conn.execute("PRAGMA table_info(audit_log)")}
        assert {"actor_user", "actor_role", "action"} <= audit_columns

        rows = conn.execute(
            "SELECT frame_idx, track_id, level, fused_score FROM track_events"
            " ORDER BY frame_idx, track_id").fetchall()
        assert rows == [
            (4, 1, "irregular", 0.9),   # newest duplicate kept
            (4, 2, "suspicious", 0.6),  # distinct observation preserved
            (5, 1, "normal", 0.2),
        ]
        columns = [row[1] for row in
                   conn.execute("PRAGMA table_info(track_points)")]
        assert "box_w" in columns and "box_h" in columns
        assert conn.execute(
            "SELECT COUNT(*) FROM cameras").fetchone()[0] == 1
        assert conn.execute(
            "SELECT scene_profile_id FROM cameras").fetchone()[0] == \
            "banking__cam-a"
        indexes = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index'")}
        assert "idx_events_unique_observation" in indexes

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO track_events (session, frame_idx, track_id)"
                " VALUES ('s1', 4, 1)")

        # A second start must not re-run anything.
        conn.rollback()
        assert apply_migrations(conn) == []
    finally:
        conn.close()


def test_retention_defaults_to_keep_and_deletes_only_expired(
        tmp_path, monkeypatch):
    from src.analysis.logger import ResultLogger
    from src.api import retention

    db = tmp_path / "retention.db"
    monkeypatch.setenv("NEURAL_SESSION_RETENTION_DAYS", "30")
    config = retention.retention_config()
    assert config["session_retention_days"] == 30
    assert config["sessions_enabled"] is True
    assert config["session_variable"] == "NEURAL_SESSION_RETENTION_DAYS"

    log = ResultLogger(db, session="__retention_setup__")
    columns = [row[1] for row in
               log._conn.execute("PRAGMA table_info(run_stats)")]
    log.close()
    assert "ended_ts" in columns

    conn = sqlite3.connect(db)
    old = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat(
        timespec="seconds")
    values = {name: None for name in columns}
    values.update(session="old-session", ended_ts=old)
    if "started_ts" in columns:
        values["started_ts"] = old
    names = [name for name in values if name is not None]
    conn.execute(
        f"INSERT INTO run_stats ({', '.join(names)}) VALUES"
        f" ({', '.join('?' for _ in names)})",
        [values[name] for name in names])
    conn.commit()
    conn.close()

    monkeypatch.setattr(
        retention, "load_config",
        lambda: type("C", (), {"paths": type("P", (), {"db": db})()})())
    result = retention.purge_expired_sessions(30)
    assert result["enabled"] is True
    assert result["deleted"] == ["old-session"]

    monkeypatch.setenv("NEURAL_SESSION_RETENTION_DAYS", "0")
    assert retention.purge_expired_sessions()["enabled"] is False
    assert retention.retention_days() == 0


def test_backup_script_writes_a_verified_copy(tmp_path):
    from src.analysis.logger import ResultLogger

    db = tmp_path / "app.db"
    log = ResultLogger(db, session="backup-session")
    log.close()
    out = tmp_path / "backups"
    script = REPO / "scripts" / "backup_db.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--db", str(db),
         "--out", str(out), "--keep", "2"],
        cwd=REPO, capture_output=True, text=True, timeout=120)
    assert completed.returncode == 0, completed.stderr
    copies = sorted(out.glob("app_*.db"))
    assert len(copies) == 1
    digest = hashlib.sha256(copies[0].read_bytes()).hexdigest()
    sidecar = copies[0].with_suffix(copies[0].suffix + ".sha256")
    assert sidecar.is_file()
    assert digest in sidecar.read_text()
    check = sqlite3.connect(copies[0])
    try:
        assert check.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        assert check.execute(
            "SELECT COUNT(*) FROM schema_migrations").fetchone()[0] >= 1
    finally:
        check.close()
