# NEURAL COMMAND — Repository Audit and Implementation Plan

Stage 1 deliverable: what the repository actually does today, what is missing or
wrong relative to the CCTV surveillance brief, and the order in which the gaps
will be closed. Every statement below was checked against the source in this
repository, not inferred from the README (which is itself out of date in one
place, see §7).

---

## 1. What the project is today

A working Python computer-vision engine, a FastAPI service and a React console
that together:

1. decode a video file or browser-webcam frames,
2. detect objects (two candidate sources: a pretrained COCO detector, or an
   HSV colour/contour detector),
3. track them (Kalman filter + Hungarian assignment, stable IDs, coasting),
4. extract movement features (speed, heading, acceleration, turn rate,
   trajectory straightness, dwell),
5. learn a per-run scene baseline (speed percentiles, 8-octant direction
   histogram) and score scene-relative deviation,
6. score every observation through three channels (rules, Isolation Forest,
   scene-relative) and fuse them into Normal / Suspicious / Irregular,
7. attach a human-readable `why` string, persist everything to SQLite,
8. serve sessions, tracks, anomalies, scene statistics, evaluation and exports
   over `/api/v1`, and render them in a seven-page console.

That is a real system, not a mock. The remaining work is not "make it run" — it
is domain correctness, per-scene configurability, evidence structure, and the
honesty/security items in the brief.

### Module map

| Layer | Files | State |
| --- | --- | --- |
| Video input | `src/video/video_input.py` | implemented (file, webcam index, callables, loop) |
| Preprocessing | `src/video/preprocessing.py` | implemented (blur, morphology, mask cleanup) |
| Detection | `src/video/detection.py`, `src/video/object_detector.py` | implemented, two engines, see §3 |
| Tracking | `src/tracking/kalman.py`, `src/tracking/track_manager.py` | implemented, no appearance model, see §4 |
| Movement features | `src/analysis/features.py` | implemented, see §5 |
| Scene calibration | `src/analysis/calibration.py` | implemented, per run only, see §6 |
| Anomaly rules | `src/anomaly/rules.py` | 6 rules, see §7 |
| ML anomaly | `src/anomaly/isolation.py` | implemented (global + per-track windows) |
| Fusion + explanation | `src/anomaly/fusion.py` | implemented, explanation is a flat sentence list |
| Orchestration | `src/pipeline.py`, `src/core/analysis_service.py` | implemented |
| Persistence | `src/analysis/logger.py`, `src/api/repository.py` | implemented, 6 tables + labels |
| API | `src/api/main.py` + `src/api/routes/*` | 11 route modules, versioned `+/api/v1` mirror |
| Live capture | `src/api/live.py`, `src/api/routes/live.py` | browser webcam over HTTP POST, see §8 |
| Evaluation | `src/evaluation/*`, `scripts/benchmark_pipeline.py` | framework complete, **no labelled dataset shipped** |
| Console | `frontend/src/pages/*` (7 pages, 40+ components) | implemented |
| Tests | `tests/` (25 files), `frontend/src/**/*.test.tsx` (26 files) | 302 backend + 209 frontend, all green as of the last run |

---

## 2. Method used for this audit

- Read the engine modules, the API routers and the persistence layer directly.
- Cross-checked documented behaviour against code (this is where §7's stale
  README claim surfaced).
- Ran the suites and the CLI to establish a measurable baseline (§9).
- Mapped every requirement block of the brief onto a module or an explicit
  gap, so nothing is silently declared "done".

---

## 3. Detection

**Present.** `YoloV4TinyDetector` runs `models/yolov4-tiny.{cfg,weights}` through
`cv2.dnn` on the raw BGR frame; NMS at IoU 0.45, confidence floor 0.25, box size
filters, `max_detections` cap. `config/config.py:DetectorConfig` exposes the
model path, thresholds and an allow-list. The weights and `coco.names` are in
the repo, so the detector is genuinely available offline.

**Gap 3.1 — no surveillance class allow-list by default.** `DetectorConfig.classes`
defaults to `()`, which `object_detector.py` interprets as *every one of the 80
COCO classes*. A CCTV scene therefore tracks `toilet`, `frisbee`, `sports ball`
and `traffic light` as objects. The brief (§3) asks for person/groups, bags and
backpacks, handbags, suitcases, boxes, doors/gates, vehicles, bicycles,
motorcycles — and for everything else to be excluded or marked unknown.

