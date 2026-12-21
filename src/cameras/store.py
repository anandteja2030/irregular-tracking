"""Camera records: identity, binding and non-secret credential references.

A camera row is the operational identity of one view. It never stores a stream
URL or a password: `credential_ref` is only the *name* of a server-side
environment alias or secrets-file entry, so a database copy cannot leak login
details. Scene profiles and calibration stay in their own tables, keyed by the
same camera id.

Existing scene profiles are backfilled automatically, so no camera disappears
when this table is introduced.
"""
from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from config.config import load_config

CAMERA_KINDS = ("fixed", "webcam", "rtsp", "file")
_CAMERA_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")
_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")

CAMERA_SCHEMA = """
CREATE TABLE IF NOT EXISTS cameras (
    camera_id TEXT PRIMARY KEY,
    label TEXT,
    location TEXT,
    kind TEXT NOT NULL DEFAULT 'fixed',
    scene_profile_id TEXT,
    credential_ref TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_ts TEXT NOT NULL,
    updated_ts TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cameras_profile
    ON cameras(scene_profile_id);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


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
        conn.executescript(CAMERA_SCHEMA)
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def _validate(camera_id: str, kind: str, credential_ref: str | None) -> None:
    if not _CAMERA_RE.match(camera_id or ""):
        raise ValueError(
            "camera_id must be 1-64 characters of letters, digits, '_', '.', "
            "':' or '-' and must start with a letter or digit")
    if kind not in CAMERA_KINDS:
        raise ValueError("kind must be one of " + ", ".join(CAMERA_KINDS))
    if credential_ref in (None, ""):
        return
    if not _REF_RE.match(str(credential_ref)):
        raise ValueError(
            "credential_ref is an alias (letters, digits, '_' or '-'), never "
            "a URL, a user name or a password")
    lowered = str(credential_ref).lower()
    if any(marker in lowered for marker in ("://", "@", "/", ":")):
        raise ValueError(
            "credential_ref must not contain a URL, a password or an '@'")


def _sync_from_profiles(conn: sqlite3.Connection) -> None:
    if conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table'"
            " AND name='scene_profiles'").fetchone() is None:
        return
    now = _now()
    rows = conn.execute(
        "SELECT profile_id, camera_id FROM scene_profiles").fetchall()
    for profile_id, camera_id in rows:
        conn.execute(
            "INSERT OR IGNORE INTO cameras"
            " (camera_id, label, location, kind, scene_profile_id,"
            "  credential_ref, enabled, created_ts, updated_ts)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (camera_id, None, None, "fixed", profile_id, None, 1, now, now))
    # A profile is the binding of record; keep the camera row pointing at it.
    conn.execute(
        "UPDATE cameras SET scene_profile_id = ("
        " SELECT sp.profile_id FROM scene_profiles sp"
        " WHERE sp.camera_id = cameras.camera_id)"
        " WHERE EXISTS (SELECT 1 FROM scene_profiles sp"
        "               WHERE sp.camera_id = cameras.camera_id)")


def _camera_dict(row: sqlite3.Row) -> dict:
    return {
        "camera_id": row["camera_id"],
        "label": row["label"],
        "location": row["location"],
        "kind": row["kind"],
        "scene_profile_id": row["scene_profile_id"],
        "credential_ref": row["credential_ref"],
        "has_credential_reference": row["credential_ref"] is not None,
        "enabled": bool(row["enabled"]),
        "created_ts": row["created_ts"],
        "updated_ts": row["updated_ts"],
    }


def list_cameras(db_path: Path | str | None = None) -> list[dict]:
    with _connect(db_path) as conn:
        _sync_from_profiles(conn)
        rows = conn.execute(
            "SELECT * FROM cameras ORDER BY camera_id").fetchall()
    return [_camera_dict(row) for row in rows]


def get_camera(camera_id: str,
               db_path: Path | str | None = None) -> dict | None:
    with _connect(db_path) as conn:
        _sync_from_profiles(conn)
        row = conn.execute("SELECT * FROM cameras WHERE camera_id = ?",
                           (camera_id,)).fetchone()
    return _camera_dict(row) if row is not None else None


def upsert_camera(camera_id: str, *, label: str | None = None,
                  location: str | None = None, kind: str = "fixed",
                  scene_profile_id: str | None = None,
                  credential_ref: str | None = None,
                  enabled: bool = True,
                  db_path: Path | str | None = None) -> dict:
    _validate(camera_id, kind, credential_ref)
    now = _now()
    with _connect(db_path) as conn:
        _sync_from_profiles(conn)
        existing = conn.execute("SELECT * FROM cameras WHERE camera_id = ?",
                                (camera_id,)).fetchone()
        if camera_id in ("", None):
            raise ValueError("camera_id is required")
        if scene_profile_id is not None:
            owned = conn.execute(
                "SELECT camera_id FROM scene_profiles WHERE profile_id = ?",
                (scene_profile_id,)).fetchone()
            if owned is not None and owned[0] != camera_id:
                raise ValueError(
                    f"scene profile {scene_profile_id!r} belongs to camera "
                    f"{owned[0]!r}")
            clash = conn.execute(
                "SELECT camera_id FROM scene_profiles WHERE profile_id = ?"
                " AND camera_id != ?", (scene_profile_id, camera_id)).fetchone()
            if clash is not None:
                raise ValueError("that scene profile is bound to another camera")
        created = existing["created_ts"] if existing else now
        conn.execute(
            "INSERT INTO cameras (camera_id, label, location, kind,"
            " scene_profile_id, credential_ref, enabled, created_ts,"
            " updated_ts) VALUES (?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(camera_id) DO UPDATE SET"
            " label = excluded.label, location = excluded.location,"
            " kind = excluded.kind,"
            " scene_profile_id = excluded.scene_profile_id,"
            " credential_ref = excluded.credential_ref,"
            " enabled = excluded.enabled,"
            " updated_ts = excluded.updated_ts",
            (camera_id, label, location, kind, scene_profile_id,
             credential_ref or None, int(bool(enabled)), created, now))
    return get_camera(camera_id, db_path) or {}


def delete_camera(camera_id: str,
                  db_path: Path | str | None = None) -> bool:
    """Delete an unbound camera. A camera with a scene profile is kept."""
    with _connect(db_path) as conn:
        row = conn.execute("SELECT 1 FROM cameras WHERE camera_id = ?",
                           (camera_id,)).fetchone()
        if row is None:
            return False
        bound = conn.execute(
            "SELECT 1 FROM scene_profiles WHERE camera_id = ?",
            (camera_id,)).fetchone()
        if bound is not None:
            raise ValueError(
                "This camera has a scene profile. Delete the profile first "
                "so its calibration history is not orphaned.")
        conn.execute("DELETE FROM cameras WHERE camera_id = ?", (camera_id,))
    return True


def camera_state_rows(db_path: Path | str | None = None) -> list[dict]:
    """Cameras with their persisted profile binding and session counts."""
    cameras = list_cameras(db_path)
    path = _db_path(db_path)
    bindings: dict[str, dict] = {}
    if path.is_file():
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            has_bindings = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table'"
                " AND name='session_scene_bindings'").fetchone()
            if has_bindings:
                rows = conn.execute(
                    "SELECT profile_id, COUNT(*) AS count,"
                    " MAX(created_ts) AS last_ts"
                    " FROM session_scene_bindings GROUP BY profile_id"
                ).fetchall()
                bindings = {row["profile_id"]: dict(row) for row in rows}
        finally:
            conn.close()
    for camera in cameras:
        stats = bindings.get(camera["scene_profile_id"] or "", {})
        camera["sessions"] = int(stats.get("count") or 0)
        camera["last_session_ts"] = stats.get("last_ts")
    return cameras
