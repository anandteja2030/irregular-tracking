# Changelog

All changes are in the working tree of this repository. Dates are UTC.

## 2026-12-15 — Stage 15: production deployment architecture

**Added**

- Deployment architecture: Vercel serves the React/Vite console from
  `frontend/`; one Render Docker Web Service runs FastAPI and the CV pipeline;
  SQLite, uploads and output live on a Render persistent disk at `/var/data`.
  `docs/STAGE_15_DEPLOYMENT.md` records the design, steps and limits.
- `render.yaml` Blueprint: Starter plan, one instance, 10 GB disk at
  `/var/data`, `/health` check, production env vars and dashboard secrets.
- `frontend/vercel.json`: Vite build, SPA rewrite for nested routes, asset
  caching, security headers and `Permissions-Policy: camera=(self)`.
- `GET /ready` (and `/api/v1/ready`): public readiness that reports database
  schema/pending migrations and detector model status separately from
  `/health`; returns 503 when either is not ready.
- Environment wiring: `ENVIRONMENT`, `DATABASE_URL` (SQLite only),
  `CORS_ALLOWED_ORIGINS`, `UPLOAD_DIRECTORY`, `MODEL_PATH`,
  `MAX_UPLOAD_SIZE_MB`, `VIDEO_RETENTION_DAYS`, `LOG_LEVEL`, plus
  `NEURAL_DATA_DIR`, `NEURAL_DB_PATH` and `NEURAL_OUTPUT_DIR`. PostgreSQL URLs
  are refused with a clear error. `SECRET_KEY`/`JWT_SECRET` are not used.
- `scripts/migrate_db.py` for explicit, idempotent migrations.
- Root `.env.example` and `frontend/.env.example`; `.gitignore` covers local
  env files and Vercel state.
- Cross-origin support: CORS with credentials from an exact origin list,
  `SameSite=None; Secure` cookies in production, in-memory CSRF token for the
  console, XHR uploads with credentials, and authenticated WebSocket
  handshakes with an Origin allow-list.
- Production Docker command: one Uvicorn worker, proxy headers, no reload,
  `LOG_LEVEL`-driven log level.
- Tests: `tests/test_stage15_deployment.py` (9 tests) and frontend cases for
  `VITE_WS_BASE_URL` and the in-memory CSRF header.

**Changed**

- `config/config.py` resolves the data directory, database file, output
  directory and model directory from the deployment variables.
- Frontend API layer uses `credentials: "include"` and the memory CSRF token
  when the API is on another origin.

**Results**

- Backend: 465 passed. Frontend: 210 tests / 30 files, typecheck and build
  pass. Local `/health` and `/ready` return 200; a real browser completed
  login, a nested-route refresh, an upload analysis and sign-out.

**Limits**

- No real Vercel or Render deployment was performed (no accounts or
  credentials here), and no Docker daemon was available to build the image.
- PostgreSQL is not implemented; the SQLite single-instance limits are
  documented.
- No GPU on the documented Render plan; no real webcam or RTSP hardware was
  exercised.

## 2026-12-15 — Stages 13–14: performance management and final QA

**Added**

- Performance observability (`src/observability/performance.py`): measured CPU,
  current and peak RSS, model load time and backend, processing FPS, job
  end-to-end latency, queue wait, active tracks, dropped frames, processing
  failures and a bounded frame queue that drops the oldest frame.
- `GET /api/v1/performance`: live process metrics, model load record, active
  jobs/cameras/tracks, queue state, configured limits, totals and the last 20
  run records. Jobs, live captures and RTSP captures record their own measured
  cost.
- Bounded job admission (`NEURAL_MAX_QUEUED_JOBS`, default 8):
  `POST /api/v1/jobs` returns HTTP 429 `queue_full` when the waiting queue is
  full. Job manager `stats()`, `start()` and graceful `shutdown()`.
- Env-tunable resource caps and options: `NEURAL_MAX_LIVE_SESSIONS`,
  `NEURAL_MAX_RTSP_SESSIONS`, `NEURAL_INFERENCE_STRIDE`,
  `NEURAL_LIVE_INFERENCE_STRIDE`, `NEURAL_YOLO_INPUT_SIZE`,
  `NEURAL_YOLO_TARGET` (cpu/cuda/opencl, CPU fallback when unavailable).
- Shared detector records real load time and serializes inference because the
  OpenCV DNN net is not thread-safe.
- Graceful shutdown: live cancel, bounded RTSP thread joins with camera
  release, job cancel and bounded wait, executor shutdown; manager reopens at
  the next in-process startup.
