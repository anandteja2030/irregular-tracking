# Stage 15 — Production deployment architecture

This document describes how NEURAL COMMAND is deployed in production:

```
Browser
  │  HTTPS
  ▼
Vercel — React 19 + Vite console (frontend/)
  │  HTTPS REST  +  WSS job progress
  ▼
Render — one Docker Web Service (FastAPI + OpenCV pipeline)
  ├─ SQLite database      /var/data/app_data.db
  ├─ uploads              /var/data/uploads
  ├─ output artifacts     /var/data/output
  └─ detector model       /app/models (inside the image)
```

Two hosts, one private database file, one API process. The console is static
files; the API owns all data and all computer vision.

> **Deployment status.** The configuration in this repository is complete and
> tested locally, but **no real Vercel or Render deployment was performed** in
> this environment (no accounts, no credentials, no Docker daemon). Everything
> marked "verified" below was checked on this machine; everything marked "not
> tested" needs a real deploy.

---

## 1. Database choice: Option B — SQLite on a persistent disk

**Chosen: Option B.** The code is SQLite-specific:

- `src/analysis/logger.py`, `src/auth/store.py`, `src/api/repository.py` and
  the migrations use `sqlite3`, `PRAGMA`, `sqlite3.Row`, WAL mode and SQLite
  FTS. There is no ORM and no driver abstraction.
- `DATABASE_URL` accepts only `sqlite:///…` or `sqlite:////…`. A PostgreSQL URL
  raises a clear `RuntimeError` at startup instead of silently ignoring it.
- `NEURAL_DB_PATH` sets the file directly; `NEURAL_DATA_DIR` moves the whole
  data directory.

**Why this is correct for this build:** one Render instance, one Uvicorn
worker, one writer. SQLite in WAL mode handles that well and needs no extra
paid service. The job registry, live sessions, rate limits and performance
counters are in-process anyway, so the service cannot be scaled horizontally
without a redesign.

**Hard limits you must accept:**

| Limit | Consequence |
| --- | --- |
| Single writer | Never run more than one instance or worker against the same file. `render.yaml` sets one instance and the Dockerfile sets `--workers 1`. |
| No shared disk across services | A separate Render worker cannot see `/var/data` of the web service. Background jobs run inside the web process. |
| Disk size | 10 GB in `render.yaml`. Uploads, preview frames and the database share it. `VIDEO_RETENTION_DAYS=7` and `NEURAL_UPLOAD_TTL_HOURS=6` keep it bounded. |
| Backup | `scripts/backup_db.py` uses the SQLite backup API (safe on a live WAL database) and writes a SHA-256 sidecar. Copy backups off the disk. |
| Migrations | Additive and idempotent. They run in the API lifespan on start, and `scripts/migrate_db.py` runs the same list explicitly. |

**Moving to PostgreSQL later** is a code change, not a configuration change:
replace the `sqlite3` access layer, rewrite the migrations and the FTS queries,
then set `DATABASE_URL=postgresql://…`. This build refuses that URL on purpose
so a half-migrated deployment cannot start.

---

## 2. Vercel — the console

Project root directory: **`frontend/`**. `frontend/vercel.json` sets the Vite
framework, `npm run build`, output `dist`, the SPA rewrite and headers.

### Environment variables (Vercel → Settings → Environment Variables)

| Variable | Example | Notes |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `https://neural-command.onrender.com/api/v1` | REST base, includes `/api/v1`. |
| `VITE_WS_BASE_URL` | `wss://neural-command.onrender.com/api/v1` | Job progress WebSocket. If empty it is derived from the API base. |

- **Never put a secret in a `VITE_*` variable.** Vite inlines these values into
  the public JavaScript bundle. The console needs no secret: authentication is
  an HttpOnly cookie plus a CSRF token that the server returns at login.
- Leave both empty when the console and API share an origin (the single Docker
  container). Set them for the split Vercel + Render deployment.
- After changing a `VITE_*` value you must redeploy; the old value is baked
  into the previous build.

### SPA routes

`vercel.json` rewrites every path to `/index.html`, so a refresh on
`/evaluation`, `/video-studio`, `/access` and the other nested routes loads the
console instead of a 404. Verified locally by opening `/evaluation` directly.

### Headers

`vercel.json` adds `X-Content-Type-Options`, `Referrer-Policy`,
`X-Frame-Options: DENY`, long-lived caching for hashed assets and
`Permissions-Policy: camera=(self), microphone=(), geolocation=()`. The camera
permission is required by live webcam tracking.

### Webcam on Vercel

`getUserMedia` works only in a **secure context**: HTTPS (Vercel gives this) or
`localhost`. The browser asks the operator for camera permission on the first
live capture. If the permission is denied or the page is served over plain
HTTP, the console shows the browser error and no frames are sent. Browser
webcam capture is not RTSP.

---

## 3. Render — the API

`render.yaml` is a Blueprint for one Docker web service.

