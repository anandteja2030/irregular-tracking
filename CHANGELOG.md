# Changelog

All changes are in the working tree of this repository. Dates are UTC.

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
