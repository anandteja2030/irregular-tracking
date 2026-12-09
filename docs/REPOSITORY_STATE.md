# NEURAL COMMAND — Verified Repository State (Part 1)

Re-audit date: **2026-12-09**. This document replaces no earlier audit; it
records what the repository actually contains now, so the later stages start
from measured facts. Every result below was produced by a command in this
checkout, not copied from the earlier report.

## 1. Measured checks

| Check | Command | Result |
| --- | --- | --- |
| Backend suite | `.venv/bin/python -m pytest tests -q` | **314 passed**, exit 0 (185.9 s) |
| Frontend suite | `cd frontend && npx vitest run` | **201 passed / 26 files**, exit 0 |
| Frontend types | `npm run typecheck` | exit 0 |
| Frontend build | `npm run build` | exit 0, bundle written |
| CLI sample | `.venv/bin/python -m scripts.run_pipeline samples/anomaly_clip.mp4` | exit 0, `frames=420 total_tracks=4` |
| Live API | `GET /health`, `/api/v1/project`, `/api/v1/project/profiles/banking` | 200, 200, 200 |

The earlier baseline (302 backend / 209 frontend) was measured before Part 0
and before the settings page was reduced to the vault card. The difference is
understood, not hidden:

- backend **+12**: `tests/test_api_project.py` (identity, scope, chain and the
  four profiles);
- frontend **−8**: `SettingsPage.test.tsx` now covers the single vault card and
  the read-only architecture section (4 tests) instead of the removed settings
  form tests.

These are test-suite results. They are **not** detection-accuracy results.

## 2. Stack as verified in the tree

| Layer | Version / implementation | Evidence |
| --- | --- | --- |
| Console | React **19.2**, TypeScript 5.9, Vite 7.2, Vitest 3.2 | `frontend/package.json` |
| API | FastAPI + Uvicorn, versioned `+/api/v1` mirror | `src/api/main.py` |
| Detection | YOLOv4-tiny (OpenCV DNN) + HSV colour/contour fallback | `src/video/object_detector.py`, `src/video/detection.py` |
| Tracking | Kalman filter + Hungarian assignment | `src/tracking/` |
| Scoring | Rules, Isolation Forest, scene-relative, weighted fusion | `src/anomaly/` |
| Persistence | SQLite, schema version **3**, six tables + labels | `src/analysis/logger.py` |

## 3. Findings A–K, re-audited

| # | Finding | Verified state | Evidence | Closes in |
| --- | --- | --- | --- | --- |
| A | Position-only association; no appearance model or re-identification | **Confirmed.** Cost = centroid distance − 20 × IoU; a colour name is carried for display, but no appearance descriptor is compared. | `src/tracking/track_manager.py::_cost_matrix` | Stage C |
| B | Disappearance causes not distinguished | **Confirmed.** A track has `misses` and is archived after `max_age`. No `left_view` / `occluded` / `detector_miss` reason exists. | `src/tracking/track_manager.py::update` (aging block) | Stage C |
| C | No sudden stop, repeated passage, circular motion or object proximity; no reliable zone entry/exit events | **Confirmed.** The rule engine has six rules; zone state only accumulates dwell and resets on exit. | `src/anomaly/rules.py::evaluate`, `src/pipeline.py::_zone_state` | Stage C (movement), Stage B (zone events) |
| D | Rectangles only, one global dwell threshold, no per-zone restriction config, no polygons | **Confirmed.** `ZoneItemModel` is `x1,y1,x2,y2` with one `ZoneConfig.dwell_seconds`; at most 8 zones. | `src/api/schemas.py`, `config/config.py::ZoneConfig` | Stage B |
| E | Duplicate alerts, no episodes, free-text reasons, no camera, baseline, severity or recommended action | **Confirmed.** Every elevated observation is one event row. `why` is a sentence. Rule evidence is retained in memory only; no persisted structured evidence, camera or recommended-action field. | `src/anomaly/fusion.py`, `src/pipeline.py`, `src/api/analytics.py` | Stage D (structure), Stage C (episodes) |
| F | No first-class banking / college / restricted-area profiles | **Partly closed.** Part 0 added four validated profile presets and a read-only API. They are not yet applied to a scene. | `src/profiles/catalog.py`, `src/api/routes/project.py` | Stage E |
| G | No RTSP / IP-camera ingest | **Confirmed.** Only browser `getUserMedia` frames reach `POST /live/sessions/{id}/frames`; no RTSP code path exists. | `src/api/routes/live.py`, `src/api/live.py` | Stage G |
| H | No dropped-frame accounting or latency measurement; reconnect not handled | **Confirmed.** One frame is in flight at a time; the measured arrival rate (`fps`) is reported, but there is no drop or latency counter and no backend reconnect state. | `src/api/live.py` (snapshot/ingest) | Stage G |
| I | Evaluation framework exists; no labelled CCTV footage, so no real accuracy result | **Confirmed.** Metrics and the benchmark runner are implemented. No labelled clip ships; `ground_truth` is empty until labels are written. | `src/evaluation/`, `README.md` | Stage F |
| J | No authentication, no audit log, retention not configurable | **Confirmed.** Every route is open; only request-body limits and CORS are applied. Uploads expire after 24 h; sessions and observations have no retention control. | `src/api/main.py`, `src/api/middleware.py`, `src/api/settings.py` | Stage G |
| K | README claimed labels could not be written | **Closed.** README now documents `POST` / `DELETE /sessions/{id}/labels` and the detector class limits. | `README.md` | done |

