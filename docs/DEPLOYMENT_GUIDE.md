# NEURAL COMMAND — Deployment Guide

## 1. Architecture

Browser (Vercel console) → Render Docker web service (FastAPI + pipeline) →
SQLite on a persistent disk at `/var/data`. One instance, one worker.

## 2. Database choice

Option B: SQLite on a persistent disk. PostgreSQL is refused by this build.
See `docs/STAGE_15_DEPLOYMENT.md` section 1 for limits.

## 3. Vercel (console)

Project root: `frontend/`. Set `VITE_API_BASE_URL` and `VITE_WS_BASE_URL`
to the Render URL. Never put secrets in `VITE_*` variables. SPA routes are
rewritten to `/index.html`.

## 4. Render (API)

Blueprint: `render.yaml`. Docker image builds console + API. Set
`NEURAL_ADMIN_PASSWORD` and `CORS_ALLOWED_ORIGINS` in the dashboard.
Persistent disk `neural-data` mounted at `/var/data`, 10 GB.

Health: `/health` (liveness), `/ready` (database + model).

## 5. Environment variables

See `.env.example` for the full table. Key variables: `NEURAL_DATA_DIR`,
`NEURAL_DB_PATH`, `UPLOAD_DIRECTORY`, `NEURAL_OUTPUT_DIR`, `MODEL_PATH`,
`CORS_ALLOWED_ORIGINS`, `NEURAL_COOKIE_SECURE`, `NEURAL_HTTPS_ONLY`,
`NEURAL_AUTH_MODE`, `NEURAL_ADMIN_USERNAME`, `NEURAL_ADMIN_PASSWORD`.

## 6. Migrations

Migrations run in the app lifespan on every start and are additive and
idempotent. `scripts/migrate_db.py` runs the same list explicitly and prints
schema version and pending migrations. See `docs/DATABASE_MIGRATIONS.md`.

## 7. Verification

Run `scripts/verify_deployment.py` against the deployed URL. Local
production-mode verification: 22 passed + 10 passed (session persistence
after restart), 0 failed. See `docs/FINAL_QA_REPORT.md`.

## 8. Not tested (needs real deployment)

Vercel build/domain, Render Blueprint creation, disk mount, TLS and
cross-site cookies between real hosts, Docker image build (no Docker daemon
here), real webcam permission, real RTSP camera, GPU inference.