- `scripts/benchmark_performance.py` measuring detector, file pipeline,
  bounded job queue, bounded frame queue and optional live HTTP latency;
  outputs `output/performance/benchmark.json` and
  `docs/PERFORMANCE_REPORT.md`.
- Docs: `STAGE_13_PERFORMANCE.md` (CPU-only and GPU-capable deployment
  requirements, optimisations applied/left opt-in), `FINAL_QA_REPORT.md`.
- Tests: `tests/test_stage13_performance.py` (11 tests).

**Fixed during final QA**

- XHR video upload now sends the `X-CSRF-Token` double-submit header
  (`frontend/src/lib/api.ts`); previously the console upload was refused with
  "missing a valid CSRF token".
- Job manager is reopened at API startup after an in-process shutdown, so
  repeated app lifecycles keep accepting work.

**QA results**

- Backend: 456 passed, 0 failed (339 main + 117 slow).
- Frontend: TypeScript typecheck clean, 30 files / 208 tests passed,
  production build passed.
- Real browser click-through: login, camera, scene profile, zone, upload,
  processing, detection/tracking, movement, anomaly, alert review, evaluation,
  history and logout all passed; mobile 390 px layout has no horizontal
  overflow on 11 routes. Details and evidence: `docs/FINAL_QA_REPORT.md`.

**Limits**

- Real-world accuracy remains NOT YET MEASURED (no labelled CCTV dataset).
- Real webcam/RTSP capture and GPU inference were not exercised on this host.

## 2026-12-15 — Stages 11–12: authentication, RBAC, privacy and accuracy evaluation

**Added**

- Stage 11 authentication (`src/auth/`): PBKDF2-HMAC-SHA256 password hashing
  (600k iterations, per-password salt), random session tokens stored only as
  SHA-256, HttpOnly SameSite cookies plus CSRF double-submit, optional Bearer
  clients, login rate limiting, logout, self password change and a first-start
  administrator bootstrapped from `NEURAL_ADMIN_PASSWORD` or a one-time
  owner-only file.
- Role matrix enforced on the backend (`src/auth/permissions.py`):
  administrator, security operator, viewer, auditor. Protected surfaces
  include camera management, uploads, footage, alert review, zones, scene
  profiles, user administration, evaluation writes, system configuration and
  the audit log. Camera credentials stay alias-only.
- User management API (`/users`) and the Access & Audit page (`/access`):
  create, role change, enable/disable, password reset, sign-out everywhere,
  last-administrator protection, audit log view and audit action labels.
- Frontend `AuthProvider`, protected routes, login page and sign-out control.
- Security headers, configurable rate limits, audit retention
  (`NEURAL_AUDIT_RETENTION_DAYS`) and expired-session cleanup in retention.
- Stage 12 evaluation: dataset manifest validation and categories, template
  and annotation instructions under `datasets/`, `NOT YET MEASURED` status,
  per-class detection metrics, mAP, ROC-AUC, event-level anomaly metrics,
  detection delay, duplicate alerts, error analysis buckets, condition
  breakdown and measured processing runtime. Stored runs in `evaluation_runs`
  with model version, config, metrics, confusion matrix, errors and reports.
- Benchmark API (`/evaluation/datasets`, `/evaluation/runs`, report and
  instructions) and CLI `scripts/run_dataset_evaluation.py`; the Evaluation
  page shows dataset readiness, accuracy status and stored runs.
- Docs: `STAGE_11_AUTH.md`, `STAGE_12_EVALUATION.md`; tests:
  `test_stage11_auth.py`, `test_stage12_evaluation.py`.

**Changed**

- Migration 5 adds accounts/sessions/login attempts and audit actor columns;
  migration 6 adds `evaluation_runs`.
- Annotations accept optional `object_class`, `confidence`, `anomaly_score`,
  video `category`, `conditions` and `source`; the adapter copies class,
  confidence and fused score when the pipeline reports them.
- Evaluation reports add per-class, mAP, event-level, ROC-AUC, error analysis,
  conditions and processing sections.
- Legacy tests explicitly select `NEURAL_AUTH_MODE=off` in `tests/conftest.py`.

**Limits**

- No real CCTV dataset is present: real-world accuracy is NOT YET MEASURED.
- No MFA, SSO, email reset or per-camera ACLs; rate limiting is per process.
- mAP uses best same-class IoU per prediction; event matching uses majority GT
  object and frame overlap.

## 2026-12-15 — Stages 7–10: scene profiles, live/RTSP, console and database

**Added**

- Stage 7: per-camera scene profiles (`src/scenes/`) with the four required
  templates, validation, versioned calibration keyed by `(profile_id,
  version)`, sufficiency score, history, reset, explicit session import and a
  calibration gate that caps conclusions at `Suspicious`. API under `/scenes`
  and `GET /sessions/{id}/scene-profile`. Console page `/scenes`.
