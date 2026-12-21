# NEURAL COMMAND — Final Implementation Baseline

Date: **2026-12-15**. Final baseline after Stages 2–18.

## 1. Repository state

- Branch: `feat/phase-14-2-durable-session-intelligence`.
- Working tree: uncommitted (161+ changed files). No push, no reset.
- Docker: no daemon available in this environment; image not built locally.

## 2. Stage A.1 changes (preserved)

- `config/config.py`: `DetectorConfig.classes` defaults to the 12-class
  surveillance allow-list.
- `src/api/routes/system.py`: `GET /system` reports model, load result,
  effective class list and thresholds.
- `README.md`: ground-truth endpoints documented, detector class limit stated.
- `tests/test_api_phase1.py`: asserts model name, allow-list, absence of a
  non-surveillance class and a genuine model load.

## 3. Measured test baseline (final)

| Check | Command | Result |
| --- | --- | --- |
| Backend | `.venv/bin/python -m pytest tests -q` | **477 passed**, 0 failed, 1 warning |
| Frontend | `cd frontend && npm test` | **212 passed / 31 files**, 0 failed |
| Frontend types | `npm run typecheck` | exit 0 |
| Frontend build | `npm run build` | success |
| Deployment verify | `scripts/verify_deployment.py` (local prod mode) | **22 passed**, 0 failed |
| Session persistence | `scripts/verify_deployment.py --session` | **10 passed**, 0 failed |

## 4. Architecture

See `docs/ARCHITECTURE.md`. Pipeline: video → detection (YOLOv4-tiny CPU
allow-list + colour/contour; MOG2 on live) → Kalman/Hungarian tracking →
features + calibration → rules + Isolation Forest + fusion → zones + evidence
+ episodes → SQLite + API + React console.

## 5. Database

SQLite `data/app_data.db`, schema version 6. See `docs/DATABASE_MIGRATIONS.md`.
Migrations additive and idempotent. PostgreSQL refused.

## 6. Model

YOLOv4-tiny COCO, CPU, 12-class allow-list. Model files in `models/`.
Missing model is non-fatal. See `docs/MODEL_LIMITATIONS.md`.

## 7. API

Versioned `/api/v1`, legacy mirror. See `docs/API_DOCUMENTATION.md`.

## 8. Frontend routes

Command Overview, Video Studio, Track Explorer, Anomaly Center, Scene
Intelligence, Zone Control, Camera Management, Scene Profiles, Evaluation &
Reports, System Settings, System Status, Access & Audit.

## 9. Remaining gaps (honest)

1. No labelled real CCTV footage; accuracy NOT YET MEASURED.
2. RTSP is a probe only; not hardware-verified.
3. Webcam live capture not hardware-verified.
4. GPU inference not verified.
5. Per-camera calibration reuse not implemented (calibration is per run).
6. Role-based zone access has no role source (`role_not_verified`).
7. Evidence not exported in CSV (API/console only).
8. Zone events depend on tracked presence (up to 8-frame tolerance).
9. Real Vercel/Render deployment not performed (no accounts/credentials).

## 10. Deployment blockers

- Render free instance 512 MB; caps set for that.
- SQLite single-writer; one worker.
- No labelled accuracy result.
- No real RTSP camera or CCTV clip in this environment.
- No Docker daemon to build the image locally.
- No real Vercel/Render accounts.
