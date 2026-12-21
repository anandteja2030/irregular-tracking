"""Stage 16: production security and operations.

Covers HTTPS enforcement, sanitized public readiness, authenticated operator
status, security headers, the error monitor, backups/maintenance and file
protection. Every test uses a temporary database.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from config.config import load_config
from src.api import backups
from src.api.main import app, create_app
from src.api.monitoring import reset_errors

ADMIN_PASSWORD = "admin-correct-horse"


@pytest.fixture()
def temp_db(tmp_path, monkeypatch):
    cfg = load_config()
    original = cfg.paths.db
    cfg.paths.db = tmp_path / "ops.db"
    monkeypatch.setenv("NEURAL_BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.delenv("NEURAL_MAINTENANCE_INTERVAL_HOURS", raising=False)
    reset_errors()
    backups.reset_state()
    try:
        yield cfg.paths.db
    finally:
        cfg.paths.db = original


def _seed_database(path: Path) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS run_stats ("
                     "session TEXT PRIMARY KEY, source TEXT, kind TEXT, "
                     "synthetic INTEGER, frames INTEGER, width INTEGER, "
                     "height INTEGER, fps REAL, wall_s REAL, "
                     "max_frames INTEGER, started_ts TEXT, ended_ts TEXT)")
        conn.execute(
            "INSERT INTO run_stats (session, source, kind, frames, "
            "ended_ts) VALUES ('sess_ok', 'clip.mp4', 'upload', 40, "
            "'2026-12-15T10:00:00+00:00')")
        conn.commit()
    finally:
        conn.close()


# ------------------------------------------------------- public readiness
def test_public_ready_has_no_paths_or_error_text(temp_db, monkeypatch):
    import src.video.object_detector as object_detector
    cfg = load_config()
    monkeypatch.setattr(cfg.detector, "model_dir", Path(temp_db).parent / "none")
    monkeypatch.setattr(object_detector, "_CACHE", {})
    with TestClient(app) as client:
        response = client.get("/ready")
        assert response.status_code == 503
        body = response.json()
        assert body["status"] == "not_ready"
        database = body["checks"]["database"]
        model = body["checks"]["model"]
        assert "path" not in database and "error" not in database
        assert "model_dir" not in model and "error" not in model
        text = response.text
        assert str(temp_db.parent) not in text
        assert "/workspace" not in text
        assert "no_models" not in text


# --------------------------------------------------- authenticated status
def test_status_requires_auth_and_returns_operator_view(temp_db, monkeypatch):
    _seed_database(Path(temp_db))
    monkeypatch.setenv("NEURAL_AUTH_MODE", "on")
    monkeypatch.setenv("NEURAL_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("NEURAL_ADMIN_PASSWORD", ADMIN_PASSWORD)
    monkeypatch.setenv("NEURAL_COOKIE_SECURE", "0")
    monkeypatch.setenv("NEURAL_HTTPS_ONLY", "0")
    fresh = create_app()
    with TestClient(fresh) as client:
        assert client.get("/api/v1/status").status_code == 401
        login = client.post("/api/v1/auth/login",
                            json={"username": "admin",
                                  "password": ADMIN_PASSWORD})
        assert login.status_code == 200, login.text
        response = client.get("/api/v1/status")
        assert response.status_code == 200, response.text
        body = response.json()
        for key in ("backend", "database", "model", "jobs", "cameras",
                    "last_analysis", "storage", "retention", "maintenance",
                    "errors", "security"):
            assert key in body
        assert body["backend"]["ok"] is True
        assert body["database"]["ok"] is True
        assert body["model"]["available"] is True
        assert body["last_analysis"]["session"] == "sess_ok"
        assert body["storage"]["data_dir_writable"] is True
        assert body["security"]["auth_mode"] == "on"
        text = response.text
        assert str(Path(temp_db).parent) not in text
        assert "/workspace" not in text
        assert ADMIN_PASSWORD not in text
        # The console deep link for /status serves the SPA, API clients JSON.
        api_response = client.get("/status", headers={"Accept": "application/json"})
        assert api_response.status_code == 200
        assert "backend" in api_response.json()


def test_status_requires_system_read_permission(temp_db, monkeypatch):
    monkeypatch.setenv("NEURAL_AUTH_MODE", "on")
    monkeypatch.setenv("NEURAL_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("NEURAL_ADMIN_PASSWORD", ADMIN_PASSWORD)
    monkeypatch.setenv("NEURAL_COOKIE_SECURE", "0")
    fresh = create_app()
    with TestClient(fresh) as client:
        assert client.post("/api/v1/auth/login",
                           json={"username": "admin",
                                 "password": ADMIN_PASSWORD}).status_code == 200
        created = client.post(
            "/api/v1/users",
            json={"username": "viewer1", "password": "viewer-pass-123",
                  "role": "viewer"},
            headers={"X-CSRF-Token": client.cookies.get("nc_csrf")})
        assert created.status_code == 201, created.text
        client.post("/api/v1/auth/logout",
                    headers={"X-CSRF-Token": client.cookies.get("nc_csrf")})
        assert client.post("/api/v1/auth/login",
                           json={"username": "viewer1",
                                 "password": "viewer-pass-123"}).status_code == 200
        assert client.get("/api/v1/status").status_code == 200


# ------------------------------------------------------- HTTPS enforcement
def test_https_only_redirects_reads_and_refuses_writes(monkeypatch):
    monkeypatch.setenv("NEURAL_HTTPS_ONLY", "1")
    monkeypatch.setenv("NEURAL_AUTH_MODE", "off")
    fresh = create_app()
    with TestClient(fresh, base_url="http://console.example") as client:
        response = client.get("/api/v1/system?x=1", follow_redirects=False)
        assert response.status_code == 308
        assert response.headers["location"] == "https://console.example/api/v1/system?x=1"
        assert response.headers.get("strict-transport-security")
        write = client.post("/api/v1/auth/login",
                            json={"username": "a", "password": "b"},
                            follow_redirects=False)
        assert write.status_code == 403
        assert write.json()["error"]["code"] == "https_required"
        # Platform health probes stay reachable over plain HTTP.
        assert client.get("/health").status_code == 200
        # Forwarded HTTPS is accepted.
        secure = client.get("/api/v1/system",
                            headers={"X-Forwarded-Proto": "https"})
        assert secure.status_code == 200


# ---------------------------------------------------------- secure headers
def test_production_security_headers_and_csp(temp_db, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://console.example")
    monkeypatch.setenv("NEURAL_AUTH_MODE", "on")
    fresh = create_app()
    with TestClient(fresh, base_url="https://console.example") as client:
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert "camera=(self)" in response.headers["permissions-policy"]
        csp = response.headers["content-security-policy"]
        assert "script-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp
        assert "connect-src" in csp and "https://console.example" in csp
        assert "wss://console.example" in csp
        assert "max-age=31536000" in response.headers["strict-transport-security"]
        assert response.headers.get("x-request-id")


def test_development_has_no_strict_csp(monkeypatch):
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("NEURAL_ENV", raising=False)
    monkeypatch.setenv("NEURAL_AUTH_MODE", "off")
    fresh = create_app()
    with TestClient(fresh) as client:
        response = client.get("/health")
        assert "content-security-policy" not in response.headers


# --------------------------------------------------------- error monitoring
def test_unhandled_error_returns_safe_500_and_is_recorded(temp_db, monkeypatch):
    monkeypatch.setenv("NEURAL_AUTH_MODE", "off")
    monkeypatch.delenv("NEURAL_HTTPS_ONLY", raising=False)
    fresh = create_app()

    async def boom():
        raise RuntimeError(f"secret file {temp_db} password=hunter2")

    from fastapi.routing import APIRoute
    fresh.router.routes.insert(0, APIRoute("/api/v1/_boom", boom,
                                           methods=["GET"]))
    with TestClient(fresh, raise_server_exceptions=False) as client:
        response = client.get("/api/v1/_boom")
        assert response.status_code == 500
        body = response.json()
        assert body["error"]["code"] == "internal_error"
        assert body["error"]["request_id"] == response.headers["x-request-id"]
        assert "Traceback" not in response.text
        assert "secret file" not in response.text
        assert "hunter2" not in response.text
        assert str(temp_db) not in response.text
        status = client.get("/api/v1/status").json()
        assert status["errors"]["total"] >= 1
        assert status["errors"]["recent"][0]["request_id"] == body["error"]["request_id"]
        assert "RuntimeError" in status["errors"]["by_class"]
        assert "hunter2" not in str(status["errors"]["recent"])


# --------------------------------------------------------------- backups
def test_backup_writes_consistent_copy_and_sha256(temp_db, monkeypatch):
    _seed_database(Path(temp_db))
    info = backups.create_backup(reason="test")
    assert info["ok"] is True, info
    target = Path(temp_db).parent / "backups" / info["name"]
    sidecar = target.with_name(target.name + ".sha256")
    assert target.is_file() and sidecar.is_file()
    assert info["sha256"] in sidecar.read_text()
    conn = sqlite3.connect(target)
    try:
        assert conn.execute("SELECT session FROM run_stats").fetchone()[0] == "sess_ok"
    finally:
        conn.close()
    listed = backups.list_backups()
    assert listed[0]["name"] == info["name"]
    assert listed[0]["sha256_present"] is True
    assert (target.stat().st_mode & 0o777) == 0o600


def test_backup_prunes_to_keep_limit_and_maintenance_runs(temp_db, monkeypatch):
    _seed_database(Path(temp_db))
    monkeypatch.setenv("NEURAL_BACKUP_KEEP", "2")
    results = [backups.create_backup(reason="test") for _ in range(3)]
    assert all(item["ok"] for item in results)
    assert len(backups.list_backups()) == 2
    monkeypatch.setenv("NEURAL_BACKUP_INTERVAL_HOURS", "24")
    result = backups.run_maintenance_once(force_backup=True)
    assert result["backup"]["ok"] is True
    state = backups.maintenance_state()
    assert state["backup_count"] == 2
    assert state["last_backup_ts"]
    assert state["last_error"] is None


def test_backup_without_database_reports_failure(temp_db, monkeypatch):
    monkeypatch.setenv("NEURAL_BACKUP_DIR", str(Path(temp_db).parent / "b"))
    info = backups.create_backup()
    assert info["ok"] is False
    assert "does not exist" in info["error"]


def test_database_file_is_owner_only_after_startup(temp_db, monkeypatch):
    monkeypatch.setenv("NEURAL_AUTH_MODE", "on")
    monkeypatch.setenv("NEURAL_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("NEURAL_ADMIN_PASSWORD", ADMIN_PASSWORD)
    monkeypatch.setenv("NEURAL_COOKIE_SECURE", "0")
    with TestClient(create_app()) as client:
        _seed_database(Path(temp_db))
        assert client.get("/health").status_code == 200
    path = Path(temp_db)
    if path.is_file():
        assert (path.stat().st_mode & 0o777) == 0o600


# --------------------------------------------------------- rate limiting
def test_rate_limit_returns_429_with_retry_after(monkeypatch):
    monkeypatch.setenv("NEURAL_AUTH_MODE", "on")
    monkeypatch.delenv("NEURAL_HTTPS_ONLY", raising=False)
    monkeypatch.setenv("NEURAL_RATE_LIMIT_PER_MIN", "10")
    monkeypatch.delenv("NEURAL_API_TOKEN", raising=False)
    fresh = create_app()
    with TestClient(fresh) as client:
        statuses = [client.get("/api/v1/health").status_code for _ in range(12)]
        assert 200 in statuses
        # /health is public but still passes the general rate limiter.
        assert statuses[-1] == 429
        response = client.get("/api/v1/health")
        assert response.status_code == 429
        assert "retry-after" in response.headers