- Stage 8: live transport metrics (`frame_seq`, dropped, out-of-order,
  latency, backlog, gaps), reconnect attempts, server capture binding and
  counters. Optional RTSP ingestion (`src/ingest/rtsp.py`, `src/api/rtsp.py`,
  `/rtsp`) with redacted URLs, server-side aliases and health state. No RTSP
  password is returned, logged or stored in the database.
- Stage 9: `cameras` records and `/cameras` API with measured connection,
  processing and active capture state; `GET /operations`; `/operations`
  board on Command Overview; Camera Management page (`/cameras`, rail index
  07); event detail now returns and renders camera, video moment, bounding
  box, trajectory availability, nearest retained preview frame and baseline.
- Stage 10: ordered migrations (`src/analysis/migrations.py`, schema v8) with
  query indexes, exact-duplicate cleanup plus a unique observation index,
  trajectory box width/height, the `cameras` table and profile backfill.
  Retention (`src/api/retention.py`, `/admin/retention*`), database status
  (`/admin/database`), online backup script (`scripts/backup_db.py --db`) and
  backup/restore steps.
- Docs: `STAGE_7_SCENE_PROFILES.md`, `STAGE_8_LIVE_AND_VIDEO.md`,
  `STAGE_9_SURVEILLANCE_CONSOLE.md`, `STAGE_10_DATABASE.md`.
- Tests: `test_stage7_scene_profiles.py`, `test_stage8_live_rtsp.py`,
  `test_stage9_cameras_operations.py`, `test_stage10_database.py`.

**Changed**

- Track Explorer, Video Studio and live capture accept a scene profile id.
- Existing test expectations updated for the new console route, the extra
  session sub-resource and the new `scene_profile` persistence count key.

**Limits**

- No labelled CCTV/MOT data is available, so no detection or IDF1/HOTA
  accuracy is claimed.
- RTSP needs a long-lived host; it is optional and documented as such.
- PostgreSQL is documented for multi-service deployments but not implemented.
- Users and roles tables are not added because there is no authentication.

## 2026-12-14 — Stage 6: detection coverage and honest classes

**Added**

- `src/video/object_detector.py`: reports the model's real supported class list
  from `coco.names`, the active allow-list, and a weak-detection floor.
  Detections between `uncertain_confidence` (0.15) and `confidence` (0.25) are
  preserved as `uncertain=True` with their real score and no class.
- `src/analysis/coverage.py` and schema version 7 `detection_coverage`:
  expected/processed/skipped/missing frames, detections, uncertain detections,
  tracking losses, processing failures, timestamp range and an honest
  `coverage_complete` statement.
- API: `GET /sessions/{id}/coverage`; `/system` reports `supported_classes`,
  `supported_class_count`, `allowed_classes`, `uncertain_confidence` and a note.
- Console: Detector classes panel in System Settings; Track Telemetry shows the
  class, class confidence and uncertain state.
- `docs/STAGE_6_DETECTION.md`: class support table, uncertain policy, detector
  alternatives and why they were not adopted, and unmeasured limits.

**Fixed**

- The allow-list used `motorcycle`, but this model's class is `motorbike`, so
  motorcycles could never be detected. Fixed in `config/config.py` and the
  parking profile.
- Startup now opens the logger once, so an older database is upgraded before
  the API queries the new columns.

**Tests**

- `tests/test_stage6_detection.py` (6 tests): real class list, allow-list,
  system endpoint, uncertain preservation and floor, incomplete coverage when
  frames are skipped.
- End-to-end: `samples/anomaly_clip.mp4` reported 420/420 frames, 1,051
  detections, 0 uncertain, 1 tracking loss, 0 failures, coverage complete.

**Limits**

- Person/bag/vehicle, small, partial, occluded and low-light accuracy is not
  measured: no labelled real CCTV footage exists.
- No newer detector, ONNX model or specialised classifier was added; only the
  YOLOv4-tiny files exist and no labelled comparison set is available.

## 2026-12-14 — Stage 5: robust multi-object tracking

**Added**

- `src/tracking/track_manager.py`: ByteTrack-style two-stage association with
  high/low confidence tiers. A low detection can continue a track but never
  create one.
- Appearance re-identification of recently lost tracks from a 12-bin
  hue/saturation descriptor, gated by class, gap, position and appearance
  distance. Recovered tracks keep their ID and `reid_count`.
- Lifecycle state per track (`tentative`, `confirmed`, `coasting`) and an
  appearance term in association cost.