## 4. Corrections made during this re-audit

1. **README stack line.** It said "React 18". `frontend/package.json` pins
   React 19.2, and the rest of the repository already says React 19. Corrected.
2. **Frontend test setup.** The full suite failed twice in
   `AnomalyCenterPage.test.tsx` once under parallel CPU load, then passed on a
   clean run. The cause was the default 1 s async-assertion timeout, not a
   product defect. `frontend/src/test/setup.ts` now sets
   `asyncUtilTimeout: 5000`; no assertion changed.
3. **Baseline counts.** Recorded above with the cause of each difference. The
   older 302 / 209 figures stay valid only as the pre-Part-0 history.

## 5. What this state does not support claiming

- No detection accuracy, mAP, precision, recall, F1 or false-positive rate on
  real footage, because no labelled real footage is shipped.
- No "all objects detected" or "all movement detected" statement. The detector
  names only its allow-listed COCO classes; colour detections carry no class.
- No identity, face, weapon, threat or intent claim.
- No real-world speed or distance without a homography. Values stay in pixels
  and pixels per second.

## 6. After stages B–G (2026-12-09)

The open findings above were then worked in order. The implementation record is
[`docs/STAGES_B_G.md`](STAGES_B_G.md); the short version:

| Finding | State now |
| --- | --- |
| A appearance association | bounded tie-breaker added (HSV histogram), no deep ReID |
| B disappearance causes | `left_view` / `detector_miss` / `occluded` stored per track |
| C movement and zone events | sudden stop, repeated passage, circular motion, proximity; typed zone entry/exit/dwell/repeat |
| D zones | v2 model with polygons, per-zone dwell/severity/classes; CRUD API and console page |
| E alerts and evidence | episode ids, structured evidence persisted, camera/expected/severity/action, three review statuses |
| F profiles | apply sets active profile and fills new zone defaults; no geometry auto-draw |
| I evaluation | **blocked**: no labelled real CCTV footage; no accuracy number claimed |
| G RTSP | probe endpoint implemented; RTSP is not yet an analysis job source |
| H live accounting | not added in this pass |
| J security | optional token gate, audit log, configurable retention, per-session deletion |

Current checks after that work: **336 backend tests**, **205 frontend tests /
28 files**, typecheck and build clean.

## 7. Re-run the checks

```bash
.venv/bin/python -m pytest tests -q
.venv/bin/python -m scripts.run_pipeline samples/anomaly_clip.mp4

cd frontend
npm run typecheck
npx vitest run
npm run build
```

The stage order that closes the open findings is in
`docs/PROJECT_AUDIT_AND_IMPLEMENTATION_PLAN.md` §12: B (zones), C (movement and
episodes), D (evidence), E (profile application), F (evaluation), G (security
and live ingest).
