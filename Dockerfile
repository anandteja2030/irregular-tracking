# --- Console build (React + Vite) ---------------------------------------
# Built here so the runtime image contains the finished console and one
# container serves the whole application at $PORT.
FROM node:20-slim AS console
WORKDIR /console
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# Production image: Python 3.12 slim + OpenCV (headless) + FastAPI
FROM python:3.12-slim

# --- System libraries required by OpenCV -------------------------------
# libglib2.0-0: runtime dependency of the opencv wheels (image I/O backends)
# libgl1:       provides libGL.so.1 referenced by some cv2 native paths
# (DL3008: pinning Debian pkg versions breaks builds when the mirror rolls
# point releases; apt lists are purged in the same layer below)
# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libglib2.0-0 \
        libgl1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# --- Dependencies (cached layer) ---------------------------------------
COPY requirements.txt requirements-api.txt ./
RUN pip install --no-cache-dir --disable-pip-version-check \
    -r requirements.txt -r requirements-api.txt

# --- Application -------------------------------------------------------
COPY . .

# The console the API serves: built above, copied in with its hashed assets.
COPY --from=console /console/dist ./frontend/dist

# Directories the app writes to at runtime (see config/config.py:
# PROJECT_ROOT/data and PROJECT_ROOT/output). Created here with the app
# user's ownership so the Compose named volumes inherit correct rights.
RUN useradd --create-home --uid 10001 app \
    && mkdir -p /app/data /app/output \
    && chown -R app:app /app/data /app/output
USER app

# Deployment platform injects PORT (default 8000)
ENV PORT=8000
EXPOSE 8000

# FastAPI liveness probe. Implemented with Python's stdlib so no curl/wget
# needs to be installed in the slim image.
HEALTHCHECK --interval=30s --timeout=6s --start-period=40s --retries=3 \
    CMD python -c "import os,sys,urllib.request as u; p=os.environ.get('PORT','8000'); r=u.urlopen(f'http://127.0.0.1:{p}/health', timeout=5); sys.exit(0 if r.status==200 else 1)"

# API + console: FastAPI serves /api/v1, /health, /ready, /docs and the built SPA.
# Production: one Uvicorn worker (no reload). The job registry, live sessions
# and rate limits are in-process, so multiple workers would not share them.
# --proxy-headers trusts the platform TLS terminator (Render) for HTTPS and
# forwarded client addresses; --log-level follows LOG_LEVEL.
CMD ["sh", "-c", "exec python -m uvicorn src.api.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers --forwarded-allow-ips='*' --log-level ${LOG_LEVEL:-info} --no-use-colors"]