| Setting | Value | Why |
| --- | --- | --- |
| Runtime | Docker, `./Dockerfile` | The image builds the console and installs OpenCV. |
| Plan | `starter` (2 GB RAM, 1 CPU) | A persistent disk is not available on Free, and Free has 512 MB RAM and an ephemeral filesystem. |
| Instances | 1 | SQLite single writer; in-process job registry. |
| Disk | `neural-data`, `/var/data`, 10 GB | Database, uploads and output survive restarts and deploys. |
| Health check | `/health` | Cheap liveness only. |
| Start command | Dockerfile `CMD` | `python -m uvicorn src.api.main:app --host 0.0.0.0 --port $PORT --workers 1 --proxy-headers --forwarded-allow-ips='*' --log-level $LOG_LEVEL --no-use-colors` |

- **No `--reload`.** The production server runs one worker with proxy headers
  so Render's TLS terminator is trusted for HTTPS and client addresses.
- **Migrations** run in the app lifespan on every start. They are additive and
  idempotent; `scripts/migrate_db.py` prints the schema version and pending
  migrations for a pre-deploy check.
- **Model loading** happens once per process from `MODEL_PATH` (`/app/models`
  in the image). `/ready` reports whether it loaded; `/health` does not.
- **Python dependencies** come from `requirements.txt` and
  `requirements-api.txt`, installed in the image.

### Environment variables (Render → Service → Environment)

Secrets are marked `sync: false` in `render.yaml`; set them in the dashboard,
never in Git.

| Variable | Value | Effect |
| --- | --- | --- |
| `ENVIRONMENT` | `production` | Secure cookies by default, production behaviour. |
| `LOG_LEVEL` | `info` | Uvicorn and app log level. |
| `NEURAL_DATA_DIR` | `/var/data` | Base directory for the database. |
| `NEURAL_DB_PATH` | `/var/data/app_data.db` | Exact SQLite file. |
| `DATABASE_URL` | *(optional)* `sqlite:////var/data/app_data.db` | Alias for the same file. PostgreSQL is refused. |
| `UPLOAD_DIRECTORY` | `/var/data/uploads` | Validated uploads. |
| `NEURAL_OUTPUT_DIR` | `/var/data/output` | CSV, frames and reports. |
| `MODEL_PATH` | `/app/models` | YOLOv4-tiny files inside the image. |
| `CORS_ALLOWED_ORIGINS` | `https://<app>.vercel.app` | **Secret to set.** Exact browser origin(s), comma-separated, no trailing slash. |
| `NEURAL_COOKIE_SECURE` | `1` | HTTPS-only cookies. |
| `NEURAL_COOKIE_SAMESITE` | `none` | Required for cross-site Vercel → Render cookies. |
| `NEURAL_HTTPS_ONLY` | `1` | Reject plain-HTTP browser requests. |
| `NEURAL_AUTH_MODE` | `on` | Authentication enforced. |
| `NEURAL_ADMIN_USERNAME` | `admin` | First administrator. |
| `NEURAL_ADMIN_PASSWORD` | *(secret)* | **Set a strong password.** Without it a random one is written once to `/var/data/admin_bootstrap.txt` (owner-only) and named in the log. |
| `MAX_UPLOAD_SIZE_MB` | `32` | Streaming upload cap. |
| `NEURAL_MAX_FRAMES_CAP` | `1500` | Largest accepted `max_frames` per job. |
| `NEURAL_UPLOAD_TTL_HOURS` | `6` | Abandoned uploads are swept. |
| `VIDEO_RETENTION_DAYS` | `7` | Delete sessions older than this. |
| `NEURAL_JOB_WORKERS` | `1` | CPU-bound analysis workers. |
| `NEURAL_MAX_QUEUED_JOBS` | `4` | Overflow returns HTTP 429 `queue_full`. |
| `NEURAL_MAX_LIVE_SESSIONS` | `2` | Concurrent browser captures. |
| `NEURAL_MAX_RTSP_SESSIONS` | `1` | Concurrent RTSP captures. |

**Not used:** `SECRET_KEY` and `JWT_SECRET`. There is no JWT and no signed
cookie. Sessions are opaque random tokens stored as SHA-256 hashes in SQLite.
Setting those variables has no effect.

### CORS, cookies and the WebSocket

The console and the API are on different sites, so:

- CORS uses the exact `CORS_ALLOWED_ORIGINS` list with
  `allow_credentials=True`. A wildcard cannot be used with credentials.
- Cookies are `HttpOnly`, `Secure`, `SameSite=None` in production. The server
  sets `SameSite=None` only when the cookie is Secure and cross-site origins
  are configured (or `NEURAL_COOKIE_SAMESITE=none` is set explicitly).
- Cross-origin JavaScript cannot read the API host's `nc_csrf` cookie, so the
  login and auth-status responses also return the CSRF token in the body. The
  console keeps it in memory and sends it as `X-CSRF-Token` on mutating
  requests. Uploads use XHR with `withCredentials`.
- The job WebSocket authenticates during the handshake: a disallowed `Origin`
  is rejected with code 4403, a missing session with 4401, and a missing
  permission with 4403. The same origin list is used for REST and WebSocket.

