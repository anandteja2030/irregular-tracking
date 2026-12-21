# NEURAL COMMAND — Architecture

NEURAL COMMAND is a CCTV surveillance system. Its scope is surveillance
only, in four profiles: banking, college campus, restricted area and
general building security. This document describes the runtime
architecture, data flow and persistence model.

## 1. High-level layout

```
Browser (React 19 + TypeScript, Vite)
        │  HTTPS REST + WSS job progress
        ▼
FastAPI service (src/api)  ──►  OpenCV / YOLOv4-tiny detector
        │                          │
        │                          ▼
        │                    Kalman + Hungarian tracker
        │                          │
        │                          ▼
        │              movement features + ScenarioCalibrator
        │                          │
        │                          ▼
        │              rule engine + Isolation Forest + fusion
        │                          │
        │                          ▼
        │              typed zones + lifecycle events + evidence
        │                          │
        ▼                          ▼
SQLite (data/app_data.db)  ◄──  logger / repository
```

In the single-container deployment the console is served from the same
origin as the API (`frontend/dist` copied into the image). In the split
deployment the console runs on Vercel and the API on Render.

## 2. Engine pipeline

`src/pipeline.py` (`TrackingPipeline`) runs one analysis:

1. `src/video/video_input.py` opens the source (file, webcam id, or a
   callable frame source).
2. `src/video/preprocessing.py` resizes and prepares frames.
3. `src/video/detection.py` runs the colour/contour detector; on live
   captures `src/video/motion_detection.py` adds a MOG2 moving-foreground
   pass before tracking. File runs keep the calibrated colour path.
4. `src/video/object_detector.py` runs YOLOv4-tiny COCO on CPU and reports
   only the allow-listed classes from `config.detector.classes`.
5. `src/tracking/kalman.py` + `src/tracking/track_manager.py` assign
   detections to tracks with the Hungarian algorithm, maintain unique IDs
   and coast through missed detections.
6. `src/analysis/features.py` computes speed, direction and acceleration.
7. `src/analysis/calibration.py` (`ScenarioCalibrator`) learns per-run
   speed percentiles and an 8-octant direction histogram.
8. `src/anomaly/rules.py`, `src/anomaly/isolation.py` and
   `src/anomaly/fusion.py` produce rule, ML and scene-relative scores and
   the Normal / Suspicious / Irregular verdict plus an explanation.
9. `src/zones/` (typed zones) and `src/analysis/evidence.py` /
   `src/analysis/episodes.py` build structured evidence and grouped alert
   episodes. Entry, exit and dwell events are recorded.
10. `src/analysis/logger.py` persists observations, summaries, track
    points, calibration snapshots, zones, zone events, evidence, reviews and
    run statistics to SQLite.

The same pipeline runs for recorded files, CLI runs and live webcam
captures. Only detection coverage differs between file and live paths;
judgement code is shared.

## 3. API layer

`src/api/main.py` builds the FastAPI app. Routes live in `src/api/routes/`
(system, config, sources, videos, jobs, sessions, tracks, anomalies, scene,
evaluation, media, zones, admin, status, live). Shared payload builders are
in `src/api/analytics.py`. Persistence reads go through
`src/api/repository.py`.

- `src/api/jobs.py`: one-worker `ThreadPoolExecutor`, cooperative
  cancellation, progress WebSocket at `/api/v1/jobs/{id}/ws`.
- `src/api/uploads.py`: streaming validation (extension, MIME, magic bytes,
  container match, real OpenCV decode).
- `src/api/session_store.py`: bounded in-process retention of preview JPEGs,
  structured evidence and live enrichments. Durable copies live in SQLite.
- `src/api/main.py` lifespan runs migrations on start and shuts down
  workers.

## 4. Persistence

SQLite only (Option B). Schema version is recorded in `app_meta` /
`PRAGMA user_version`. Migrations are additive and idempotent
(`CREATE TABLE IF NOT EXISTS`, `ALTER TABLE` only when a column is absent).
Tables:

| Table | Contents |
| --- | --- |
| `run_stats` | one row per run |
| `track_events` | one row per observation |
| `track_summaries` | one row per track |
| `track_points` | one row per observed centroid |
| `calibration_snapshots` | versioned scene baseline per session |
| `ground_truth` | per-observation labels |
| `zones` | typed zone payload |
| `zone_events` | entry, exit, dwell, repeat |
| `anomaly_evidence` | structured evidence per elevated event |
| `anomaly_reviews` | operator review status |
| `anomaly_alerts` | grouped alert episodes |
| `audit_log` | mutating requests |
| `app_meta` | active profile and small settings |

PostgreSQL is intentionally refused: a PostgreSQL URL raises `RuntimeError`
at startup.

## 5. Frontend

React 19 + TypeScript + Vite. Routes: Command Overview, Video Studio,
Track Explorer, Anomaly Center, Scene Intelligence, Zone Control, Camera
Management, Scene Profiles, Evaluation & Reports, System Settings, System
Status, Access & Audit. Charts are dependency-free SVG built from persisted
rows. The console reads the versioned `/api/v1` API.

## 6. Security and operations

Authentication is on by default with opaque hashed sessions, not JWT. Roles:
administrator, security operator, viewer, auditor. HTTPS enforcement, CSP,
secure headers, rate limiting, error monitoring, backups, retention and
maintenance are implemented (Stage 16). See `docs/SECURITY_AND_PRIVACY.md`.

## 7. Deployment

Production split: Vercel console + one Render Docker web service with
SQLite on a persistent disk at `/var/data`. Single instance, single worker.
See `docs/DEPLOYMENT_GUIDE.md` and `docs/STAGE_15_DEPLOYMENT.md`.