- Duplicate prevention across matched and newly created detections in a frame.
- `src/evaluation/tracking_metrics.py`: IDF1, HOTA, DetA, AssA, ID switches,
  fragmentation, mostly/partly tracked and mean track coverage from labelled
  ground truth.
- API: `GET /tracking-evaluation`, `POST`/`DELETE /tracking-ground-truth`.
  Results are `available: false` with a reason when no ground truth or no match
  exists. No metric is claimed for the unlabelled sample.
- `docs/STAGE_5_TRACKING.md`: methods, thresholds, evaluation and limits.

**Tests**

- `tests/test_stage5_tracking.py` (10 tests): weak-detection recovery, no track
  from a weak detection, appearance re-ID and refusal, duplicate suppression,
  lifecycle states, IDF1/HOTA/switches/fragmentation/coverage and unavailable
  cases, ground-truth storage.
- Smoke test: temporary ground truth returned IDF1 0.0334 / HOTA 0.1303 for the
  1,060-point sample prediction; it was deleted and is not an accuracy claim.
- Backend: 401 passed. Frontend: 208 passed / 30 files. Typecheck and build pass.

**Limits**

- No labelled MOT dataset: the sample run has no IDF1/HOTA claim.
- Re-ID uses colour/saturation histograms, not a trained embedding; similar
  colours can confuse it.
- A loss longer than `reid_max_gap_frames` becomes a new ID by design.

## 2026-12-14 — Stage 4: advanced movement intelligence

**Added**

- `src/analysis/movement.py`: additive per-track movement analysis. Measures
  position, direction, speed, acceleration, deceleration, sudden stops,
  direction changes, erratic movement, repeated paths, back-and-forth,
  circular movement, loitering, long stationary periods, zone entry / exit /
  dwell / transitions, object proximity, group movement, trajectory segments
  and an evidence-based disappearance classification.
- Speed uses the measured interval between samples. `VideoFrame.ts_s` now
  carries the container presentation time; live captures use the monotonic
  arrival time. The profile records the timestamp source and says when it fell
  back to frame index / fps.
- Time-based exponential smoothing for speed and heading. All distances are
  pixels and all speeds pixels per second; no physical unit is claimed.
- Repeated paths use a resampled-polyline similarity measure that follows the
  travel direction, so a return to the same place is not enough on its own.
  Sudden stops require motion, a large speed drop and a 0.5 s persistence.
- `src/analysis/logger.py`: schema version 6 adds `track_movement`. A re-save
  replaces a session's movement profiles.
- `src/api/routes/tracks.py`: `GET /sessions/{id}/tracks/{track_id}/movement`.
- Console `MovementIntelligence` panel in Track Explorer: real measured values,
  behaviour flags, stop and turn events, zones, proximity, group and the
  disappearance evidence with its limits.
- `docs/STAGE_4_MOVEMENT.md`: measurements, thresholds and limits.

**Tests**

- `tests/test_stage4_movement.py` (19 tests): synthetic labelled trajectories
  for stationary, straight, variable-interval, sudden stop, short dropout,
  direction change, erratic, repeated path, one return, circular, proximity,
  group, all five disappearance causes, crossing tracks through the real
  tracker, and profile persistence.
- End-to-end: `samples/anomaly_clip.mp4` stored 4 movement profiles; the API
  and the Track Explorer panel show the measured values.
- Backend: 381 passed. Frontend: 208 passed / 30 files. Typecheck and build
  pass.

**Limits**

- No labelled real CCTV footage exists, so no accuracy or detection-rate figure
  is claimed for any movement flag.
- Pixel measurements are not physical distances; the cameras are not
  calibrated.
- Proximity and group movement do not show intent, aggression or a
  relationship between objects.
- Disappearance causes are inferences with an evidence strength, not certainty.

## 2026-12-14 — Stage 3: structured alert evidence and review

**Added**

- `src/analysis/evidence.py`: one evidence record per elevated observation,
  built only from measured values. Missing values stay `null`.
- `src/analysis/alerts.py`: `AlertTracker` groups consecutive observations of
  the same behaviour into one alert episode. A 15 s gap continues the episode;
  a 30 s cooldown suppresses a duplicate; a different track or behaviour
  starts a new alert. The explanation is generated from the measured values
  and states that every score is an anomaly score, not a probability.
- `src/analysis/logger.py`: schema version 5 adds `alert_episodes` and
  `alert_reviews`, plus an `alert_id` column on `track_events`. A re-save of a
  session replaces its alerts and evidence, so an alert from an older run
  cannot linger; a human review is kept and re-attached by alert id.