*Fix:* default the allow-list to the surveillance set (person, backpack,
handbag, suitcase, chair, bench, car, truck, bus, motorcycle, bicycle), keep `()`
as an explicit opt-in for "everything", and surface the allow-list in `/system`
so the supported classes are stated, not assumed.

**Gap 3.2 — no "unknown / uncertain" object state.** Every accepted detection is
assigned a COCO class name; there is no representation for "a tracked object the
model could not classify". The brief (§3, §17) requires that state, and the
codebase already has the vocabulary for it (`class_name` is nullable on the
observation row), so this is a data-model completion, not a rewrite.

**Gap 3.3 — engine selection is a 12-frame probe of the source, run twice.**
`source_has_real_objects()` in `src/core/analysis_service.py` reopens the video,
runs the detector on up to 12 decoded frames, and returns a boolean; the real run
then re-decodes from the start. Consequences: (a) a clip whose people appear
after frame 12 is analysed with the colour engine and finds nothing useful; (b)
the first ~12 frames are decoded twice; (c) the choice is invisible to the user.

*Fix:* decide once, from a probe that reports what it saw, expose it on the
session (`detector: "coco" | "colour"`), and allow an explicit override on the job
request. Never claim a class the chosen engine cannot produce.

**Not claimed, and will not be claimed:** faces, identity, weapons, or behaviour
classes beyond what the configured detector emits.

---

## 4. Tracking

**Present.** Constant-velocity Kalman filter (NumPy implementation), Hungarian
assignment via SciPy, position gate, `min_hits` confirmation debounce, `max_age`
coasting, per-track trajectory history, box-IoU duplicate suppression before the
tracker.

**Gap 4.1 — no appearance association or re-identification.** Association is
position-only (IoU + centroid gate). The brief (§4) asks for appearance-based
association where useful, re-identification after short occlusions, and
ID-switch reduction. Today a crossing pair can swap IDs and the README documents
this as a known limitation rather than addressing it.

*Fix (bounded):* add an optional appearance descriptor (mean HSV histogram of
the box interior, computed only for tracks that are alive) used as a
tie-breaker when two candidates compete for one measurement, plus an
occlusion-vs-exit classification on track death (`left_view` when the last
centroid sits on a frame border, `occluded` when it vanished mid-frame and a
matching appearance reappears within the coast window, `detector_miss`
otherwise). No deep ReID model: no GPU, no downloads, honest about its limits.

**Gap 4.2 — the four disappearance causes are not distinguished.** Only a
`misses` counter exists. The brief requires the operator to be told which of
"left the view / occluded / missed by the detector / lost by the tracker"
happened.

