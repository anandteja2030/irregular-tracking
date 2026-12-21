# Stage 7 — Camera-specific scene profiles

A scene profile belongs to exactly one camera. It carries the scene name,
camera identity, scene type, allowed classes, zone definitions, normal
movement, speed distribution, dwell behaviour, rules, alert severities and
calibration requirements.

## The four profile types

The shared catalog (`src/profiles/catalog.py`) supplies the four required
templates:

| id | name | setting |
|---|---|---|
| `banking` | Banking CCTV | branch, cash hall, ATM lobby |
| `college_campus` | College campus CCTV | gate, corridors, laboratories, library |
| `restricted_area` | Restricted-area CCTV | perimeter, server room, equipment yard |
| `general_security` | General building security | lobby, corridors, loading bay, fire exits |

A template is a starter. `POST /api/v1/scenes` copies its zones, allowed
classes, rules and severity defaults into a profile bound to one camera.
`GET /api/v1/scenes/templates` returns the templates read-only.

## Data model

`SceneProfile` (`src/scenes/model.py`) has:

* `profile_id`, `name`, `scene_type`, `camera{camera_id,label,location}`
* `allowed_classes` — validated against the detector allow-list
* `zones` — `zone_id`, name, type, dwell seconds, severity, allowed classes,
  optional relative rectangle or polygon, enabled flag
* `movement` — `normal_directions` (degrees), `tolerance_deg`, `source`
* `speed_distribution` — p10/p50/p90/mean/std/samples and source
* `dwell` — typical seconds and source
* `rules` — rule name, enabled flag, parameters
* `severity_defaults` — normal/suspicious/irregular severities
* `calibration` — warm-up seconds, minimum samples, minimum tracks, status
* notes and timestamps

Validation rejects a class outside the allow-list, bad zone geometry,
directions outside 0–360°, impossible speed order and unreadable camera ids.
One camera can own only one profile; a profile cannot change its camera.

## Calibration

Calibration lives in `camera_calibrations`, keyed by `(profile_id, version)`.
It is never shared between cameras.

1. `POST /scenes/{id}/calibration/start` opens a new version and status
   `warming_up`. An unfinished earlier warm-up becomes `superseded`.
2. `POST /scenes/{id}/calibration/samples` adds measured movement samples
   (`speed_px_s`, optional `direction_deg`, optional track id) and observed
   seconds. Invalid values are rejected with 422. When the evidence meets
   the requirements, status becomes `calibrated` and the measured speed
   distribution and normal directions are written into the profile.
3. `POST /scenes/{id}/calibration/complete` is allowed only when the
   sufficiency score is 1.0; otherwise it returns 409 with the exact counts.
4. `POST /scenes/{id}/calibration/reset` marks the active version `reset`,
   removes the profile's normal measurements from use and keeps every version
   in the history.
5. `GET /scenes/{id}/calibration` returns status, version, sufficiency,
   distributions and the gate. `.../history` returns every version.

Sufficiency is the weakest of three ratios: samples / minimum samples, tracks
/ minimum tracks, observed seconds / warm-up seconds. The score, each ratio
and each met flag are returned.

## Calibration gate

`src/scenes/calibration.py:gate()` decides whether a camera may carry strong
conclusions. When calibration is missing, warming up, reset or insufficient:

* the gate is `allowed: false`;
* the maximum conclusion is `Suspicious`;
* `src/pipeline.py:gate_level()` caps `Irregular` to `Suspicious`;
* the observation's `why` text says the conclusion was limited and why;
* the session binding records the gate and calibration version.

A run without a scene profile keeps the original engine behaviour.

## Importing a session calibration

`POST /scenes/{id}/calibration/import-session` requires
`confirm_camera: true`. It reads a persisted session's calibration snapshot,
records the source session in the history and marks the version
`derived_from_session`. There is no automatic transfer between cameras.

## API summary

| method | path | purpose |
|---|---|---|
| GET | `/scenes/templates` | four required templates |
| GET | `/scenes` | stored camera profiles |
| POST | `/scenes` | create a camera profile |
| GET | `/scenes/{id}` | profile and calibration |
| PUT | `/scenes/{id}` | update configuration |
| DELETE | `/scenes/{id}` | delete profile and calibration |
| GET | `/scenes/{id}/calibration` | status, sufficiency, gate |
| GET | `/scenes/{id}/calibration/history` | version history |
| POST | `/scenes/{id}/calibration/start` | new warm-up |
| POST | `/scenes/{id}/calibration/samples` | add measurements |
| POST | `/scenes/{id}/calibration/complete` | close a sufficient warm-up |
| POST | `/scenes/{id}/calibration/reset` | reset with history kept |
| POST | `/scenes/{id}/calibration/import-session` | explicit import |
| GET | `/sessions/{id}/scene-profile` | binding for a session |

## Console

`/scenes` (Scene Profiles page) creates profiles, shows every configuration
field, shows calibration sufficiency and gate, and controls start, complete,
reset and import. It shows loading, empty, error and success states, and never
shows sample data.

## Limits

* A profile stores zone policy and optional geometry. The drawn geometry used
  by the pipeline remains the Zone Control records; zone ids are shared.
* Calibration samples are measurements supplied by the caller. The live
  capture path records frames but does not automatically submit calibration
  samples; that remains an explicit operator action.
* Speed remains pixels/second; no real-world distance is claimed without a
  calibrated homography.