- `src/api/routes/alerts.py`: list, detail and review endpoints for alert
  episodes, with severity, status and review-status filters.
- `src/pipeline.py` and `src/api/live.py`: alerts and evidence are built during
  analysis, saved with the session and returned by the API.
- Console `AlertEpisodesPanel`: episode list, explanation, measurements,
  recommended action and the four review decisions with note and reviewer.
- `docs/STAGE_3_ALERTS.md`: the alert schema, grouping rules and limits.

**Tests**

- `tests/test_alerts_stage3.py`: required field set, real dwell explanation,
  learned-direction explanation, severity per rule score, duplicate
  suppression, separate incidents after the cooldown, persistence, review
  filters, AI/human separation and stale-alert cleanup on re-save.
- End-to-end: `samples/anomaly_clip.mp4` produced 6 grouped alerts. A review
  saved on `AL00005` stayed after a re-run and the stale alerts disappeared.
- Backend: 362 passed. Frontend: 206 passed / 29 files. Typecheck and build
  pass.

**Limits**

- No labelled real CCTV footage exists here, so no accuracy figure is claimed.
- The reviewer field is free text until authentication supplies an identity.
- The camera id is the analysis session id when no separate camera is set.

## 2026-12-09 — Stage 2: complete CCTV zone system

**Added**

- `src/zones/model.py`: eight zone types including `custom`; camera id;
  allowed classes and roles; access rule (`none`, `class`, `role`); per-zone
  dwell and alert cooldown; entry/exit alert rules; created/updated timestamps;
  rectangle and polygon geometry; explicit access verdicts.
- `src/zones/store.py`: created timestamp column with safe `ALTER TABLE`,
  preserved on update; camera filter; restart-safe reads.
- `src/zones/events.py`: overlapping zones are independent; per-zone alert
  cooldown; entry/exit alert flags; access verdict on every event.
- `src/anomaly/rules.py`: `zone_access_violation`, `zone_unusual_movement`,
  per-zone rule cooldown.
- `src/ui/visualization.py`: `draw_zone_models` paints database zones,
  including polygons.
- `src/profiles/catalog.py`: banking, college campus and restricted-area
  example zones from the brief.
- Console zone form: camera, cooldown, access rule and roles.

**Tests**

- `tests/test_zones_evidence.py`: 34 tests, including custom zones, overlapping
  zones, cooldown, camera filtering, timestamps, profile examples, overlay,
  access rules, polygon/rectangle entry, exit, per-zone dwell thresholds and
  invalid geometry.
- `src/api/main.py`: a browser deep link to a console page (`/zones`,
  `/anomalies`, `/scene`, ...) gets the SPA shell; API clients still get JSON.
  This fixes the page-name collision with the legacy API aliases.
- Backend: 348 passed. Frontend: 205 passed / 28 files. Typecheck and build pass.

**Limits**

- Role access has no role source, so it reports `role_not_verified`.
- Zone events tolerate up to 8 missed frames; a longer detection gap becomes an
  exit.

## 2026-12-09 — Stages B–G: zones, movement, evidence, profiles, security

**Added**

- Zone lifecycle events, per-zone rules, durable zones, zone API and `/zones`
  page.
- Sudden stop, repeated passage, circular motion, proximity, appearance
  tie-breaker, disappearance reasons, episode ids.
- Structured evidence (`src/analysis/evidence.py`), persisted evidence and
  per-event review (`confirm`, `false_positive`, `needs_review`).
- Profile application to new zone defaults.
- Optional API token, audit log, retention window, per-session deletion.
- RTSP URL validation and probe.

**Tests**

- `tests/test_zones_evidence.py`; frontend `ZonesPage.test.tsx` and
  `AnomalyDetailPanel.test.tsx`.

**Limits**

- No labelled real CCTV footage, so no accuracy figure is claimed.
- RTSP is not an analysis job source.
- Live dropped-frame accounting is not implemented.

## 2026-12-09 — Part 0: project identity and scope

**Added**

- `src/profiles/identity.py` and `catalog.py`: official name, domain, 10-step
  analytical chain with honest states, and the four surveillance profiles.
- `GET /project`, `/project/profiles`, `/project/profiles/{id}`.
- `docs/PROJECT_SCOPE.md`, README identity and profile table.

**Tests**

- `tests/test_api_project.py` (12 tests).

## 2026-12-09 — Part 1: verified repository state

**Added**

- `docs/REPOSITORY_STATE.md`: findings A–K re-audited with file evidence and
  measured test results.
- Fixed the README "React 18" drift (actual React 19) and raised the frontend
  async-assertion timeout for loaded CI.

**Tests**

- Backend 314 at that point; frontend 201.