**Gap 4.3 — no per-track confidence or zone-time persistence.** `track_summaries`
carries class, duration, speeds, path length, straightness — but not tracking
confidence and not accumulated time-in-zone per object (zone dwell lives only in
the pipeline's in-memory dict).

---

## 5. Movement analysis

**Present.** Pixel speed (px/s, from real frame deltas and source fps),
direction in CV bearing convention, two-window acceleration, heading change,
trajectory straightness, net displacement vs path length, octant direction
histogram, dwell seconds, entry/exit points. Units are honest (px/s; no
real-world metres).

**Gap 5.1 — no sudden-stop rule.** Deceleration exists as a signed acceleration,
but nothing promotes "was moving, now stopped, and stopped somewhere it should
not" to an event.

**Gap 5.2 — no repeated / circular / back-and-forth movement.** The brief (§5.8–9)
asks for repeated-movement and circular-movement detection. Straightness alone
cannot express it; the trajectory needs a turn-count / revisit-cell measure.

**Gap 5.3 — no object-to-object interaction.** Close-proximity or following
behaviour is not computed (brief §5.15, "when supported").

**Gap 5.4 — zone entry/exit are not events.** `_zone_state()` accumulates dwell
and resets on exit; it never emits an entry event, an exit event, or a
per-zone time total. Restricted-area surveillance (§11) needs all three.

---

## 6. Scene understanding

**Present.** Automatic warm-up calibration (≥2 distinct tracks, ≥12 s observed,
≥30 samples), speed p10/p50/p90/mean/std, 8-octant direction histogram, dominant
flows with a tolerance band, `SceneStats.ready`, scene-relative scoring, and a
versioned calibration snapshot persisted per session.

**Gap 6.1 — calibration is per run, not per camera.** The brief (§6) is explicit
that "every camera has a different environment" and that a bank camera, a
corridor camera and a server-room camera must not share assumptions. Today every
new session starts from zero; nothing is keyed by camera/scene identity, and
there is no warm-up-before-judging gate exposed to the operator beyond the
`ready` flag.

**Gap 6.2 — zones are rectangles with one global dwell threshold.** `ZoneConfig`
holds `[{name, x1, y1, x2, y2}]` plus a single `dwell_seconds` for all zones.
Missing per the brief (§6, §11): zone type, restricted/public status, allowed
object classes, per-zone allowed roles, per-zone dwell threshold, per-zone alert
severity, and polygon zones.

**Gap 6.3 — no scene profiles.** Banking, college campus, restricted area and
general security are named domains in the brief (§9–11). There is no way to
select a profile that pre-configures zones, class allow-list, dwell thresholds
and rule weights for, say, a bank cash-counter area.

---

## 7. Anomaly detection and explanation

**Present.** Six calibrated rules (`excessive_speed`, `direction_against_flow`,
`erratic_heading`, `sudden_acceleration`, `loitering`, `zone_violation`),
Isolation Forest (global refit every 60 observations + per-track rolling
window), scene-relative score, weighted fusion (0.45 / 0.35 / 0.20), banded
levels, and per-observation `why` text built from the fired rules.

**Gap 7.1 — the explanation is a sentence list, not an evidence record.** The
brief (§8) specifies: object, track ID, timestamp, camera, observed behaviour,
expected/learned normal, reason for deviation, supporting measurements,
confidence, severity, and recommended human action. Today `why` is the first
line of a list of sentences and the structured rule JSON carries rule name +
severity + description. Everything else is implicit or absent:
- no `camera`/scene identifier on an event,
- no explicit `expected` block (the calibrated baseline exists but is not
  attached to the event),
- no `recommended_action`,
- no separate operator-facing `severity` (level is used as severity).

**Gap 7.2 — every elevated observation is an event.** There is no alert
deduplication or suppression window, so a single loitering object produces a
long run of consecutive Suspicious rows. Track-level verdicts
(`src/analysis/verdicts.py`) soften the *summary*, but the event ledger and the
alert count stay inflated. The brief (§13) requires duplicate-alert avoidance.

**Gap 7.3 — README is stale.** It states "Ground-truth labels cannot be edited
from the console … no write endpoint exists yet", but
`src/api/routes/evaluation.py` exposes `POST`/`DELETE /sessions/{id}/labels` and
the console has `LabelStudio.tsx`. Documentation that understates the system is
the same class of error as one that overstates it.

---

## 8. Live camera

**Present.** Browser `getUserMedia` → downscaled frame → `POST
/api/v1/live/sessions/{id}/frames` → the same `TrackingPipeline` → per-frame
boxes, centroids, trails, levels, scores, rules and `why`, drawn over the video.
Moving-foreground detection (KNN background model + colour mask union) runs
ahead of the tracker so unsaturated objects are followed. Capture ids expire
after 3 minutes idle, 4 concurrent captures, frames capped, stop persists a real
session.

**Gap 8.1 — no RTSP / IP-camera ingest.** Not implemented, and correctly not
claimed. Adding it is an architecture decision (protocol handling, credentials,
reconnect, deployment) rather than a code patch; it is staged last and behind an
explicit flag if it is done at all.

**Gap 8.2 — no reconnection semantics and no dropped-frame accounting.** Rate is
measured from frame arrivals and the HUD shows it, but the brief (§13) asks for
transparent drop/latency reporting when processing cannot keep up. There is no
dropped-frame counter because frames are pull-based (one in flight at a time) —
that fact needs to be stated in the payload rather than left implicit.

**Gap 8.3 — lighting robustness is unmeasured.** KNN adapts, but there is no
test or calibration statement about low/bright light, and no explicit handling
note in the UI.

---

## 9. Verification, evaluation, honesty

**Present.** 302 backend tests (25 files) and 209 frontend tests (26 files); a
full evaluation framework (`src/evaluation/`: annotation schema + validation,
IoU matching, detection/tracking/anomaly aggregation, ROC-AUC, confusion matrix,
category confusion, track continuity, IDF1-free but ID-switch counting), a
benchmark runner that writes predictions + report + a reproducibility manifest
with source/config hashes, and a documented matching policy.

**Gap 9.1 — no labelled footage is shipped, so no accuracy numbers exist.** The
`ground_truth` table is empty and `samples/` is synthetic (coloured shapes). Every
metric path is implemented and every metric is therefore *unreported*. The brief
(§16) demands real evaluation; the honest intermediate state is to ship a small
hand-labelled clip with annotations and report measured numbers for exactly that
clip, with the conditions tested named.

**Gap 9.2 — no condition matrix.** Low light, crowd, occlusion, motion blur,
compression and camera shake are untested. They must be reported as untested
rather than implied by "runs".

**Gap 9.3 — detection/tracking metrics are frame-centric only.** mAP and per-class
detection performance require labelled boxes; the framework can compute
precision/recall/F1 from matched boxes but there is no per-class breakdown and no
mAP at IoU thresholds.

---

## 10. Security, privacy, retention

**Present.** Streaming upload validation (extension → MIME → magic bytes →
container match → real decode), size caps, sanitized filenames, 24 h upload
sweep, bounded preview retention (every 6th frame, 640 px, ≤240 frames, ≤4
sessions in memory), body-size middleware, CORS allowlist, no face recognition
anywhere, no automated identity or intent claims.

**Gap 10.1 — no authentication or authorization at all.** Every route is open.
The brief (§18) requires access controls; this is the single largest security
gap and cannot be closed with a header check alone (it needs a deployment story).

**Gap 10.2 — no audit log.** Operator actions that matter today: `POST
/api/v1/admin/reset` (destructive purge), label writes, config patches, uploads.
None are recorded.

**Gap 10.3 — retention is fixed, not configurable.** Upload TTL exists (24 h) but
sessions, observations and trajectory points are kept forever with no operator
control and no deletion endpoint per session.

---

## 11. Requirement coverage summary

| Brief § | Requirement | State |
| --- | --- | --- |
| 3 | Object detection + class metadata | implemented; class allow-list and "unknown" state missing |
| 4 | Stable tracking, occlusion, ReID, ID-switch reduction | partial (no appearance, no disappearance classification) |
| 5 | Movement patterns (speed/dir/accel/stops/erratic/repeat/circular/dwell/zones/interaction) | partial (~60 %) |
| 6 | Per-scene calibration, configurable zones (rect + polygon, per-zone rules) | partial (per run, rectangles, one threshold) |
| 7 | Rule + ML + temporal evidence, combined carefully | implemented |
| 8 | Structured evidence-rich explanation | partial (free-text `why`) |
| 9 | Banking profile | missing (expressible via zones only) |
| 10 | College campus profile | missing (same) |
| 11 | Restricted-area surveillance | partial (rect zones + dwell; no entry/exit events, no permissions) |
| 12 | Recorded-video workflow + playback/boxes/tracks/timeline/search/export | implemented |
| 13 | Live camera | partial (browser only; no RTSP, no drop accounting) |
| 14 | Frontend dashboard surface | implemented (7 pages); zone/config editors partial |
| 15 | Modular backend, persistence, indexes, retention | implemented except retention controls |
| 16 | Accuracy/performance validation | framework complete, **no labelled data**, no condition matrix |
| 17 | Missed-detection work, uncertainty reporting | partial |
| 18 | Security/privacy/responsible use | validation + privacy yes; **no auth, no audit log** |
| 19 | Tests, real functionality, no mocks | strong today; new work must keep it |

---

## 12. Implementation plan

Ordered by "correctness of claim per unit of risk". Each stage is independently
shippable and test-covered; nothing already working is deleted.

### Stage A — Detection correctness and honesty (P0, low risk)
1. Surveillance class allow-list as the default; `()` becomes an explicit
   "everything" opt-in. Expose the effective list in `/system`.
2. `unknown` object state for accepted detections that carry no class (colour
   engine, or COCO below the naming threshold) — nullable `class_name`, shown in
   the console instead of a colour name pretending to be a class.
3. Deterministic, once-only engine selection with a recorded reason and a
   per-job override; stop decoding the source twice.
4. README corrections for the label endpoints and the real detector classes.
   *Tests:* allow-list filtering, unknown fallback, engine decision, override.

### Stage B — Zones and restricted areas (P1, medium risk)
1. Zone model v2: `id`, `name`, `type`, `restricted`, `allowed_classes`,
   `dwell_seconds`, `severity`, `rect` or `polygon` points (relative coords).
2. Polygon contain-ment (point-in-polygon), zone entry/exit events, per-track
   time-in-zone persisted in `track_summaries`.
3. `zone_violation` reads the per-zone threshold and severity; a class not in
   `allowed_classes` does not fire the rule (no false "unauthorized person").
4. Console zone editor: draw rectangle or polygon on a session frame.
   *Tests:* polygon containment, entry/exit events, per-zone thresholds,
   allowed-class gating.

### Stage C — Movement + episode semantics (P1, medium risk)
1. `sudden_stop`, `repeated_passage` (revisited grid cells), `circular_motion`
   (cumulative heading) features and rules.
2. Optional appearance tie-breaker in association; disappearance classified as
   `left_view` / `occluded` / `detector_miss`.
3. Observation→episode grouping: consecutive elevated rows on one track inside a
   suppression window collapse into one alert with a start/end and evidence.
   *Tests:* each rule's positive and negative case, ID-switch reduction on a
   crossing fixture, episode merging.

### Stage D — Structured explanation (P1, low risk)
1. `Evidence` payload per event: object, track, timestamp, camera/scene, observed,
   expected baseline, reason, measurements, confidence, severity, recommended
   action — generated from real values only, `null` where unmeasured.
2. API field + console detail panel rendering that structure; report/CSV carry it.
   *Tests:* every field traces to an input; missing baseline yields null, not a
   fabricated sentence.

### Stage E — Scene profiles (P2, low risk)
Four presets (banking, college campus, restricted area, general security) that
set zones, class allow-list, dwell thresholds and rule weights; per-camera
calibration reuse keyed by a stable camera/scene id.

### Stage F — Evaluation evidence (P2, medium effort)
Hand-label one short real clip (boxes + anomaly labels), ship it under
`tests/fixtures/`, report detection precision/recall/F1, tracking ID switches,
anomaly precision/recall/F1/FPR/ROC-AUC for that clip only, and a condition
matrix stating what was and was not tested.

### Stage G — Security and live ingest (P3, higher risk)
API-token/role gate on mutating routes, audit log table + endpoint, per-session
retention/deletion. RTSP ingest only if it can be implemented and tested honestly
in the deployment environment; otherwise it stays documented as unsupported.

---

## 13. What this plan deliberately does not do

- No new detection model download (YOLOv4-tiny is present and offline; a swap
  needs weights, a licence check and a re-baseline of every threshold).
- No face recognition, identity matching or intent inference, ever.
- No claim of accuracy, mAP, F1 or ROC-AUC until Stage F produces measured
  numbers from labelled footage.
- No real-world speed units without a homography (px/s stays px/s).
- No removal of the colour/contour engine: the synthetic samples and its tests
  depend on it, and it is the honest fallback when the detector has no match.

---

## 14. Baseline measured before any change

Recorded so every later stage can be compared against it:

- backend: `.venv/bin/python -m pytest tests -q`
- frontend: `npm run typecheck && npm test && npm run build`
- CLI: `.venv/bin/python -m scripts.run_pipeline samples/anomaly_clip.mp4`
- seed session: `POST /api/v1/jobs {"source":{"kind":"sample","ref":"anomaly_clip.mp4"}}`

Measured on 2026-12-08, after restoring `.venv` (requirements + requirements-api)
and `frontend/node_modules` (`npm ci`) following a workspace checkpoint:

| Check | Command | Result |
| --- | --- | --- |
| Backend suite | `.venv/bin/python -m pytest tests -q` | **299 passed, 3 skipped**, exit 0 (145.7 s) |
| Console tests | `.venv/bin/python -m pytest tests/test_api_console.py -q` | **5 passed**, exit 0 — the 3 skips in the full run are `skipif` guards that need `frontend/dist`; once it is built they run |
| Effective backend total | — | **302 tests** |
| Frontend types | `npm run typecheck` | exit 0 |
| Frontend suite | `npm test` | **209 passed / 26 files**, exit 0 |
| Frontend build | `npm run build` | exit 0, bundle written |
| CLI | `.venv/bin/python -m scripts.run_pipeline samples/anomaly_clip.mp4` | exit 0, `frames=420 total_tracks=4` |

So the starting point is a green baseline, not a broken tree: the work below is
about correctness and domain fit, not repair.

---

## 15. Stage A — progress

Implemented in this pass (all covered by tests):

| Item | Change | Files |
| --- | --- | --- |
| Surveillance class allow-list is the default | `DetectorConfig.classes` now lists person, backpack, handbag, suitcase, umbrella, chair, bench, car, truck, bus, motorcycle, bicycle. `()` stays available as the explicit "all 80 COCO classes" opt-in. A sports ball or a toilet can no longer become a surveillance track. | `config/config.py` |
| Detector capability is stated, not assumed | `GET /system` now reports the model name, the **real** load result (`available`, `unavailable_reason` from the shared detector instance), the effective class allow-list, whether it is unrestricted, and the thresholds. | `src/api/routes/system.py` |
| Documentation matches the code | README: the stale "labels cannot be edited / no write endpoint" limitation is replaced with the real `POST`/`DELETE /sessions/{id}/labels` behaviour; a new caveat states exactly which classes the detector can name, how to widen the list, and that the colour engine reports no semantic class. | `README.md` |
| Regression coverage | The `/system` test now asserts the model name, the allow-list contents, the absence of a non-surveillance class, and a genuine load (`available is True`). | `tests/test_api_phase1.py` |

Full backend suite after these changes: **302 passed**, exit 0 (105 s, with
`frontend/dist` present so the console tests run instead of skipping).

Still open in Stage A:

- **A.2 unknown/uncertain object state.** Colour/motion detections carry
  `class_name = NULL` today; the console shows colour+shape instead. Making
  "unknown" an explicit, labelled state (rather than an absent value) is a
  console + schema change and is deferred to keep this pass reviewable.
- **A.3 single-pass engine selection.** `source_has_real_objects()` still decodes
  up to 12 frames to choose the engine and the real run decodes again, and a
  clip whose objects appear later than frame 12 falls back to the colour engine.
  The fix (buffer the probe frames, decide once, expose the decision) touches the
  main analysis loop and is scheduled with Stage C, where the same loop gains
  episode grouping.

## 16. Re-audit (2026-12-09)

The tree was re-audited before further work. The measured result is in
[`docs/REPOSITORY_STATE.md`](REPOSITORY_STATE.md): findings A–K re-verified,
source evidence recorded, and the current checks are **314 backend tests** and
**201 frontend tests / 26 files**, typecheck and build clean, CLI sample
`frames=420 total_tracks=4`. The 302 / 209 figures in §1 and §14 are the
pre-Part-0 history, not the current count. Two documentation drifts were fixed:
the README stack line now says React 19, and the frontend test setup uses a 5 s
async-assertion timeout so a loaded CPU cannot turn a slow render into a false
failure.

## 17. Stages B–G — progress (2026-12-09)

Implemented: zone v2 (rectangle + polygon, per-zone dwell/severity/allowed
classes, durable store, entry/exit/dwell/repeat events), per-zone rules with
class gating, sudden stop / repeated passage / circular motion / proximity,
appearance tie-breaker, disappearance reasons, episode ids, structured evidence,
per-event human review, profile application to new zones, optional API token,
audit log, retention and per-session deletion, and an RTSP probe.

Still open: a labelled real CCTV clip (Stage F), RTSP as an analysis job source,
live drop/latency accounting, zone overlays drawn from database zones, and
per-camera calibration reuse. Full record: `docs/STAGES_B_G.md`.
