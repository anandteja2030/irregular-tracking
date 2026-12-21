"""STAGE 11: authentication, roles, CSRF, rate limits and audit.

Every test uses a real SQLite database and the real middleware. Passwords are
never placed in a response or a log assertion; the tests read the stored hash
only to prove it is not the plaintext.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from config.config import load_config
from src.api.main import app
from src.auth import store
from src.auth.passwords import hash_password, verify_password

ADMIN_PASSWORD = "admin-correct-horse"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    cfg = load_config()
    original = cfg.paths.db
    cfg.paths.db = tmp_path / "auth.db"
    monkeypatch.setenv("NEURAL_AUTH_MODE", "on")
    monkeypatch.setenv("NEURAL_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("NEURAL_ADMIN_PASSWORD", ADMIN_PASSWORD)
    monkeypatch.setenv("NEURAL_COOKIE_SECURE", "0")
    monkeypatch.delenv("NEURAL_API_TOKEN", raising=False)
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        cfg.paths.db = original


def _csrf(client: TestClient) -> dict[str, str]:
    token = client.cookies.get("nc_csrf")
    assert token
    return {"X-CSRF-Token": token}


def _login(client: TestClient, username: str = "admin",
           password: str = ADMIN_PASSWORD) -> dict:
    response = client.post("/api/v1/auth/login",
                           json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response.json()


def _create(client: TestClient, username: str, role: str,
            password: str = "operator-pass-123") -> dict:
    response = client.post(
        "/api/v1/users",
        json={"username": username, "password": password, "role": role},
        headers=_csrf(client))
    assert response.status_code == 201, response.text
    return response.json()["user"]


def test_password_hashing_never_stores_plaintext(client):
    _login(client)
    conn = sqlite3.connect(load_config().paths.db)
    try:
        stored = conn.execute(
            "SELECT password_hash FROM users WHERE username = 'admin'"
        ).fetchone()[0]
    finally:
        conn.close()
    assert ADMIN_PASSWORD not in stored
    assert stored.startswith("pbkdf2_sha256$600000$")
    assert verify_password(ADMIN_PASSWORD, stored) is True
    assert verify_password("wrong-password", stored) is False
    assert hash_password("another-password") != hash_password("another-password")


def test_login_sets_httponly_cookie_and_logout_revokes_it(client):
    response = client.post("/api/v1/auth/login",
                           json={"username": "admin",
                                 "password": ADMIN_PASSWORD})
    assert response.status_code == 200
    body = response.json()
    assert body["role"] == "administrator"
    assert "password_hash" not in str(body).lower()
    assert ADMIN_PASSWORD not in str(body)
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert "nc_session=" in cookie and "nc_csrf=" in cookie

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["username"] == "admin"
    assert "footage:read" in me.json()["permissions"]

    logout = client.post("/api/v1/auth/logout", headers=_csrf(client))
    assert logout.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/sessions").status_code == 401


def test_anonymous_requests_are_refused_but_health_is_public(client):
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/auth/status").status_code == 200
    for path in ("/api/v1/sessions", "/api/v1/cameras", "/api/v1/users",
                 "/api/v1/audit", "/api/v1/system"):
        response = client.get(path)
        assert response.status_code == 401, path
        assert response.json()["error"]["code"] == "authentication_required"


def test_csrf_is_required_for_cookie_writes(client):
    _login(client)
    missing = client.post("/api/v1/users", json={
        "username": "nocsrf", "password": "nocsrf-pass-123", "role": "viewer"})
    assert missing.status_code == 403
    assert missing.json()["error"]["code"] == "csrf_failed"
    wrong = client.post("/api/v1/users", json={
        "username": "nocsrf", "password": "nocsrf-pass-123", "role": "viewer"},
        headers={"X-CSRF-Token": "not-the-token"})
    assert wrong.status_code == 403
    created = client.post("/api/v1/users", json={
        "username": "nocsrf", "password": "nocsrf-pass-123", "role": "viewer"},
        headers=_csrf(client))
    assert created.status_code == 201


def test_bearer_token_clients_do_not_need_csrf(client):
    response = client.post("/api/v1/auth/login", json={
        "username": "admin", "password": ADMIN_PASSWORD, "issue_token": True})
    token = response.json()["token"]
    assert "nc_session" not in response.cookies
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post("/api/v1/users", headers=headers, json={
        "username": "api-client", "password": "api-client-pass-1",
        "role": "viewer"})
    assert created.status_code == 201, created.text
    assert client.get("/api/v1/sessions", headers=headers).status_code == 200
    assert client.get("/api/v1/sessions").status_code == 401


def test_roles_are_enforced_on_the_backend(client):
    _login(client)
    _create(client, "viewer1", "viewer")
    _create(client, "operator1", "security_operator")
    _create(client, "auditor1", "auditor")

    client.post("/api/v1/auth/logout", headers=_csrf(client))
    _login(client, "viewer1", "operator-pass-123")
    assert client.get("/api/v1/sessions").status_code == 200
    assert client.get("/api/v1/cameras").status_code == 200
    assert client.get("/api/v1/users").status_code == 403
    assert client.post("/api/v1/cameras", json={"camera_id": "cam_v"},
                       headers=_csrf(client)).status_code == 403
    assert client.post("/api/v1/videos/upload", headers=_csrf(client),
                       files={"file": ("x.mp4", b"not-a-video", "video/mp4")}
                       ).status_code == 403
    assert client.get("/api/v1/audit").status_code == 403

    client.post("/api/v1/auth/logout", headers=_csrf(client))
    _login(client, "operator1", "operator-pass-123")
    assert client.post("/api/v1/cameras", json={"camera_id": "cam_o"},
                       headers=_csrf(client)).status_code == 403
    assert client.get("/api/v1/audit").status_code == 403
    assert client.get("/api/v1/users").status_code == 403
    assert client.get("/api/v1/sessions").status_code == 200

    client.post("/api/v1/auth/logout", headers=_csrf(client))
    _login(client, "auditor1", "operator-pass-123")
    assert client.get("/api/v1/audit").status_code == 200
    assert client.get("/api/v1/sessions").status_code == 200
    assert client.get("/api/v1/users").status_code == 403
    assert client.post("/api/v1/cameras", json={"camera_id": "cam_a"},
                       headers=_csrf(client)).status_code == 403


def test_user_management_protects_the_last_administrator(client):
    _login(client)
    created = _create(client, "second-admin", "administrator")
    assert created["role"] == "administrator"
    duplicate = client.post("/api/v1/users", json={
        "username": "second-admin", "password": "another-pass-123",
        "role": "viewer"}, headers=_csrf(client))
    assert duplicate.status_code == 409
    weak = client.post("/api/v1/users", json={
        "username": "weak", "password": "short", "role": "viewer"},
        headers=_csrf(client))
    assert weak.status_code == 422

    # Demote the second admin, then the first one is the last and is protected.
    assert client.put("/api/v1/users/second-admin",
                      json={"role": "viewer"},
                      headers=_csrf(client)).status_code == 200
    last = client.put("/api/v1/users/admin", json={"role": "viewer"},
                      headers=_csrf(client))
    assert last.status_code == 409
    assert last.json()["error"]["code"] == "last_administrator"
    self_delete = client.delete("/api/v1/users/admin", headers=_csrf(client))
    assert self_delete.status_code == 409

    # A password reset revokes that user's sessions.
    _create(client, "reset-me", "viewer", "reset-me-pass-1")
    other = TestClient(app)
    other.post("/api/v1/auth/login",
               json={"username": "reset-me", "password": "reset-me-pass-1"})
    assert other.get("/api/v1/sessions").status_code == 200
    assert client.put("/api/v1/users/reset-me",
                      json={"password": "new-reset-pass-1"},
                      headers=_csrf(client)).status_code == 200
    assert other.get("/api/v1/sessions").status_code == 401


def test_failed_logins_are_rate_limited_and_audited(client):
    _login(client)
    _create(client, "auditor2", "auditor")
    client.post("/api/v1/auth/logout", headers=_csrf(client))
    for _ in range(5):
        response = client.post("/api/v1/auth/login", json={
            "username": "admin", "password": "wrong-password"})
        assert response.status_code == 401
    limited = client.post("/api/v1/auth/login", json={
        "username": "admin", "password": "wrong-password"})
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "login_rate_limited"
    assert limited.json()["error"]["retry_after_s"] >= 1

    _login(client, "auditor2", "operator-pass-123")
    audit = client.get("/api/v1/audit").json()
    actions = {entry["action"] for entry in audit["entries"]}
    assert "auth.login" in actions
    assert any(entry["actor_user"] == "admin" for entry in audit["entries"])


def test_audit_records_actor_role_action_and_never_passwords(client):
    _login(client)
    _create(client, "audited", "viewer")
    entries = client.get("/api/v1/audit").json()["entries"]
    created = [entry for entry in entries
               if entry["action"] == "users:create"]
    assert created
    assert created[0]["actor_user"] == "admin"
    assert created[0]["actor_role"] == "administrator"
    assert created[0]["method"] == "POST"
    assert created[0]["path"] == "/api/v1/users"
    assert "password" not in str(entries).lower()


def test_secure_cookie_flag_follows_configuration(client, monkeypatch):
    monkeypatch.setenv("NEURAL_COOKIE_SECURE", "1")
    response = client.post("/api/v1/auth/login", json={
        "username": "admin", "password": ADMIN_PASSWORD})
    assert response.status_code == 200
    assert "secure" in response.headers["set-cookie"].lower()


def test_open_mode_returns_a_local_operator(client, monkeypatch):
    monkeypatch.setenv("NEURAL_AUTH_MODE", "off")
    status = client.get("/api/v1/auth/status").json()
    assert status["auth_enabled"] is False
    assert status["user"]["username"] == "local"
    assert "users:manage" in status["permissions"]
    assert client.get("/api/v1/sessions").status_code == 200
