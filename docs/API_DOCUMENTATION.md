# NEURAL COMMAND — API Documentation

Base path: `/api/v1` (unversioned routes are kept for existing clients).
OpenAPI: `/openapi.json`, Swagger UI: `/docs`.

Authentication: when `NEURAL_AUTH_MODE=on`, mutating requests need a session
cookie plus `X-CSRF-Token`, or a Bearer token (`issue_token: true` at login).

Errors use `{ "error": { "code", "message", "detail"? } }`.

## Health and system

- `GET /health` — liveness.
- `GET /ready` — database migrated and detector model loaded (503 when not).
- `GET /system` — measured runtime, storage, limits, report formats.
- `GET /api/v1/status` — operator status (auth required, `system:read`).
- `GET /api/v1/performance` — CPU/RAM, FPS, latency, queue depth.

## Auth

- `POST /api/v1/auth/login` `{username, password, issue_token?}`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/status`, `GET /api/v1/auth/me`
- `POST/GET/PUT/DELETE /api/v1/users` (admin).

## Project and profiles

- `GET /api/v1/project`, `GET /api/v1/project/profiles`,
  `GET /api/v1/project/profiles/active`,
  `GET /api/v1/project/profiles/{id}`,
  `POST /api/v1/project/profiles/{id}/apply`.

## Config

- `GET/PUT /api/v1/config`, `POST /api/v1/config/reset`.

## Sources

- `GET /api/v1/sources`, `GET /api/v1/sources/rtsp?url=rtsp://…` (probe only).

## Videos and jobs

- `POST /api/v1/videos/upload` (multipart) → `upload_id`.
- `POST /api/v1/jobs` `{source: {kind, ref}, max_frames?}`.
- `GET /api/v1/jobs/{id}`, `POST /api/v1/jobs/{id}/cancel`.
- `WS /api/v1/jobs/{id}/ws` progress.

## Live

- `POST /api/v1/live/sessions`, `GET /api/v1/live/sessions`,
  `GET /api/v1/live/sessions/{id}`.
- `POST /api/v1/live/sessions/{id}/frames` (multipart frame).
- `POST /api/v1/live/sessions/{id}/stop`, `/cancel`.

## Sessions

- `GET /api/v1/sessions`, `GET /api/v1/sessions/{id}`.
- `GET /api/v1/sessions/{id}/summary`, `/scene`, `/media`,
  `/evaluation`, `/frames/{n}`.
- `GET /api/v1/sessions/{id}/export/csv?dataset=events|tracks`.
- `GET /api/v1/sessions/{id}/report?download=true`.
- `GET/POST /api/v1/sessions/{id}/labels`, `DELETE`.
- `GET /api/v1/sessions/{id}/object-evidence`.
- `DELETE /api/v1/admin/sessions/{id}`.

## Tracks

- `GET /api/v1/sessions/{id}/tracks`,
  `GET /api/v1/sessions/{id}/tracks/{track_id}`.
- `GET /api/v1/sessions/{id}/tracks/{track_id}/observations`,
  `/trajectory`, `/movement`, `/frames`.

## Anomalies

- `GET /api/v1/sessions/{id}/anomalies`,
  `GET /api/v1/sessions/{id}/anomalies/{event}`.
- `POST /api/v1/sessions/{id}/anomalies/{event}/review`.
- `GET /api/v1/sessions/{id}/alerts`,
  `GET /api/v1/sessions/{id}/alerts/{alert}`.
- `POST /api/v1/sessions/{id}/alerts/{alert}/review`.
- `GET /api/v1/sessions/{id}/zone-events`.

## Zones

- `GET/POST /api/v1/zones`, `PUT/DELETE /api/v1/zones/{id}`.

## Admin

- `POST /api/v1/admin/reset`, `GET /api/v1/admin/audit`,
  `DELETE /api/v1/admin/sessions/{id}`.

## Console deep link

- `GET /status` serves the SPA for browser navigation and returns JSON for
  API clients (`Accept: application/json`).
- `GET /api/v1/status` is the JSON operator status endpoint.
