"""Consistent SQLite backups and periodic maintenance (Stage 16).

A backup uses the SQLite online backup API, so it is safe while the API is
writing. Each copy gets a SHA-256 sidecar. The maintenance thread runs only
when ``NEURAL_MAINTENANCE_INTERVAL_HOURS`` is greater than zero; it applies
retention and, when due, writes a backup.

Environment:
    NEURAL_MAINTENANCE_INTERVAL_HOURS  default 0 (off)
    NEURAL_BACKUP_INTERVAL_HOURS       default 24
    NEURAL_BACKUP_KEEP                 default 7 copies
    NEURAL_BACKUP_DIR                  default <database directory>/backups
"""
from __future__ import annotations

import hashlib
import os
import shutil
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from config.config import load_config

_LOCK = threading.Lock()
_STATE: dict = {
    "last_run_ts": None,
    "last_backup_ts": None,
    "last_backup_name": None,
    "last_error": None,
    "runs": 0,
}
_THREAD: threading.Thread | None = None
_STOP = threading.Event()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _float_env(name: str, default: float) -> float:
    try:
        return max(0.0, float(os.environ.get(name, "").strip() or default))
    except ValueError:
        return default


def _int_env(name: str, default: int) -> int:
    try:
        return max(1, int(os.environ.get(name, "").strip() or default))
    except ValueError:
        return default


def maintenance_interval_hours() -> float:
    return _float_env("NEURAL_MAINTENANCE_INTERVAL_HOURS", 0.0)


def backup_interval_hours() -> float:
    return _float_env("NEURAL_BACKUP_INTERVAL_HOURS", 24.0)


def backup_keep() -> int:
    return _int_env("NEURAL_BACKUP_KEEP", 7)


def database_path() -> Path:
    return Path(load_config().paths.db)


def backup_dir() -> Path:
    raw = os.environ.get("NEURAL_BACKUP_DIR", "").strip()
    path = Path(raw) if raw else database_path().parent / "backups"
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass
    return path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_backup(reason: str = "manual") -> dict:
    """Write one consistent copy plus a SHA-256 sidecar. Never raises."""
    source = database_path()
    if not source.is_file():
        return {"ok": False, "error": "database file does not exist",
                "reason": reason}
    target_dir = backup_dir()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    name = f"{source.stem}-{stamp}.db"
    target = target_dir / name
    temp = target_dir / f".{name}.tmp"
    try:
        src = sqlite3.connect(f"file:{source}?mode=ro", uri=True, timeout=10.0)
        dst = sqlite3.connect(temp)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        os.replace(temp, target)
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
        digest = _sha256(target)
        (target_dir / f"{name}.sha256").write_text(
            f"{digest}  {name}\n", encoding="utf-8")
        _prune(target_dir, keep=backup_keep())
        info = {
            "ok": True,
            "name": name,
            "bytes": target.stat().st_size,
            "sha256": digest,
            "ts": _now(),
            "reason": reason,
        }
        with _LOCK:
            _STATE["last_backup_ts"] = info["ts"]
            _STATE["last_backup_name"] = name
            _STATE["last_error"] = None
        return info
    except Exception as exc:                           # noqa: BLE001
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        with _LOCK:
            _STATE["last_error"] = f"{type(exc).__name__}: {exc}"[:300]
        return {"ok": False, "error": "backup failed", "reason": reason}


def _prune(directory: Path, *, keep: int) -> None:
    copies = sorted(directory.glob("*.db"), key=lambda p: p.stat().st_mtime,
                    reverse=True)
    for old in copies[keep:]:
        old.unlink(missing_ok=True)
        old.with_name(old.name + ".sha256").unlink(missing_ok=True)


def list_backups() -> list[dict]:
    directory = backup_dir()
    items = []
    for path in sorted(directory.glob("*.db"),
                       key=lambda p: p.stat().st_mtime, reverse=True):
        sidecar = path.with_name(path.name + ".sha256")
        items.append({
            "name": path.name,
            "bytes": path.stat().st_size,
            "modified_ts": datetime.fromtimestamp(
                path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
            "sha256_present": sidecar.is_file(),
        })
    return items


def _backup_due() -> bool:
    last = _STATE.get("last_backup_ts")
    if not last:
        return True
    try:
        then = datetime.fromisoformat(last)
    except ValueError:
        return True
    age_h = (datetime.now(timezone.utc) - then).total_seconds() / 3600.0
    return age_h >= backup_interval_hours()


def run_maintenance_once(*, force_backup: bool = False) -> dict:
    """Apply retention and write a backup when one is due."""
    result: dict = {"ts": _now(), "retention": None, "backup": None}
    try:
        from src.api.retention import purge_expired_sessions
        result["retention"] = purge_expired_sessions()
    except Exception as exc:                           # noqa: BLE001
        result["retention"] = {"error": f"{type(exc).__name__}: {exc}"[:200]}
    if force_backup or _backup_due():
        result["backup"] = create_backup(reason="scheduled")
    with _LOCK:
        _STATE["last_run_ts"] = result["ts"]
        _STATE["runs"] += 1
    return result


def maintenance_state() -> dict:
    with _LOCK:
        state = dict(_STATE)
    backups = list_backups()
    return {
        "enabled": maintenance_interval_hours() > 0,
        "interval_hours": maintenance_interval_hours(),
        "backup_interval_hours": backup_interval_hours(),
        "keep": backup_keep(),
        "backup_count": len(backups),
        "latest_backup": backups[0] if backups else None,
        "last_run_ts": state["last_run_ts"],
        "last_backup_ts": state["last_backup_ts"],
        "last_backup_name": state["last_backup_name"],
        "last_error": state["last_error"],
        "runs": state["runs"],
        "note": ("Backups use the SQLite online backup API and are written "
                 "next to the database unless NEURAL_BACKUP_DIR is set. Copy "
                 "them off the disk; a disk failure removes both."),
    }


def _loop(interval_s: float) -> None:
    while not _STOP.wait(interval_s):
        try:
            run_maintenance_once()
        except Exception:                              # noqa: BLE001
            pass


def start_maintenance() -> bool:
    """Start the daemon thread when an interval is configured."""
    global _THREAD
    interval = maintenance_interval_hours()
    if interval <= 0:
        return False
    if _THREAD is not None and _THREAD.is_alive():
        return True
    _STOP.clear()
    _THREAD = threading.Thread(target=_loop, args=(interval * 3600.0,),
                               name="neural-maintenance", daemon=True)
    _THREAD.start()
    return True


def stop_maintenance() -> None:
    global _THREAD
    _STOP.set()
    thread = _THREAD
    _THREAD = None
    if thread is not None and thread.is_alive():
        thread.join(timeout=2.0)


def disk_usage(path: Path) -> dict:
    try:
        usage = shutil.disk_usage(path)
        return {"total_bytes": usage.total, "free_bytes": usage.free,
                "used_bytes": usage.used}
    except OSError as exc:
        return {"error": f"{type(exc).__name__}: {exc}"[:200]}


def reset_state() -> None:
    """Test helper: clear counters and stop the thread."""
    stop_maintenance()
    with _LOCK:
        _STATE.update({"last_run_ts": None, "last_backup_ts": None,
                       "last_backup_name": None, "last_error": None,
                       "runs": 0})
    time.sleep(0)
