"""Stage 15 tests: deployment environment wiring, readiness, CORS,
cross-site cookies, WebSocket authentication and SQLite URL handling."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from config.config import DetectorConfig, _resolve_db_path, load_config
from src.api.main import app, create_app
from src.api.origins import allowed_origins, origin_allowed
from src.api.retention import retention_config, retention_days
from src.api.settings import ApiSettings
from src.auth import store

ADMIN_PASSWORD = "admin-correct-horse"


# ------------------------------------------------------------ env wiring
def test_database_url_accepts_sqlite_and_refuses_postgres(tmp_path, monkeypatch):
    monkeypatch.delenv("NEURAL_DB_PATH", raising=False)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:////{tmp_path}/prod.db")
    # sqlite:////tmp/x/prod.db -> /tmp/x/prod.db
    assert _resolve_db_path(tmp_path).as_posix().endswith("/prod.db")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///relative.db")
    assert _resolve_db_path(tmp_path) == Path("relative.db")
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@host/db")
    with pytest.raises(RuntimeError) as excinfo:
        _resolve_db_path(tmp_path)
    assert "SQLite only" in str(excinfo.value)
    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.setenv("NEURAL_DB_PATH", str(tmp_path / "plain.db"))
    assert _resolve_db_path(tmp_path) == tmp_path / "plain.db"


def test_storage_model_and_retention_env_aliases(monkeypatch, tmp_path):
    monkeypatch.setenv("UPLOAD_DIRECTORY", str(tmp_path / "uploads"))
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "32")
    settings = ApiSettings()
    assert settings.upload_dir == tmp_path / "uploads"
    assert settings.max_upload_bytes == 32 * 1024 * 1024
    monkeypatch.setenv("MODEL_PATH", str(tmp_path / "models"))
    assert DetectorConfig().model_dir == tmp_path / "models"
    monkeypatch.setenv("VIDEO_RETENTION_DAYS", "7")
    assert retention_days() == 7
    assert retention_config()["session_variable"] == "VIDEO_RETENTION_DAYS"


def test_cors_origins_come_from_cors_allowed_origins(monkeypatch):
    monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)
    monkeypatch.delenv("NEURAL_ALLOWED_ORIGINS", raising=False)
    assert "http://localhost:5173" in allowed_origins()
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS",
                       "https://console.example, https://preview.example/")
    assert allowed_origins() == ["https://console.example",
                                 "https://preview.example"]
    assert origin_allowed("https://console.example") is True
    assert origin_allowed("https://console.example.evil.test") is False
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "*")
    assert origin_allowed("https://anything.example") is True


def test_production_cors_allows_credentials_and_exact_origin(monkeypatch):
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://console.example")
    configured = create_app()
    with TestClient(configured) as client:
        preflight = client.options(
            "/api/v1/auth/status",
            headers={"Origin": "https://console.example",
                     "Access-Control-Request-Method": "GET"})
        assert preflight.status_code == 200
        assert preflight.headers.get("access-control-allow-origin") == \
            "https://console.example"
        assert preflight.headers.get("access-control-allow-credentials") == "true"
        denied = client.options(
            "/api/v1/auth/status",
            headers={"Origin": "https://evil.example",
                     "Access-Control-Request-Method": "GET"})
        assert denied.headers.get("access-control-allow-origin") is None


# ------------------------------------------------------------- cookies
def test_cookie_samesite_follows_production_and_cors(monkeypatch):
    for name in ("NEURAL_COOKIE_SECURE", "NEURAL_COOKIE_SAMESITE",
                 "CORS_ALLOWED_ORIGINS", "NEURAL_ALLOWED_ORIGINS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("NEURAL_ENV", raising=False)
    assert store.cookie_secure() is True
    assert store.cookie_samesite() == "lax"
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://console.example")
    assert store.cookie_samesite() == "none"
    # SameSite=None is never emitted without Secure.
    monkeypatch.setenv("NEURAL_COOKIE_SECURE", "0")
    monkeypatch.setenv("NEURAL_COOKIE_SAMESITE", "none")
    assert store.cookie_samesite() == "lax"


@pytest.fixture()
def auth_client(tmp_path, monkeypatch):
    cfg = load_config()
    original = cfg.paths.db
    cfg.paths.db = tmp_path / "deploy_auth.db"
    monkeypatch.setenv("NEURAL_AUTH_MODE", "on")
    monkeypatch.setenv("NEURAL_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("NEURAL_ADMIN_PASSWORD", ADMIN_PASSWORD)
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("NEURAL_ENV", raising=False)
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://console.example")
    monkeypatch.setenv("NEURAL_COOKIE_SECURE", "1")
    monkeypatch.setenv("NEURAL_COOKIE_SAMESITE", "none")
    try:
        # create_app reads CORS_ALLOWED_ORIGINS at construction time.
        with TestClient(create_app()) as client:
            yield client
    finally:
        cfg.paths.db = original


def test_cross_site_login_sets_samesite_none_secure_cookies(auth_client):
    response = auth_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": ADMIN_PASSWORD},
        headers={"Origin": "https://console.example"})
    assert response.status_code == 200, response.text
    cookies = response.headers.get_list("set-cookie")
    joined = " ; ".join(cookies).lower()
    assert "samesite=none" in joined
    assert "secure" in joined
    assert "httponly" in joined
    assert response.headers.get("access-control-allow-origin") == \
        "https://console.example"
    assert response.headers.get("access-control-allow-credentials") == "true"


def test_websocket_requires_session_and_allowed_origin(auth_client):
    # Anonymous handshake is refused before accept (code 4401).
    with pytest.raises(WebSocketDisconnect) as anon:
        with auth_client.websocket_connect("/api/v1/jobs/job_missing/ws"):
            pass
    assert anon.value.code == 4401

    login = auth_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": ADMIN_PASSWORD})
    assert login.status_code == 200
    session_cookie = auth_client.cookies.get("nc_session")
    assert session_cookie

    # A foreign Origin is refused even with a valid session cookie.
    with pytest.raises(WebSocketDisconnect) as foreign:
        with auth_client.websocket_connect(
                "/api/v1/jobs/job_missing/ws",
                headers={"Origin": "https://evil.example",
                         "Cookie": f"nc_session={session_cookie}"}):
            pass
    assert foreign.value.code == 4403

    # Authenticated + allowed Origin reaches the route (missing job -> 4404).
    with auth_client.websocket_connect(
            "/api/v1/jobs/job_missing/ws",
            headers={"Origin": "https://console.example",
                     "Cookie": f"nc_session={session_cookie}"}) as ws:
        with pytest.raises(WebSocketDisconnect) as accepted:
            ws.receive_json()
    assert accepted.value.code == 4404


# ------------------------------------------------------------- readiness
def test_health_and_model_readiness_are_separate():
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        ready = client.get("/ready")
        assert ready.status_code == 200, ready.text
        body = ready.json()
        assert body["status"] == "ready"
        assert body["checks"]["database"]["ok"] is True
        assert body["checks"]["database"]["pending"] == []
        model = body["checks"]["model"]
        assert model["available"] is True
        assert model["load_ms"] is not None
        assert model["backend"] in ("cpu", "cuda", "opencl")
        assert model["input_size"] > 0


def test_readiness_fails_when_model_files_are_missing(tmp_path, monkeypatch):
    import src.video.object_detector as object_detector
    cfg = load_config()
    monkeypatch.setattr(cfg.detector, "model_dir", tmp_path / "no_models")
    monkeypatch.setattr(object_detector, "_CACHE", {})
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200          # process is alive
        ready = client.get("/ready")
        assert ready.status_code == 503
        body = ready.json()
        assert body["status"] == "not_ready"
        assert body["checks"]["model"]["available"] is False
        assert body["checks"]["model"]["reason"]
        assert "error" not in body["checks"]["model"]
        assert body["checks"]["database"]["ok"] is True
