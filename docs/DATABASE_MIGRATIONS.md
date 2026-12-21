# NEURAL COMMAND — Database Migrations

## 1. Model

SQLite only (Option B). Schema version is recorded in `app_meta` /
`PRAGMA user_version`. Migrations are additive and idempotent:
`CREATE TABLE IF NOT EXISTS`, `ALTER TABLE` only when a column is absent.
Existing rows are never rewritten by an upgrade.

## 2. Automatic migrations

Migrations run in the FastAPI lifespan on every start. No manual step is
required for a normal deploy.

## 3. Explicit migration check

```
.venv/bin/python scripts/migrate_db.py
```

Prints the schema version and pending migrations. Idempotent: running it
twice produces no changes.

## 4. Fresh database

Stop the API, move `data/app_data.db` aside (and its `-wal`/`-shm` files),
and let the next run recreate it. Or set `NEURAL_DB_PATH` to a new file.

## 5. Backup before migration

```
.venv/bin/python scripts/backup_db.py
```

Uses the SQLite backup API (safe on a live WAL database) and writes a
SHA-256 sidecar. Copy backups off the disk.

## 6. PostgreSQL

Not supported by this build. A PostgreSQL URL raises `RuntimeError` at
startup. Moving to PostgreSQL is a code change, not a configuration change.