### Health and readiness

| Endpoint | Meaning |
| --- | --- |
| `GET /health` | The process answers. Used by Render and Docker. |
| `GET /ready` | Database reachable and migrated, detector model loaded. Returns 503 with details when not ready. |

`/ready` is public (no session) so a platform probe can call it. It never
returns secrets or file contents, only the database file name, schema version,
pending migrations and model status.

### Resource limits on Render

- **CPU only.** No GPU is offered on this plan. The detector is YOLOv4-tiny on
  CPU plus classical OpenCV; inference is serialized because the OpenCV DNN
  net is not thread-safe.
- **2 GB RAM / 1 CPU** on Starter. A 1500-frame 720p job peaks well below that
  (Stage 13 measured ~277 MB for a 1800-frame run on this host), but several
  concurrent jobs will queue, not run in parallel.
- **Request timeout.** Render closes idle HTTP connections; long analysis runs
  as a background job and the console polls or listens on the WebSocket, so no
  single request needs to stay open for the whole run.
- **Sleep.** Starter services do not sleep. Free services do, and they lose
  the disk, so Free is not suitable for real data.
- **WebSocket.** Supported by Render web services; the console reconnects and
  falls back to polling.
- **Background jobs.** They run in the web process (one worker). A deploy or
  restart cancels a running job; the persisted session is unaffected.
- **Disk.** 10 GB. Watch `/var/data` usage; retention and upload TTL bound it.

---

## 4. Model and large files

- The model (`yolov4-tiny.cfg`, `yolov4-tiny.weights`, `coco.names`) lives in
  `models/` and is copied into the Docker image at `/app/models`. It is **not**
  in the frontend build and not downloaded at runtime.
- `MODEL_PATH` (or `MODEL_DIR`) points the detector at that directory.
- `/ready` reports `available`, `backend`, `load_ms`, `input_size` and the
  error if loading failed. A missing model makes `/ready` return 503 while
  `/health` stays 200.
- Uploaded videos are streamed to `UPLOAD_DIRECTORY`, validated by extension,
  MIME, magic bytes, container match and a real decode, and capped by
  `MAX_UPLOAD_SIZE_MB`. Abandoned uploads are swept after
  `NEURAL_UPLOAD_TTL_HOURS`.
- No object storage is required. If you add one later, keep the database on
  the disk and store only large media remotely.

---

## 5. RTSP and cameras

- RTSP is **not** available on Vercel. It needs a long-lived process with
  network access to the camera.
- RTSP runs only on the persistent Render service (or a dedicated worker on a
  network that can reach the camera). The camera must be reachable from
  Render's network; a camera on a private LAN needs a tunnel or a worker inside
  that LAN.
- Credentials are sent in the RTSP URL, stored server-side and redacted in
  every response and log. Use a dedicated camera account with the minimum
  rights.
- `NEURAL_MAX_RTSP_SESSIONS` caps concurrent captures. Each capture holds a
  thread and a decoder.
- Browser webcam capture is a different input: it uses `getUserMedia` over
  HTTPS and posts frames to the API. It is not RTSP and does not need a camera
  on the server network.

---

## 6. Verification checklist

Verified on this machine (2026-12-15):

- `render.yaml` parses as YAML; `frontend/vercel.json` parses as JSON.
- Backend suite: **477 passed**, 0 failed (final run after Stages 16–18).
- Frontend: `tsc --noEmit` clean, **212 tests / 31 files passed**, production
  build passed.
- Deployment verification: **22 passed**, 0 failed; session persistence after
  restart: **10 passed**, 0 failed.
- `scripts/migrate_db.py`: schema 6, no pending migrations, idempotent.
- Local API: `/health` 200 and `/ready` 200 with database schema 6 and the
  model loaded.
- Real browser on the built console: login, direct load of `/evaluation`
  (nested-route refresh), upload of `tiny_noise.mp4` and a completed analysis
  session, then sign-out back to `/login`.

Not tested (needs a real deployment):

- Vercel build and domain, Render Blueprint creation, disk mount, TLS and
  cross-site cookies between the two real hosts.
- Docker image build (no Docker daemon here).
- Real webcam permission prompt and real RTSP camera.
- GPU inference (none on this plan).

### First-deploy order

1. Create the Render Blueprint from the repository. Set
   `NEURAL_ADMIN_PASSWORD` and `CORS_ALLOWED_ORIGINS` in the dashboard.
2. Wait for `/health` 200 and `/ready` 200; open `/docs`.
3. Create the Vercel project with root directory `frontend/`; set
   `VITE_API_BASE_URL` and `VITE_WS_BASE_URL` to the Render URL.
4. Put the Vercel production URL into `CORS_ALLOWED_ORIGINS` on Render and
   redeploy the service.
5. Sign in, change the administrator password, delete
   `/var/data/admin_bootstrap.txt` if it was created.
6. Run one sample analysis and confirm the session, preview frames and report.
