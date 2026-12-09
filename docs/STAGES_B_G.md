# NEURAL COMMAND — Stages B to G: implementation record

Date: **2026-12-09**. This record lists what was built, how it is checked and
what is still missing. Nothing here is a mock: every stored value comes from a
pipeline run or an operator action.

## 1. Stage B — Zones and restricted areas

**Implemented**

- `src/zones/model.py`: zone v2 with `id`, `name`, `camera`, `type`,
  `restricted`, `allowed_classes`, `allowed_roles`, `access_rule`, per-zone
  `dwell_seconds`, `cooldown_seconds`, `entry_rules`, `exit_rules`, `severity`,
  `enabled`, `description`, created/updated timestamps, and rectangle **or**
  polygon geometry in relative coordinates. Zone types are `public`,
  `restricted`, `staff_only`, `sensitive`, `entry`, `exit`, `monitoring` and
  `custom`. Point-in-polygon uses ray casting, and a point on an edge counts
  as inside. A known class outside `allowed_classes` is a configured access
  mismatch, not an unauthorized person. A role rule without a role source
  reports `role_not_verified` and produces no violation.
- `src/zones/events.py`: `zone_entry`, `zone_exit`, `zone_dwell` (once per
  presence), `zone_repeat_entry`. Overlapping zones are independent. A
  presence survives up to 8 unseen frames, so a detector miss does not create
  a false exit/entry pair. Per-zone cooldowns suppress repeated alerts without
  losing the lifecycle event. `finalize()` closes open presences at end of
  video.
- `src/zones/store.py`: durable zones in SQLite (`zones` table), with the old
  `config.zone` rectangle list as a fallback when the table is empty.
- `src/anomaly/rules.py`: `restricted_entry`, `staff_only_presence`,
  `excessive_dwell`, `repeated_entry` read the zone's own policy and severity.
- API: `GET/POST /api/v1/zones`, `PUT/DELETE /api/v1/zones/{id}`,
  `GET /api/v1/sessions/{id}/zone-events`.
- Console: `/zones` page lists, creates, edits, disables and deletes zones
  (rectangle or polygon text, camera, cooldown, access rule, roles), using the
  API above.
- Overlay: `draw_zone_models` paints database zones on annotated frames,
  including polygons, with a colour per zone type.
- Examples: banking (entrance, waiting area, cash-counter surroundings,
  staff-only area, secure room), college campus (gate, corridor/classroom,
  laboratory, library, hostel common area, parking, staff room) and restricted
  area (server room, restricted laboratory, staff office, secure storage,
  restricted entrance).

**Limits**

- The active profile supplies defaults for a new zone of the same type. It does
  not draw geometry or overwrite an existing zone.
- Role-based access has no role source, so it stays unverified.

## 2. Stage C — Movement, disappearance and episodes

**Implemented**

- New rules: `sudden_stop`, `repeated_passage` (revisited cells of the track's
  own path), `circular_motion` (cumulative turn with low straightness),
  `close_proximity` (nearest other tracked object within 60 px).
- Appearance tie-breaker: an 8-bin mean HSV histogram per detection, compared
  only when two candidates are already position-compatible. No deep ReID model.
- Track end reason: `left_view` (last centroid on the frame border),
  `detector_miss` (up to 3 missed frames) or `occluded` (longer mid-frame gap),
  stored on `track_summaries.end_reason`.
- Episode grouping: consecutive elevated rows on one track within 45 frames
  share an `episode_id`. The id is persisted on the event row; there is no
  second alert engine.

**Limits**

- Proximity is a per-frame distance; following behaviour over time is not
  modelled.
- Appearance association is a tie-breaker, not cross-camera re-identification.
- `track_summaries.end_reason` is stored but not yet shown on every console
  surface.

## 3. Stage D — Structured evidence and human review

**Implemented**

- `src/analysis/evidence.py`: one deterministic record per elevated
  observation — session, camera, frame, timestamp, object (track, class,
  colour, shape, detector confidence), observed values, expected baseline
  (`null` until the scene is calibrated), reason, measurements
  (`type`, `measured`, `expected`, `unit`, `source`, `frame`, `ts_utc`,
  `confidence`), severity (`informational`…`critical`), level and recommended
  action.
