# Stage 8 — Recorded video, live camera and RTSP

## 8.1 Recorded video

The upload and analysis path already does the full chain; this stage documents
and verifies it:

1. `POST /videos/upload` streams the file to disk, checks extension, MIME
   type, container and decode, then returns a server `upload_id` and measured
   metadata. It never exposes a filesystem path.
2. `POST /jobs` starts a background analysis job with its own session id.
   `source` is a bundled sample or an upload id, with an optional
   `max_frames` and an optional `scene_profile_id`.
3. Progress is real: `progress.processed`, optional `total`, `percent`
   (null when the container reports no frame count), stage names and timings.
   `GET /jobs/{id}/ws` pushes each change.
4. The pipeline validates, extracts frames, detects, tracks, measures
   movement, applies zones and scene rules, fuses conclusions, builds
   evidence, persists and retains preview frames.
5. Displayed surfaces read persisted data: preview frames
   (`/sessions/{id}/media`), tracks and trajectories, anomalies with evidence,
   alerts, scene baseline, coverage, evaluation and the markdown report.

Frame timestamps are preserved as `ts_utc` per observation and `ts_s` per
trajectory point. The browse target is `/video-studio`.

## 8.2 Live browser camera

Existing webcam capture is kept and extended:

* Camera permission errors, unsupported browsers and a lost stream produce a
  readable message; the session is not left half-open silently.
* If the video track ends, the panel tries up to three reconnections and
  reuses the same server capture. The server keeps an idle capture for 180 s.
* Every frame carries a monotonic `frame_seq` and the client capture time in
  epoch milliseconds.
* `transport` in each response reports: `frame_seq`, `expected_seq`,
  `received`, `dropped`, `out_of_order`, `latency_ms`, `avg_latency_ms`,
  `max_latency_ms`, `processing_ms`, `backlog_frames` and the recent gaps.
* A sequence gap is counted as dropped frames. A repeated or old sequence is
  processed and counted as out of order; it is never silently discarded.
* `GET /live/sessions/{id}` returns `next_frame_seq`, transport totals and the
  scene profile binding, so a reconnected tab resumes at the right sequence.
* Stopping persists the capture as a normal session and records the camera
  profile, calibration version and gate. The stop response includes frames
  received, dropped frames, out-of-order frames and latency totals.

The console shows latency, backlog, dropped frames and processing time next to
the live video, and marks the state as "Reconnecting" during recovery.

## 8.3 RTSP / IP cameras (optional)

Direct RTSP ingestion is implemented as a separate, optional module:

* `src/ingest/rtsp.py` — URL validation, password redaction, server-side
  credential resolution, OpenCV FFmpeg capture with open/read timeouts,
  limited reconnect attempts, read-failure and reconnect counters.
* `src/api/rtsp.py` — background capture sessions with their own pipeline,
  previews, counters and persistence on stop.
* `src/api/routes/rtsp.py` — camera listing, start, state, stop and cancel.

### Security

* A client sends a camera **alias**, never a URL.
* The alias resolves on the server from
  `RTSP_CAMERA_<ALIAS>` or `data/rtsp_cameras.json` (gitignored, mode 600
  recommended). `RTSP_PASSWORD_<ALIAS>` overrides a stored password.
* Every URL is rendered through `redact_url()`; passwords never appear in API
  responses, logs or the console.
* The camera record stores only a credential alias (`credential_ref`). A
  value containing a URL, user name or password is rejected.

### Deployment limits

RTSP needs a long-lived worker process that can hold a socket. A serverless
platform such as Vercel cannot ingest RTSP. This project therefore serves the
API normally and marks RTSP as optional and deployment-dependent in
`GET /system` and `GET /rtsp/cameras`. If a host cannot run a worker, deploy
this API on a server, container or edge device and leave the console static
surface elsewhere.

### Failure behaviour

| condition | result |
|---|---|
| no RTSP backend in OpenCV | HTTP 503 `rtsp_unavailable`, with the reason |
| unknown or unconfigured alias | HTTP 422 `rtsp_config` |
| stream cannot open | session state `failed`, error `rtsp_connect_failed` |
| stream lost, retries remaining | counted, reconnects, keeps reading |
| retries exhausted | state `failed`, error `rtsp_stream_lost` |
| stop with zero frames | state `failed` with `no_frames`; nothing invented |
| stop with frames | normal session persisted, capture counters returned |
| cancel | no session is written, capture is released |

## Tests

`tests/test_stage8_live_rtsp.py` covers sequence gaps, out-of-order frames,
real latency, persistence of the transport and scene binding, the calibration
gate helper, URL redaction, server-side secrets, the optional deployment flags
and the refusal paths.
