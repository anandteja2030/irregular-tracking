"""Durable zone storage in the analysis database.

The database is the source of truth for zone definitions; the pipeline loads
the enabled zones when a session starts. The old `config.zone` list is still
accepted as a fallback when the table is empty, so existing deployments keep
working without a migration step.

`created_ts` is preserved on update; `updated_ts` always moves. Existing
databases get the column through an idempotent `ALTER TABLE`, so no zone row is
lost or rewritten by the upgrade.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from config.config import load_config
from src.zones.model import Zone, legacy_zone

ZONE_SCHEMA = """
CREATE TABLE IF NOT EXISTS zones (
    id TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    updated_ts TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_ts TEXT NOT NULL
);
"""


def _connect(db_path: Path | str) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(ZONE_SCHEMA)
    columns = [row[1] for row in conn.execute("PRAGMA table_info(zones)")]
    if "created_ts" not in columns:
        conn.execute("ALTER TABLE zones ADD COLUMN created_ts TEXT")
        conn.commit()
    return conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def list_zones(db_path: Path | str | None = None,
               camera: str | None = None) -> list[Zone]:
    path = db_path or load_config().paths.db
    with _connect(path) as conn:
        rows = conn.execute("SELECT payload FROM zones ORDER BY id").fetchall()
    zones: list[Zone] = []
    for (payload,) in rows:
        try:
            zone = Zone.from_dict(json.loads(payload))
        except (ValueError, TypeError, json.JSONDecodeError):
            continue
        if camera is None or zone.matches_camera(camera):
            zones.append(zone)
    return zones


def get_zone(zone_id: str, db_path: Path | str | None = None) -> Zone | None:
    path = db_path or load_config().paths.db
    with _connect(path) as conn:
        row = conn.execute("SELECT payload FROM zones WHERE id = ?",
                           (zone_id,)).fetchone()
    if row is None:
        return None
    try:
        return Zone.from_dict(json.loads(row[0]))
    except (ValueError, TypeError, json.JSONDecodeError):
        return None


def upsert_zone(zone: Zone, db_path: Path | str | None = None) -> Zone:
    path = db_path or load_config().paths.db
    now = _now()
    with _connect(path) as conn:
        existing = conn.execute(
            "SELECT created_ts, payload FROM zones WHERE id = ?",
            (zone.id,)).fetchone()
        created = existing[0] if existing and existing[0] else None
        if created is None and existing is not None:
            try:
                created = json.loads(existing[1]).get("created_ts")
            except (TypeError, ValueError, json.JSONDecodeError):
                created = None
        zone.created_ts = created or zone.created_ts or now
        zone.updated_ts = now
        conn.execute(
            "INSERT INTO zones(id, payload, updated_ts, created_ts)"
            " VALUES (?,?,?,?)"
            " ON CONFLICT(id) DO UPDATE SET payload = excluded.payload,"
            " updated_ts = excluded.updated_ts,"
            " created_ts = COALESCE(zones.created_ts, excluded.created_ts)",
            (zone.id, json.dumps(zone.to_dict(), sort_keys=True), now,
             zone.created_ts))
    return zone


def delete_zone(zone_id: str, db_path: Path | str | None = None) -> bool:
    path = db_path or load_config().paths.db
    with _connect(path) as conn:
        cur = conn.execute("DELETE FROM zones WHERE id = ?", (zone_id,))
    return cur.rowcount > 0


def set_meta(key: str, value: str, db_path: Path | str | None = None) -> None:
    path = db_path or load_config().paths.db
    with _connect(path) as conn:
        conn.execute(
            "INSERT INTO app_meta(key, value, updated_ts) VALUES (?,?,?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value,"
            " updated_ts = excluded.updated_ts", (key, value, _now()))


def get_meta(key: str, db_path: Path | str | None = None) -> str | None:
    path = db_path or load_config().paths.db
    with _connect(path) as conn:
        row = conn.execute("SELECT value FROM app_meta WHERE key = ?",
                           (key,)).fetchone()
    return row[0] if row else None


def load_enabled_zones(db_path: Path | str | None = None,
                       camera: str | None = None) -> list[Zone]:
    """Enabled zones for one camera, else the legacy config list.

    A zone with an empty camera id applies to every camera. A zone bound to a
    different camera is not applied to this run.
    """
    zones = [z for z in list_zones(db_path, camera=camera) if z.enabled]
    if zones:
        return zones
    cfg = load_config()
    if not cfg.zone.enabled:
        return []
    out: list[Zone] = []
    for item in cfg.zone.zones:
        try:
            zone = legacy_zone(item)
            zone.dwell_seconds = float(cfg.zone.dwell_seconds)
            out.append(zone)
        except (ValueError, TypeError, KeyError):
            continue
    return out
