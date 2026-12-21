"""Durable scene profiles, per-camera calibration and session bindings.

The analysis database is the source of truth. A profile row is bound to one
camera id (UNIQUE), and calibration rows are keyed by (profile_id, version),
so two cameras can never share a calibration and a reset never deletes the
history that came before it.

Tables are created idempotently, so a database written by the engine before
this feature existed is upgraded in place without losing any row.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from config.config import load_config
from src.scenes.model import SceneProfile, now_iso

SCENE_SCHEMA = """
CREATE TABLE IF NOT EXISTS scene_profiles (
    profile_id TEXT PRIMARY KEY,
    camera_id TEXT NOT NULL UNIQUE,
    scene_type TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_ts TEXT NOT NULL,
    updated_ts TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_scene_profiles_camera
    ON scene_profiles(camera_id);
CREATE TABLE IF NOT EXISTS camera_calibrations (
    profile_id TEXT NOT NULL,
    camera_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    status TEXT NOT NULL,
    started_ts TEXT,
    completed_ts TEXT,
    payload TEXT NOT NULL,
    created_ts TEXT NOT NULL,
    PRIMARY KEY (profile_id, version)
);
CREATE INDEX IF NOT EXISTS idx_camera_calibrations_camera
    ON camera_calibrations(camera_id, version);
CREATE TABLE IF NOT EXISTS session_scene_bindings (
    session TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL,
    camera_id TEXT NOT NULL,
    calibration_version INTEGER,
    calibration_status TEXT,
    conclusion_gate TEXT,
    created_ts TEXT NOT NULL
);
"""


def _db_path(db_path: Path | str | None = None) -> Path:
    return Path(db_path or load_config().paths.db)


@contextmanager
def _connect(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    path = _db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCENE_SCHEMA)
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def ensure_schema(db_path: Path | str | None = None) -> None:
    with _connect(db_path):
        pass


# ------------------------------------------------------------------ profiles
def list_profiles(db_path: Path | str | None = None) -> list[SceneProfile]:
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT payload FROM scene_profiles ORDER BY scene_type, camera_id"
        ).fetchall()
    out: list[SceneProfile] = []
    for row in rows:
        try:
            out.append(SceneProfile.from_dict(json.loads(row["payload"])))
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            continue
    return out


def get_profile(profile_id: str,
                db_path: Path | str | None = None) -> SceneProfile | None:
    with _connect(db_path) as conn:
        row = conn.execute("SELECT payload FROM scene_profiles"
                           " WHERE profile_id = ?", (profile_id,)).fetchone()
    if row is None:
        return None
    try:
        return SceneProfile.from_dict(json.loads(row["payload"]))
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        return None


def profile_for_camera(camera_id: str,
                       db_path: Path | str | None = None
                       ) -> SceneProfile | None:
    with _connect(db_path) as conn:
        row = conn.execute("SELECT payload FROM scene_profiles"
                           " WHERE camera_id = ?", (camera_id,)).fetchone()
    if row is None:
        return None
    try:
        return SceneProfile.from_dict(json.loads(row["payload"]))
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        return None


def scene_exists(profile_id: str, db_path: Path | str | None = None) -> bool:
    with _connect(db_path) as conn:
        row = conn.execute("SELECT 1 FROM scene_profiles WHERE profile_id = ?",
                           (profile_id,)).fetchone()
    return row is not None


def save_profile(profile: SceneProfile,
                 db_path: Path | str | None = None) -> SceneProfile:
    """Insert or update one profile; created_ts is preserved on update."""
    now = now_iso()
    with _connect(db_path) as conn:
        existing = conn.execute(
            "SELECT created_ts, camera_id FROM scene_profiles"
            " WHERE profile_id = ?", (profile.profile_id,)).fetchone()
        if existing is not None and existing["camera_id"] != profile.camera_id:
            raise ValueError("a profile cannot change its camera identity; "
                             "create a profile for the other camera instead")
        clash = conn.execute(
            "SELECT profile_id FROM scene_profiles WHERE camera_id = ?"
            " AND profile_id != ?",
            (profile.camera_id, profile.profile_id)).fetchone()
        if clash is not None:
            raise ValueError(
                f"camera {profile.camera_id!r} already has profile "
                f"{clash['profile_id']!r}")
        profile.created_ts = (existing["created_ts"] if existing else
                              profile.created_ts or now)
        profile.updated_ts = now
        payload = json.dumps(profile.as_dict(), sort_keys=True)
        conn.execute(
            "INSERT INTO scene_profiles"
            " (profile_id, camera_id, scene_type, payload, created_ts,"
            "  updated_ts) VALUES (?,?,?,?,?,?)"
            " ON CONFLICT(profile_id) DO UPDATE SET"
            " payload = excluded.payload, scene_type = excluded.scene_type,"
            " camera_id = excluded.camera_id,"
            " updated_ts = excluded.updated_ts",
            (profile.profile_id, profile.camera_id, profile.scene_type,
             payload, profile.created_ts, now))
    return profile


def delete_profile(profile_id: str,
                   db_path: Path | str | None = None) -> bool:
    """Delete a profile and its calibration rows (session bindings survive)."""
    with _connect(db_path) as conn:
        row = conn.execute("SELECT 1 FROM scene_profiles WHERE profile_id = ?",
                           (profile_id,)).fetchone()
        if row is None:
            return False
        conn.execute("DELETE FROM camera_calibrations WHERE profile_id = ?",
                     (profile_id,))
        conn.execute("DELETE FROM scene_profiles WHERE profile_id = ?",
                     (profile_id,))
    return True


# --------------------------------------------------------------- calibration
def next_version(profile_id: str, db_path: Path | str | None = None) -> int:
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT COALESCE(MAX(version), 0) AS v FROM camera_calibrations"
            " WHERE profile_id = ?", (profile_id,)).fetchone()
    return int(row["v"]) + 1


def save_calibration(record: dict,
                     db_path: Path | str | None = None) -> dict:
    payload = json.dumps(record, sort_keys=True)
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO camera_calibrations"
            " (profile_id, camera_id, version, status, started_ts,"
            "  completed_ts, payload, created_ts) VALUES (?,?,?,?,?,?,?,?)"
            " ON CONFLICT(profile_id, version) DO UPDATE SET"
            " status = excluded.status,"
            " completed_ts = excluded.completed_ts,"
            " payload = excluded.payload",
            (record["profile_id"], record["camera_id"], int(record["version"]),
             record["status"], record.get("started_ts"),
             record.get("completed_ts"), payload, record.get("created_ts")
             or now_iso()))
    return record


def calibration_record(profile_id: str, version: int,
                       db_path: Path | str | None = None) -> dict | None:
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT payload FROM camera_calibrations"
            " WHERE profile_id = ? AND version = ?",
            (profile_id, int(version))).fetchone()
    return _decode(row)


def active_calibration(profile_id: str,
                       db_path: Path | str | None = None) -> dict | None:
    """The newest calibration row, whatever its status."""
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT payload FROM camera_calibrations"
            " WHERE profile_id = ? ORDER BY version DESC LIMIT 1",
            (profile_id,)).fetchone()
    return _decode(row)


def calibration_history(profile_id: str,
                        db_path: Path | str | None = None) -> list[dict]:
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT payload FROM camera_calibrations"
            " WHERE profile_id = ? ORDER BY version DESC",
            (profile_id,)).fetchall()
    out = []
    for row in rows:
        record = _decode(row)
        if record is not None:
            out.append(record)
    return out


def _decode(row) -> dict | None:
    if row is None:
        return None
    try:
        record = json.loads(row["payload"])
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    return record if isinstance(record, dict) else None


# ------------------------------------------------------------ session binding
def bind_session(session: str, *, profile_id: str, camera_id: str,
                 calibration_version: int | None,
                 calibration_status: str | None,
                 conclusion_gate: str | None,
                 db_path: Path | str | None = None) -> None:
    """Record which camera profile and calibration a session ran under."""
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO session_scene_bindings"
            " (session, profile_id, camera_id, calibration_version,"
            "  calibration_status, conclusion_gate, created_ts)"
            " VALUES (?,?,?,?,?,?,?)"
            " ON CONFLICT(session) DO UPDATE SET"
            " profile_id = excluded.profile_id,"
            " camera_id = excluded.camera_id,"
            " calibration_version = excluded.calibration_version,"
            " calibration_status = excluded.calibration_status,"
            " conclusion_gate = excluded.conclusion_gate",
            (session, profile_id, camera_id, calibration_version,
             calibration_status, conclusion_gate, now_iso()))


def session_binding(session: str,
                    db_path: Path | str | None = None) -> dict | None:
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM session_scene_bindings WHERE session = ?",
            (session,)).fetchone()
    return dict(row) if row is not None else None


def clear_scene_data(db_path: Path | str | None = None) -> dict:
    """Remove every stored profile, calibration and binding (admin reset)."""
    with _connect(db_path) as conn:
        counts = {
            "profiles": conn.execute(
                "SELECT COUNT(*) FROM scene_profiles").fetchone()[0],
            "calibrations": conn.execute(
                "SELECT COUNT(*) FROM camera_calibrations").fetchone()[0],
            "bindings": conn.execute(
                "SELECT COUNT(*) FROM session_scene_bindings").fetchone()[0],
        }
        for table in ("scene_profiles", "camera_calibrations",
                      "session_scene_bindings"):
            conn.execute(f"DELETE FROM {table}")
    return {key: int(value) for key, value in counts.items()}