- Persisted in `anomaly_evidence`, keyed by `(session, frame, track)`.
- API: anomaly detail now returns `structured_evidence`, `review` and
  `zone_events`; `POST /api/v1/sessions/{id}/anomalies/{event_id}/review`
  accepts `confirm`, `false_positive` or `needs_review`.
- Console: the anomaly investigation panel renders the evidence record and the
  three review actions.
- Severity is separate from Normal / Suspicious / Irregular. The fused score is
  carried as a confidence input, not relabelled as a probability.

**Limits**

- Evidence is stored for elevated rows only, not for every Normal row.
- There is no evidence export column in the CSV yet; the API and console read
  it from the database.

## 4. Stage E — Scene profiles

**Implemented**

- `POST /api/v1/project/profiles/{id}/apply` sets the active profile;
  `GET /api/v1/project/profiles/active` reads it.
- A new zone that omits dwell, severity, allowed classes or description
  inherits them from the active profile's template of the same zone type.

**Limits**

- Profiles do not draw geometry and do not replace existing zones.
- Per-camera calibration reuse keyed by a stable camera id is still absent.

## 5. Stage F — Evaluation evidence (blocked)

**Not done, for a stated reason:** the repository has no labelled real CCTV
footage. Creating labels from the detector's own predictions would be circular;
reporting accuracy from them would be false. The evaluation framework
(`src/evaluation/`, `scripts/benchmark_pipeline.py`) is ready and is covered by
tests, but no accuracy, precision, recall, F1 or false-positive figure is
claimed.

To close this stage, provide one short real CCTV clip with per-frame boxes and
anomaly labels (the schema is in `src/evaluation/annotations.py`). The benchmark
runner then produces measured numbers for exactly that clip, and the condition
matrix (light, crowd, occlusion, blur, compression, shake) can state what was
and was not tested.

## 6. Stage G — Security, retention and RTSP

**Implemented**

- Optional API token: set `NEURAL_API_TOKEN`. Every mutating request then needs
  `Authorization: Bearer <token>` or `X-API-Key`. When unset, the API stays open
  as before. This is one shared deployment token, not a user system.
- Audit log: every mutating request is recorded (time, method, path, status,
  client, optional `X-Operator`). Read it at `GET /api/v1/admin/audit`.
- Retention: `NEURAL_SESSION_RETENTION_DAYS` (default `0` = keep everything)
  removes older sessions on start-up. `DELETE /api/v1/admin/sessions/{id}`
  deletes one session and all dependent rows.
- RTSP validation and probe: `GET /api/v1/sources/rtsp?url=rtsp://…` opens the
  stream once and reports measured size, fps and frame count, with credentials
  redacted. Invalid schemes and unreachable streams return the real error.

**Limits**

- RTSP is a probe, not a job source yet. The analysis job path still accepts a
  sample or an upload; an RTSP URL can be opened by OpenCV but is not admitted
  by the job API.
- Retention runs at start-up, not on a timer.
- The token gate covers mutating HTTP routes only; WebSocket and media reads are
  not authenticated.

## 7. Database changes

Schema version **4**. New tables: `zones`, `zone_events`, `anomaly_evidence`,
`anomaly_reviews`, `audit_log`, `app_meta`. New `track_events` columns: `camera`,
`object_class`, `zone_id`, `zone_name`, `severity`, `category`, `episode_id`.
New `track_summaries` column: `end_reason`. Older databases are upgraded in
place with idempotent `ALTER TABLE` statements; existing rows are preserved.

## 8. Verification

| Check | Result |
| --- | --- |
| `.venv/bin/python -m pytest tests -q` | **336 passed** |
| `cd frontend && npm run typecheck` | exit 0 |
| `cd frontend && npx vitest run` | **205 passed / 28 files** |
| `cd frontend && npm run build` | exit 0 |
| Live API: create, list, delete a zone | 201 / 200 / 200 |
| `GET /api/v1/project/profiles/active` | 200 |

The new backend tests are in `tests/test_zones_evidence.py` (34 tests):
rectangle and polygon containment, lifecycle and miss absorption, overlapping
zones, per-zone rules, class and role access, cooldown, movement rules,
evidence fields, episodes, persistence across connections, camera filtering,
timestamps, zone CRUD, anomaly evidence/review, profile defaults and example
zones, overlay drawing, token gate plus audit, retention and RTSP validation.
New frontend tests are `ZonesPage.test.tsx` (2) and
`AnomalyDetailPanel.test.tsx` (2).
