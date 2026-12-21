"""Consistent online backup of the SQLite analysis database.

Usage:
    .venv/bin/python scripts/backup_db.py                 # data/backups/
    .venv/bin/python scripts/backup_db.py --keep 14

The sqlite3 backup API copies a live WAL database consistently, which `cp`
does not. A SHA-256 sidecar and a quick_check result are written next to each
copy so a restore can be verified before it replaces anything.

Restore (manual, deliberate):
    1. Stop the API and any analysis worker.
    2. Verify:  sha256sum -c data/backups/<file>.db.sha256
    3. Move the current database aside, keeping it as <name>.pre-restore.
    4. Copy the backup to the configured database path.
    5. Start the API; migrations are additive and run automatically.
"""
from __future__ import annotations

import argparse
import hashlib
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.config import load_config  # noqa: E402


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def backup(destination: Path, keep: int,
           source: Path | str | None = None) -> dict:
    source = Path(source or load_config().paths.db)
    if not source.is_file():
        raise SystemExit(f"No database at {source}; nothing to back up.")
    destination.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    target = destination / f"app_data_{stamp}.db"

    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True, timeout=15.0)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    check = sqlite3.connect(f"file:{target}?mode=ro", uri=True, timeout=15.0)
    try:
        result = check.execute("PRAGMA quick_check").fetchone()[0]
    finally:
        check.close()
    digest = sha256_file(target)
    (target.with_name(target.name + ".sha256")).write_text(
        f"{digest}  {target.name}\n", encoding="utf-8")

    backups = sorted(destination.glob("app_data_*.db"), reverse=True)
    removed = []
    for old in backups[keep:]:
        try:
            old.unlink()
            old.with_name(old.name + ".sha256").unlink(missing_ok=True)
            removed.append(old.name)
        except OSError:
            continue
    return {"source": source.name, "backup": str(target),
            "bytes": target.stat().st_size, "sha256": digest,
            "quick_check": result, "pruned": removed}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=None,
                        help="destination directory (default data/backups)")
    parser.add_argument("--db", default=None,
                        help="database file (default: the configured database)")
    parser.add_argument("--keep", type=int, default=7,
                        help="number of backups to keep (default 7)")
    args = parser.parse_args()
    source = Path(args.db) if args.db else Path(load_config().paths.db)
    destination = (Path(args.out) if args.out
                   else source.parent / "backups")
    result = backup(destination, max(1, args.keep), source=source)
    print(f"Backup: {result['backup']}")
    print(f"Bytes: {result['bytes']}  quick_check: {result['quick_check']}")
    print(f"SHA-256: {result['sha256']}")
    if result["pruned"]:
        print("Pruned: " + ", ".join(result["pruned"]))


if __name__ == "__main__":
    main()
