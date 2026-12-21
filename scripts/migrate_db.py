#!/usr/bin/env python3
"""Apply database migrations explicitly (Stage 15).

The API also migrates on startup inside its lifespan. This script runs the
same idempotent migrations for pre-deploy checks and prints the resulting
schema version; it never touches data rows.

Usage:
    .venv/bin/python scripts/migrate_db.py
    NEURAL_DB_PATH=/var/data/app_data.db .venv/bin/python scripts/migrate_db.py
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from config.config import load_config
from src.api.retention import retention_config
from src.analysis.migrations import apply_migrations, migration_status


def main() -> int:
    db_path = Path(load_config().paths.db)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=10.0)
    try:
        before = migration_status(conn)
        applied = apply_migrations(conn)
        after = migration_status(conn)
    finally:
        conn.close()
    print(f"database: {db_path}")
    print(f"schema before: {before['current']}  after: {after['current']}")
    print(f"applied: {[row.get('version') for row in applied] or 'none'}")
    print(f"pending: {after['pending'] or 'none'}")
    print(f"retention: {retention_config()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
