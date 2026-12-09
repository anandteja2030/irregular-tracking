# NEURAL COMMAND — Project Scope

This document is the authoritative statement of what NEURAL COMMAND is, whom it
serves and what it will not claim. It matches the machine-readable document at
`GET /api/v1/project` (`GET /project` on the unversioned mirror), built from
`src/profiles/identity.py` and `src/profiles/catalog.py`.

## 1. Official identity

**NEURAL COMMAND — Intelligent Irregular Object Tracking and Scene-Aware
Anomaly Detection**

The console, the API title (`NEURAL COMMAND API`), the page title and the
browser metadata use this name. The repository package name is
`neural-command-console`.

## 2. Domain

NEURAL COMMAND is an intelligent CCTV surveillance and security video-analysis
system. It reads a recorded video file or browser camera frames, tracks the
people and objects that are visible, learns the normal movement of that scene,
and reports unusual movement and configured zone violations with evidence a
human operator can review.

It is **not**:

- a traffic-only application. The bundled `normal_traffic.mp4` clip is sample
  footage used to show normal flow, not the product's subject;
- a generic object-detection demonstration: a detection only matters when it
  feeds tracking, movement analysis or a security rule;
- an industrial monitoring platform;
- an unrelated AI product.

The scope is fixed at these four application profiles.

## 3. The four application profiles

Each profile is a real preset in `src/profiles/catalog.py`: it lists the zone
types a scene of that kind needs, the object classes that matter, per-zone
dwell limits, a severity for each zone and the rules that apply. A profile does
not carry geometry, because geometry belongs to one camera; the operator draws
it on the scene.

| Profile id | Name | Typical zones | Rules |
| --- | --- | --- | --- |
| `banking` | Banking CCTV | staff-only teller counter, sensitive cash counter, restricted vault door, ATM lobby, public floor, entrance | restricted entry, staff-only presence, excessive dwell, repeated entry |
| `college_campus` | College campus CCTV | main gate, laboratory, exam corridor, library, after-hours block | restricted entry, excessive dwell, repeated entry, movement anomaly |
| `restricted_area` | Restricted-area CCTV | perimeter, server room, equipment yard, staff-only guard post, access gate | restricted entry, staff-only presence, excessive dwell, repeated entry, movement anomaly |
| `general_security` | General building security CCTV | lobby, restricted fire exit, monitored loading bay, staff-only service corridor, entrance, exit | restricted entry, staff-only presence, excessive dwell |

Zone types are `public`, `restricted`, `staff_only`, `sensitive`, `entry`,
`exit`, `monitoring` and `custom`. Severities are `informational`, `low`,
`medium`, `high` and `critical`; severity is separate from the Normal /
Suspicious / Irregular observation level. A zone may also set an explicit
access rule (`none`, `class` or `role`), an alert cooldown and entry/exit alert
flags. A role rule without a connected role source stays unverified.

A profile is a vocabulary and a policy preset, not a claim that the scene is
secure. A restricted-zone entry is reported as a **restricted-zone event**. The
system never calls a person "unauthorized", because no staff authorization
source is configured.

## 4. What the system is for

1. Identify the visible objects in a camera view.
2. Track each object across frames with a stable identifier.
3. Understand movement: speed, heading, acceleration, stops, turns and dwell.
4. Learn the normal behaviour of one particular scene, not fixed thresholds.
5. Identify unusual movement and violations of configured zones.
6. Explain why an observation was classified normal, suspicious or irregular.
7. Provide supporting evidence so a human operator can review the result.

## 5. The analytical chain

The chain is a contract between modules. `GET /api/v1/project` returns it with
the same order and an honest state for each step.

| # | Stage | Modules | State |
| --- | --- | --- | --- |
| 1 | Object detection | `src/video/object_detector.py`, `src/video/detection.py` | implemented |
| 2 | Object classification | `src/video/object_detector.py`, `config/config.py` | partial — colour detections carry no class |
| 3 | Object tracking | `src/tracking/kalman.py`, `src/tracking/track_manager.py` | implemented |
| 4 | Movement analysis | `src/analysis/features.py` | implemented |
| 5 | Scene understanding | `src/analysis/calibration.py`, `src/zones/` | implemented per run; typed zones; per-camera reuse pending |
| 6 | Anomaly detection | `src/anomaly/rules.py`, `src/anomaly/isolation.py`, `src/anomaly/fusion.py` | implemented |
| 7 | Evidence generation | `src/analysis/evidence.py`, `src/analysis/logger.py` | implemented — structured record with measured, expected, unit, camera and severity |
| 8 | Alert | `src/analysis/logger.py`, `src/analysis/episodes.py` | implemented — episode id groups consecutive rows |
| 9 | Human review | `src/api/routes/anomalies.py` | implemented — confirm / false positive / needs review per event |
| 10 | Evaluation report | `src/evaluation/`, `scripts/benchmark_pipeline.py` | implemented; no labelled footage ships, so no accuracy number is claimed |

"Partial" is not a placeholder for "done". It marks a step whose remaining work
is listed in `docs/PROJECT_AUDIT_AND_IMPLEMENTATION_PLAN.md` and must not be
described as complete.

## 6. Detection coverage and uncertainty

- The system **never claims that every object or every movement is detected**.
- The COCO detector names only the allow-listed surveillance classes
  (`config.detector.classes`). Everything else the model knows is dropped, not
  guessed.
- The colour/contour engine used for the synthetic samples reports colour and
  shape, not a semantic class.
- Missed detections are counted where labelled ground truth exists: the
  evaluation surface reports false negatives, precision, recall and F1 for
  labelled footage. Without labels, the system reports uncertainty and does not
  print a coverage percentage.
- Every elevated observation carries a structured evidence record built only
  from measured values, with the expected baseline when the scene is
  calibrated. A value that was never measured is `null`; it is never drawn as
  zero.
- Positions and speeds stay in pixels and pixels per second. No real-world
  units appear without a homography.

## 7. What is never claimed

- Faces, identity, biometrics or "who this person is".
- Weapons, threat, intent or guilt.
- Accuracy, mAP, recall, precision or false-positive rate on footage that has
  not been labelled and measured.
- Guaranteed detection of any object or movement.

## 8. Related documents

- `docs/PROJECT_AUDIT_AND_IMPLEMENTATION_PLAN.md` — measured audit and staged
  plan.
- `README.md` — setup, API, console and verified/not-verified status.
- `src/profiles/identity.py` — the constants above in code.
- `src/profiles/catalog.py` — the four profiles in code.
