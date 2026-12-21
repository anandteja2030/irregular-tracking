# Stage 10 — Database and backend hardening

## Decision: keep SQLite, document its envelope

SQLite is retained for this deployment. The engine, API, scheduler and console
are one process tree on one host, and SQLite with WAL is fast and simple there.
It is **not** replaced blindly.

Use PostgreSQL when any of these become true:

* more than one API instance or more than one analysis worker writes;
* concurrent operators need independent write throughput;
* the database must survive the API host being replaced without a persistent
  volume;
* reporting or retention jobs run in a separate service.

Serverless temporary storage is never safe for the database. Render's
ephemeral filesystem is not a database volume: mount a persistent disk and set
`NEURAL_DB_PATH` (or the configured database path) to it, or move to
PostgreSQL. There is no code path that silently writes the database into a
temporary directory.

## Entity review

| entity | decision | where |
|---|---|---|
| Users | **added in Stage 11** (`users`, `auth_sessions`, `login_attempts`) together with real authentication. Password hashes only; no plaintext. | `src/auth/store.py` |
| Roles | **added in Stage 11** as a checked permission matrix (administrator, security operator, viewer, auditor), enforced by the API on every request. | `src/auth/permissions.py` |
| Cameras | **added** as a first-class record. Identity, label, location, kind, scene binding, enabled flag and a non-secret credential alias. | `cameras` |
| Camera credentials | **never stored.** Only `credential_ref`, an alias resolved from environment variables or `data/rtsp_cameras.json` (gitignored). URLs and passwords are rejected at the API boundary. | `cameras.credential_ref` |
| Scene profiles | added | `scene_profiles` |
| Calibration snapshots | per run | `calibration_snapshots` (existing) |
| Per-camera calibration | added, keyed by `(profile_id, version)`; history is never deleted by a reset | `camera_calibrations` |
| Zones | existing | `zones`, `zone_events` |
| Video sessions | existing | `run_stats` |
| Processing jobs | **in memory by design.** A job holds a live pipeline and a cancellation event; persisting it would claim a restart can resume work it cannot. Completed results are durable. | `src/api/jobs.py` |
| Object detections | existing as observations | `track_events` |
| Track summaries | existing | `track_summaries` |
| Trajectory points | existing, now with real box width/height | `track_points` |
| Movement events | existing | `track_movement`, `zone_events` |
| Anomaly events | existing, unique per `(session, frame, track)` | `track_events` |
| Alert episodes | existing | `alert_episodes`, `alert_reviews` |
| Alert evidence | existing | `anomaly_evidence`, `alert_episodes.payload` |
| Human review records | existing | `anomaly_reviews`, `alert_reviews` |
| Ground-truth labels | existing | `ground_truth`, `tracking_ground_truth` |
| Evaluation runs | **added in Stage 12** as the `evaluation_runs` table storing dataset id, model version, configuration, date, metrics, confusion matrix, detailed errors, report path and split independence. Per-session evaluation is still recomputed from labels. | `src/evaluation/datasets.py` |
| Audit logs | existing | `audit_log` |
| Session → camera binding | added, records profile, camera, calibration version, status and gate | `session_scene_bindings` |

## Migrations

`src/analysis/migrations.py` holds ordered migrations. Each runs once inside
the caller's transaction and is recorded in `schema_migrations`.

| version | name | effect |
|---|---|---|
| 1 | `query_indexes` | session/level/track/frame/score/episode indexes, run and label indexes |
| 2 | `dedupe_track_events` | keeps the newest duplicate observation, then adds a unique index on `(session, frame_idx, track_id)` |
| 3 | `track_point_box` | adds nullable `box_w` and `box_h` |
| 4 | `cameras` | creates the camera table and backfills one row per scene profile |

Rules:

* additive only — no column is dropped, no measurement is rewritten;
* the dedupe deletes only exact duplicates, keeping the highest `id`;
* every migration is idempotent and safe on an old database;
* `GET /admin/database` shows the current versions, pending list, tables,
  indexes, row counts and a `PRAGMA quick_check` result;
* a user-version marker and the migration table let future releases detect an
  old database before reading new fields.

## Transactions and duplicate safety

* `save_session_to_db` clears and rewrites one session inside a single
  transaction, then restores the previous rows if anything fails.
* Trajectory points use `INSERT OR REPLACE` on the `(session, track_id,
  frame_idx)` primary key, so a retry is idempotent.
* Track events are unique per `(session, frame, track)`; a duplicate write is
  rejected by the index instead of silently doubling a count.
* Job admission rejects an identical queued or running job and returns the
  existing job id.
* Creating a second profile for one camera, or a second camera with the same
  id, is rejected with a clear 409.
* Scene calibration versions are append-only; starting a new warm-up
  supersedes an unfinished one instead of overwriting it.
* A session binding is inserted once per session (`PRIMARY KEY(session)`).

## Persistence across restart

Durable: sessions, observations, summaries, trajectory points, zone events,
movement profiles, alerts, evidence, reviews, labels, coverage, tracking
ground truth, scene profiles, calibration history, cameras, bindings and the
audit log.

Process-local by design: in-progress analysis jobs, in-progress live captures,
in-progress RTSP captures, retained preview frames and in-memory evidence.
Completed sessions persist their preview frames only for the lifetime of the
API process; this limitation is reported by the media endpoint and the
session detail.

## Retention and deletion

Environment variables:

| variable | default | effect |
|---|---|---|
| `NEURAL_SESSION_RETENTION_DAYS` | `0` | delete sessions older than N days; `0` keeps everything |
| `NEURAL_UPLOAD_RETENTION_HOURS` | `24` | delete stale uploaded videos |
| `NEURAL_UPLOAD_TTL_HOURS` | `24` | upload admission TTL |

Endpoints:

* `GET /admin/retention` — effective policy;
* `POST /admin/retention/run` — perform the deletions and return counts;
* `DELETE /admin/sessions/{id}` — delete one session and every dependent row;
* `POST /admin/reset` — erase all sessions and artifacts, keeping camera
  configuration and calibration.

Retention never deletes cameras, scene profiles or their calibration history.

## Backup

`scripts/backup_db.py` uses the SQLite online backup API, verifies the copy
with `PRAGMA quick_check`, writes a SHA-256 sidecar, and prunes older copies.

```bash
.venv/bin/python scripts/backup_db.py --keep 14
sha256sum -c data/backups/app_data_<stamp>.db.sha256
```

Do not copy a live database with `cp`: a WAL file can be mid-write. Stop
writes or use the script.

## Restore

1. Stop the API and every analysis worker.
2. Verify the backup checksum and keep the current database as
   `<name>.pre-restore`.
3. Copy the verified backup to the configured database path.
4. Start the API once; pending migrations apply idempotently.
5. Check `GET /admin/database`: `quick_check` is `ok`, migrations are current,
   and session counts match the backup manifest.

## Remaining limits

* Accounts and roles exist since Stage 11; request-body signing and MFA do
  not. See `docs/STAGE_11_AUTH.md`.
* No separate evaluation-run table; evaluation is recomputed from stored
  labels and observations, which keeps ground truth authoritative.
* PostgreSQL is documented, not implemented. The SQL layer is small and
  parameterised, but a driver abstraction was deliberately not added without a
  deployment that needs it.
