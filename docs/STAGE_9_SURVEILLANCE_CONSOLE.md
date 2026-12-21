# Stage 9 — Surveillance console

The existing console is kept and extended. New surfaces reuse the same panels,
status pills, tables and loading/empty/error states; no page was replaced.

## Page map

| route | section |
|---|---|
| `/` | Overview dashboard, operational board, session report |
| `/video-studio` | recorded video analysis and live camera monitoring |
| `/tracks` | object tracking, movement analysis, per-track telemetry |
| `/anomalies` | anomaly alerts, evidence and event details |
| `/scene` | scene intelligence and deviations |
| `/zones` | zone configuration |
| `/scenes` | scene profiles and per-camera calibration |
| `/cameras` | camera management |
| `/evaluation` | ground-truth annotation and evaluation reports |
| `/settings` | system health and configuration |

"Object detection" is shown inside Video Studio, live capture, Track Explorer
and event details; detection counts and classes are never a separate mock.

## What the dashboard answers

The Overview page adds an **Operations** board backed by
`GET /api/v1/operations`:

* **Which cameras are connected?** Camera items with a measured
  `connection` value. `streaming` only when a live or RTSP capture is
  delivering frames now.
* **Which cameras are processing?** `processing` is true for an active job,
  live capture or RTSP capture bound to the camera.
* **What objects are visible?** One row per track: the newest persisted
  observation for that track.
* **What is each object doing?** The stored speed, heading and explanation
  (`summary`) at that observation.
* **What is each object's tracking ID?** `T{track_id}`, linked to the Track
  Explorer at the event frame.
* **Which movements are normal?** Track totals from the stored verdict rule:
  tracks without anomalies versus tracks with anomalies.
* **Which movements are unusual?** Tracks with anomalies, with the unusual
  object rows listed separately.
* **What alerts occurred, and why?** Persisted alert episodes, with the stored
  explanation and the frames they cover.
* **What evidence supports it?** The alert/evidence fields persisted at
  creation time; missing evidence states that it is unavailable.
* **What video moment should be inspected?** The alert frame range and the
  event detail's nearest retained preview frame.

If no session exists, camera and object counts remain real, and the session
block says that nothing has been analysed. Nothing is filled with sample data.

## Camera management (`/cameras`)

* Lists every camera with kind, label, location, scene profile and measured
  connection/processing state.
* Registers a camera and binds it to a scene profile.
* Shows the calibration status, sufficiency and gate; a camera whose
  calibration is insufficient is marked "capped at Suspicious".
* Shows active jobs, live captures and RTSP captures for that camera, with
  read failures.
* Accepts only a credential **alias**, never a URL, user name or password.
* Deletes only unbound cameras; a bound camera asks the operator to delete the
  profile first so calibration history is not orphaned.
* Shows the effective video-retention window.

## Event details

Clicking an anomaly opens `AnomalyDetailPanel`, which now adds:

* associated camera, session and source label;
* video moment: frame, seconds and the recorded timestamp;
* bounding box from the closest stored trajectory point, with a note when the
  box size was never recorded or the frame is not exact;
* trajectory availability and stored point count;
* the nearest retained preview frame, with its distance from the event frame;
* the measured normal baseline: p50/p90 speed, dominant directions, sample
  count and whether calibration was ready.

The panel already shows object class, track id, scores, measurements, rules,
expected behaviour, explanation, recommended action, zone events and the
operator review control.

## States

Every new page handles:

* **loading** — skeleton rows are used, never fake numbers;
* **empty** — a specific explanation and the next action;
* **error** — the real API message and a retry control;
* **offline** — existing health banner and offline states are unchanged;
* **processing** — job, live and RTSP states are separate and measured.

## Responsive design

New layouts use the existing CSS custom properties and add one responsive
block in `pages.css`:

* two-column split and three-column grids collapse to one column below 980px;
* key/value grids collapse at 620px;
* tables scroll inside their existing `.table-wrap`;
* touch targets keep the shared `min-height` from the shell rules.

## Responsive verification

Typecheck and the component tests cover the rendered structure. The pages were
also opened in the browser at a desktop and a mobile viewport; screenshots are
listed in the delivery message.
