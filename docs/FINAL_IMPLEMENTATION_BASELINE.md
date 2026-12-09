# NEURAL COMMAND — Final Implementation Baseline

Date: **2026-12-09**. This is the Stage 1 baseline before the Stage 2 zone work.
It records what exists, what was measured and what is still missing. Every
number comes from a command in this checkout.

## 1. Repository and Git state

| Item | Value |
| --- | --- |
| Working branch | `feat/phase-14-2-durable-session-intelligence` |
| Last commit before this work | `3b7a465 Fit the Render free instance: cap uploads and frames at 512 MB` |
| Uncommitted work | Preserved. Source, tests and docs were committed after this report; `deliverables/`, `ppt/` and the `.pptx` stayed untracked and untouched. |
| Commit rule | No push, no reset, no history rewrite. |

## 2. Stage A.1 changes — present

- `config/config.py`: `DetectorConfig.classes` defaults to the 12-class
  surveillance allow-list (person, backpack, handbag, suitcase, umbrella,
  chair, bench, car, truck, bus, motorcycle, bicycle). An empty tuple still
  means "all 80 COCO classes".
- `src/api/routes/system.py`: `GET /system` reports the model name, the real
  load result (`available`, `unavailable_reason`), the effective class list and
  the detector thresholds.
- `README.md`: the ground-truth label endpoints are documented, the detector
  class limit is stated, and the colour engine is described as class-free.
- `tests/test_api_phase1.py`: asserts the model name, the allow-list, the
  absence of a non-surveillance class and a genuine model load.

## 3. Measured test baseline

| Check | Command | Result |
| --- | --- | --- |
| Backend | `.venv/bin/python -m pytest tests -q` | **345 passed**, exit 0 |
| Frontend | `cd frontend && npx vitest run` | **205 passed / 28 files**, exit 0 |
| Frontend types | `npm run typecheck` | exit 0 |
| Frontend build | `npm run build` | exit 0 |

These are test results, not detection-accuracy results. No labelled real CCTV
footage ships with the repository.

## 4. Architecture as it exists

```
video / webcam / RTSP probe
  -> OpenCV decode and resize (config.video)
  -> HSV colour + contour detector        src/video/detection.py
  -> YOLOv4-tiny COCO detector (DNN/CPU)  src/video/object_detector.py
  -> Kalman + Hungarian tracker           src/tracking/
  -> movement features + calibration       src/analysis/features.py, calibration.py
  -> rule engine + Isolation Forest        src/anomaly/
  -> fusion + explanation                  src/anomaly/fusion.py
  -> typed zones + lifecycle events        src/zones/
  -> structured evidence + episodes        src/analysis/evidence.py, episodes.py
  -> SQLite persistence + API              src/analysis/logger.py, src/api/
  -> React console                         frontend/
```

## 5. Database and migrations

SQLite `data/app_data.db`, schema version **4** (`src/analysis/logger.py`).

| Table | Contents |
| --- | --- |
| `track_events` | one row per observation, plus camera, class, zone, severity, category, episode id |
| `track_summaries` | one row per track, plus class and end reason |
| `run_stats` | session metadata and measured wall time |
| `ground_truth` | per-observation Normal/Anomaly labels |
| `track_points` | persisted centroids |
| `calibration_snapshots` | versioned scene baseline |
| `zones` | typed zone payload, created/updated timestamps |
| `zone_events` | entry, exit, dwell and repeat events |
| `anomaly_evidence` | structured evidence per elevated event |
| `anomaly_reviews` | operator review status |
| `audit_log` | mutating requests |
| `app_meta` | active profile and small settings |

Migrations are idempotent: `CREATE TABLE IF NOT EXISTS`, `ALTER TABLE` only
when a column is absent, and `PRAGMA user_version`. Existing rows are never
rewritten by an upgrade.

## 6. Model files and loading

- Files: `models/yolov4-tiny.weights`, `models/yolov4-tiny.cfg`,
  `models/coco.names`.
- Loader: `YoloObjectDetector` in `src/video/object_detector.py`, through
  `cv2.dnn.readNetFromDarknet`, CPU backend.
- Failure is non-fatal: missing files leave `available = False` and the run
  falls back to the colour/contour engine.
- One shared instance per process (`get_object_detector()`), so weights load
  once.
- The detector names only its 12 allow-listed COCO classes. It does not report
  faces, identity, weapons or intent.

## 7. API contracts (versioned `/api/v1`, legacy mirror where applicable)

- system: `GET /health`, `GET /system`
- config: `GET/PUT /config`, `POST /config/reset`
- project: `GET /project`, `GET /project/profiles`,
  `GET /project/profiles/active`, `GET /project/profiles/{id}`,
  `POST /project/profiles/{id}/apply`
- sources: `GET /sources`, `GET /sources/rtsp?url=`
- videos/jobs: `POST /videos/upload`, `POST/GET /jobs`, `GET /jobs/{id}`,
  `POST /jobs/{id}/cancel`, WebSocket `/jobs/{id}/ws`
- live: `POST/GET /live/sessions`, `GET /live/sessions/{id}`,
  `POST /live/sessions/{id}/frames|stop|cancel`
- sessions: `GET /sessions`, `GET /sessions/{id}`, `/summary`, `/scene`,
  `/media`, `/evaluation`, `/frames/{n}`, `/export/csv`, `/report`,
  `/labels`, `/object-evidence`
- tracks: `/sessions/{id}/tracks`, `/{track_id}`, `/observations`,
  `/trajectory`, `/frames`
- anomalies: `/sessions/{id}/anomalies`, `/{event_id}`,
  `/{event_id}/review`
- zones: `GET/POST /zones`, `PUT/DELETE /zones/{id}`,
  `GET /sessions/{id}/zone-events`
- admin: `POST /admin/reset`, `GET /admin/audit`,
  `DELETE /admin/sessions/{id}`

Responses use the existing envelope: success payloads are JSON objects and
errors are `{"error": {"code", "message", "detail"?}}`.

## 8. Frontend routes

`/` Command Overview, `/video-studio`, `/tracks`, `/anomalies`, `/scene`,
`/zones`, `/evaluation`, `/settings`. The console is React 19 + TypeScript +
Vite, and every page reads the API above.

## 9. Remaining gaps

1. **No labelled real CCTV footage.** No accuracy, mAP, precision, recall, F1
   or false-positive rate is claimed. The evaluation framework is ready.
2. **RTSP is a probe only.** No RTSP URL is admitted as a job source yet.
3. **Live capture** has no backend dropped-frame or latency counter.
4. **Per-camera calibration reuse** does not exist; calibration is per run.
5. **Role-based zone access** has no role source, so a role rule reports
   `role_not_verified`, never a violation.
6. **Evidence is not exported in CSV**; it is available through the API and
   console.
7. **Zone events depend on tracked presence.** A missed detection can delay an
   entry or exit by up to the 8-frame tolerance.

## 10. Deployment blockers

- The Render free instance has a 512 MB memory limit; upload and frame caps are
  set for that limit, not for high-throughput production.
- SQLite is single-writer. One API worker is the safe deployment; horizontal
  scaling needs a shared database.
- Authentication is an optional single token. There are no users, roles or SSO.
- No labelled accuracy result exists, so a production accuracy claim is not
  possible.
- A real RTSP camera and a real CCTV clip were not available in this
  environment. Their paths are implemented and unit-tested, but not verified
  against live hardware.

## 11. What was not changed in Stage 1

The detection pipeline, tracker, scoring rules and existing API contracts were
not rewritten. Stage 1 added this report only; the Stage 2 zone work follows in
`docs/STAGES_B_G.md` and the changelog.
