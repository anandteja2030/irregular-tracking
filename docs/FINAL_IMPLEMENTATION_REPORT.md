# NEURAL COMMAND — Final Implementation Report

Date: 2026-12-15. Scope: Stages 1–18.

## 1. What was implemented

- CCTV surveillance product in four profiles (banking, college campus,
  restricted area, general security) with project identity and scope
  (`src/profiles/`, `docs/PROJECT_SCOPE.md`).
- Object detection using YOLOv4-tiny COCO on CPU with a 12-class
  surveillance allow-list, plus a colour/contour engine and MOG2
  moving-foreground detection on live captures.
- Kalman + Hungarian tracking with unique IDs, trajectories, coasting.
- Movement features (speed, direction, acceleration, straightness) using
  correct timestamps.
- Per-run scenario calibration (speed percentiles, direction histogram).
- Rule engine, Isolation Forest and scene-relative scoring with fusion and
  human-readable explanations.
- Typed zones (8 types) with rectangle/polygon geometry, per-zone dwell
  limits, cooldowns, severity, allowed classes/roles, camera binding.
- Entry, exit and dwell zone events.
- Structured alert evidence and grouped alert episodes with review status.
- Recorded-video processing end to end (upload → job → session → exports).
- Live webcam tracking end to end (getUserMedia → per-frame scoring →
  stop persists a session).
- RTSP probe endpoint (probe only, no capture as job source).
- Persistence: observations, summaries, track points, calibration snapshots,
  zones, zone events, evidence, reviews, alerts, audit log.
- Authentication with roles and permissions, opaque hashed sessions.
- Security/operations: HTTPS enforcement, CSP, secure headers, rate
  limiting, error monitoring, backups, retention, maintenance.
- Performance instrumentation and bounded job queue.
- Evaluation framework, annotation guide, benchmark runner.
- React console with all surfaces and a Status page.
- Deployment configuration: Docker, render.yaml, vercel.json, .env.example.
- Database migrations (additive, idempotent).
- Stage 17 deployment verification script.

## 2. What was improved

- Upload validation (extension → MIME → magic bytes → container → decode).
- Graceful shutdown cancels jobs and joins workers.
- Trajectories and calibration snapshots persisted (previously in-process).
- Legacy databases remain readable with schema migration.
- Console surfaces explain what they measure; charts break on missing
  values instead of drawing zero.
- Anomaly verdicts carry structured evidence and grouped episodes.
- Live captures add MOG2 detection while file runs keep the calibrated
  colour path; both share judgement code.

## 3. What was already working and preserved

- Core detection, tracking, scoring and CLI pipeline were preserved.
- Existing API contracts and SQLite schema remained readable; migrations
  are additive.
- Sample videos and CLI entry point remain.

## 4. Files changed

161+ files changed across `src/` (57), `frontend/` (38), `tests/` (16),
`docs/` (14), `scripts/` (5), plus configuration (`render.yaml`,
`docker-compose.yml`, `Dockerfile`, `.env.example`, `.gitignore`,
`README.md`, `CHANGELOG.md`). Key areas: `src/api/`, `src/analysis/`,
`src/anomaly/`, `src/tracking/`, `src/video/`, `src/zones/`,
`frontend/src/`, `tests/`, `docs/`.

## 5. Tests run

- Backend: `.venv/bin/python -m pytest tests -q` → 477 passed, 0 failed,
  1 warning (130.24s).
- Frontend typecheck: `npm run typecheck` → exit 0.
- Frontend tests: `npm test` → 212 passed / 31 files.
- Frontend build: `npm run build` → success.
- Deployment verification: `scripts/verify_deployment.py --max-frames 240`
  → 22 passed, 0 failed.
- Session persistence after restart: `--session <id>` → 10 passed, 0 failed.

## 6. Features verified

See `docs/FINAL_QA_REPORT.md`. Summary: engine contracts, API contracts,
persistence and restart, auth/security/ops, zones and events, alerts and
review, live ingest (API-level), RTSP probe, performance, deployment
config and end-to-end deployment verification including persistence after
restart.

## 7. Features not verified

Real webcam in browser, real RTSP camera, GPU inference, real TLS
deployment, multiple API processes, real benchmark dataset run, real
Vercel/Render deployment, Docker image build.

## 8. Features requiring external credentials

Real Vercel/Render deployment requires accounts, `NEURAL_ADMIN_PASSWORD`,
`CORS_ALLOWED_ORIGINS`, `VITE_API_BASE_URL`, `VITE_WS_BASE_URL`, and (for
RTSP) camera credentials. No credentials are stored in the repository.

## 9. Features requiring labelled footage

Any accuracy metric (detection, tracking, movement, anomaly) requires a
lawfully obtained, verified labelled CCTV dataset. None ships with the
repository.

## 10. Supported model classes

YOLOv4-tiny COCO, allow-listed to 12 classes: person, backpack, handbag,
suitcase, umbrella, chair, bench, car, truck, bus, motorcycle, bicycle.
Colour/contour engine reports colour and shape only. No face, identity,
weapon or intent.

## 11. Measured accuracy

None. Accuracy is NOT YET MEASURED. No labelled CCTV dataset is available.

## 12. Deployment status

Configuration complete and tested locally. No real Vercel or Render
deployment was performed (no accounts/credentials/Docker daemon). Local
production-mode verification passed (22 + 10 checks, 0 failed).

## 13. Production URLs

None genuinely deployed. Local verification used
`http://127.0.0.1:3200`.

## 14. Remaining limitations

- Accuracy not measured.
- RTSP probe only, not hardware-verified.
- Webcam not hardware-verified.
- GPU not verified.
- Single instance/worker, SQLite single-writer.
- Per-run calibration, not per-camera reuse.
- Role-based zone access unverified (no role source).
- Evidence not in CSV export.
- Zone events depend on tracked presence.
- Real deployment not performed.
- Docker image not built locally.
- No labelled dataset.

## 15. Final acceptance

All final acceptance requirements are met except those blocked by missing
labelled data, credentials, external account access or unavailable hosting
resources, which are documented above. No unsupported AI capabilities or
accuracy claims are presented.
