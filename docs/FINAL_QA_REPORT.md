# NEURAL COMMAND — Final QA Report

Date: 2026-12-15. Scope: Stages 1–18 of NEURAL COMMAND on this workspace.

## Commands and results

### Backend

```
.venv/bin/python -m pytest tests -q
# -> 477 passed, 0 failed, 1 warning in 130.24s
```

### Frontend

```
cd frontend
npm run typecheck   # exit 0
npm test            # 31 files, 212 tests passed
npm run build       # built successfully
```

### Deployment verification (Stage 17)

Local production-mode server at 127.0.0.1:3200 (admin password
`VerifyStage17!2026`, database `/tmp/nc17/app_data.db`):

```
scripts/verify_deployment.py --max-frames 240
# -> 22 passed, 0 failed
scripts/verify_deployment.py --session <id>  (after restart)
# -> 10 passed, 0 failed
```

Verified: health, readiness, auth, login, CSRF, upload, job creation,
WebSocket progress, job completion, object/tracking/anomaly results,
movement analysis, anomaly explanation, database persistence, logout,
and session persistence after restart.

## Defects found and fixed during QA

1. Upload rejected with "missing a valid CSRF token" — XHR upload did not
   send `X-CSRF-Token`. Fixed in `frontend/src/lib/api.ts`.
2. Backend tests failed after API lifespan first shut down — global job
   manager stayed closed. Added `JobManager.start()` at lifespan startup.
3. Auth middleware treated `/assets/*` as API path and called inner
   middleware with wrong signature. Fixed before QA.
4. `shell.test.tsx` expected 11 nav links after Stage 16 added System Status;
   updated to 12 and added the entry.
5. `verify_deployment.py` `_wait_job` did not unwrap the `{"job": ...}`
   envelope, so job completion was never detected; fixed.
6. Verify script's "anomaly result count" checked a job field that does not
   exist; changed to check reported levels.

## Verified features

- Video input, preprocessing, HSV masks incl. red wrap-around, shape
  classification, area filters.
- Kalman convergence, Hungarian assignment, ID stability, coasting,
  trajectory history.
- Speed/direction/acceleration, calibration readiness/percentiles,
  scene-relative scoring.
- Rule severity bounds, Isolation Forest behaviour, fusion levels,
  explanations.
- SQLite logging + CSV export, session-idempotent rewrites, legacy-DB
  migration.
- End-to-end on real video files: normal clip calibrates and tracks;
  anomaly clip yields non-Normal verdicts with explanations; noise clip
  runs clean.
- Ground truth and metrics framework (Phase 15).
- CLI contract: unreadable/missing sources exit 2; re-runs replace rows.
- Authentication, roles, permissions, HTTPS enforcement, CSP, secure
  headers, rate limiting, error monitoring, backups, retention,
  maintenance (Stage 16).
- Zones, entry/exit/dwell events, structured evidence, grouped alerts,
  human review.
- Live webcam ingest and persistence on stop (API-level).
- RTSP probe and redaction.
- Performance measurements (Stage 13).
- Deployment configuration and migration scripts (Stage 15).
- Deployment verification end to end including persistence after restart
  (Stage 17).

## Unverified features

- Real webcam live monitoring in a browser (no camera device).
- Real RTSP camera stream (no camera/FFmpeg backend).
- GPU inference (no CUDA OpenCV).
- HTTPS/Secure cookies in a real TLS deployment.
- Multiple API processes behind a shared proxy/limiter.
- Browser UI for a real benchmark dataset run (no dataset).
- Real Vercel/Render deployment (no accounts/credentials).
- Docker image build (no Docker daemon).

## Accuracy limitations

Real-world accuracy is NOT YET MEASURED. No labelled CCTV dataset ships
with the repository. The evaluation framework is ready; see
`docs/EVALUATION_GUIDE.md` and `docs/ANNOTATION_GUIDE.md`.

## Known failures

None in the final runs: backend 477/477, frontend 212/212, typecheck and
build pass, deployment verification 22/0 + 10/0.
