"""STAGE 8: honest video/live transport and optional RTSP ingestion.

The live tests post real JPEG frames decoded from a bundled sample, so each
request runs the real pipeline. RTSP tests never open a network stream: they
cover URL redaction, server-side secret resolution and the deployment checks.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import cv2
import pytest
from fastapi.testclient import TestClient

from config.config import load_config
from src.api import live as live_module
from src.api import rtsp as rtsp_api
from src.api import settings as api_settings
from src.api.main import app
from src.ingest import rtsp as rtsp_mod
from src.pipeline import gate_level

REPO = Path(__file__).resolve().parents[1]
ANOMALY = REPO / "samples" / "anomaly_clip.mp4"


@pytest.fixture(autouse=True)
def _isolated_state(tmp_path, monkeypatch):
    monkeypatch.setattr(api_settings.settings, "upload_dir", tmp_path / "uploads")
    cfg = load_config()
    original_db = cfg.paths.db
    cfg.paths.db = tmp_path / "stage8.db"
    live_module.manager.cancel_all()
    rtsp_api.manager.cancel_all()
    try:
        yield tmp_path
    finally:
        live_module.manager.cancel_all()
        rtsp_api.manager.cancel_all()
        cfg.paths.db = original_db


@pytest.fixture()
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def frames() -> list[bytes]:
    capture = cv2.VideoCapture(str(ANOMALY))
    assert capture.isOpened()
    out: list[bytes] = []
    try:
        for _ in range(6):
            ok, bgr = capture.read()
            assert ok
            ok, buf = cv2.imencode(".jpg", bgr,
                                   [int(cv2.IMWRITE_JPEG_QUALITY), 85])
            assert ok
            out.append(buf.tobytes())
    finally:
        capture.release()
    return out


def _open(client: TestClient, profile_id: str | None = None) -> str:
    response = client.post("/api/v1/live/sessions",
                           json={"profile_id": profile_id})
    assert response.status_code == 201, response.text
    return response.json()["session"]["live_id"]


def _post(client: TestClient, live_id: str, payload: bytes, *,
          seq: int | None = None, captured_ms: float | None = None):
    data: dict = {}
    if seq is not None:
        data["frame_seq"] = str(seq)
    if captured_ms is not None:
        data["captured_ts_ms"] = str(captured_ms)
    return client.post(f"/api/v1/live/sessions/{live_id}/frames",
                       files={"frame": ("frame.jpg", payload, "image/jpeg")},
                       data=data)


# -------------------------------------------------------------- live delivery
def test_sequence_gap_is_reported_and_never_hidden(client, frames):
    live_id = _open(client)
    first = _post(client, live_id, frames[0], seq=0,
                  captured_ms=time.time() * 1000 - 40)
    assert first.status_code == 200, first.text
    payload = first.json()
    assert payload["transport"]["frame_seq"] == 0
    assert payload["transport"]["dropped"] == 0

    # Skip sequence 1: the API must count exactly one missing frame.
    second = _post(client, live_id, frames[1], seq=2,
                   captured_ms=time.time() * 1000 - 25)
    transport = second.json()["transport"]
    assert transport["dropped"] == 1
    assert transport["gaps"][-1]["missing"] == 1
    assert transport["latency_ms"] is not None and transport["latency_ms"] >= 0
    assert transport["avg_latency_ms"] is not None
    assert transport["processing_ms"] >= 0

    # A repeated sequence is processed and counted, not discarded.
    third = _post(client, live_id, frames[2], seq=1)
    assert third.status_code == 200
    assert third.json()["transport"]["out_of_order"] == 1

    snapshot = client.get(f"/api/v1/live/sessions/{live_id}").json()["session"]
    assert snapshot["next_frame_seq"] == 3
    assert snapshot["transport"]["received"] == 3
    assert snapshot["transport"]["dropped"] == 1


def test_stop_persists_transport_and_scene_binding(client, frames):
    profile = client.post("/api/v1/scenes", json={
        "scene_type": "banking", "camera_id": "live_test_cam"}).json()["profile"]
    live_id = _open(client, profile["profile_id"])
    for index, frame in enumerate(frames[:3]):
        assert _post(client, live_id, frame, seq=index).status_code == 200

    stopped = client.post(f"/api/v1/live/sessions/{live_id}/stop")
    assert stopped.status_code == 200, stopped.text
    session = stopped.json()["session"]
    assert session["scene_profile_id"] == profile["profile_id"]
    assert session["frames_received"] == 3

    binding = client.get(
        f"/api/v1/sessions/{session['session_id']}/scene-profile")
    assert binding.status_code == 200
    body = binding.json()
    assert body["bound"] is True
    assert body["binding"]["camera_id"] == "live_test_cam"
    # The profile was never calibrated, so strong conclusions are withheld.
    assert "conclusion_gate" in body["binding"]


def test_calibration_gate_caps_irregular_conclusions():
    allowed = {"allowed": True, "status": "calibrated", "version": 2}
    blocked = {"allowed": False, "status": "warming_up", "version": 1,
               "note": "insufficient"}
    assert gate_level("Irregular", allowed) == ("Irregular", False)
    assert gate_level("Irregular", blocked) == ("Suspicious", True)
    assert gate_level("Suspicious", blocked) == ("Suspicious", False)
    # No profile means the original engine behaviour, unchanged.
    assert gate_level("Irregular", None) == ("Irregular", False)


# ---------------------------------------------------------------- RTSP/URLs
def test_rtsp_urls_are_validated_and_passwords_redacted():
    url = "rtsp://operator:s3cret@10.0.0.5:554/stream1?channel=1"
    parsed = rtsp_mod.parse_rtsp_url(url)
    assert parsed["host"] == "10.0.0.5"
    assert parsed["port"] == 554
    assert parsed["username"] == "operator"
    assert parsed["has_password"] is True
    redacted = rtsp_mod.redact_url(url)
    assert "s3cret" not in redacted
    assert "operator:***@10.0.0.5:554/stream1?channel=1" in redacted

    for bad in ("http://example.com/stream", "rtsp://", ""):
        with pytest.raises(rtsp_mod.RtspConfigError):
            rtsp_mod.parse_rtsp_url(bad)


def test_rtsp_camera_alias_resolves_server_side_only(monkeypatch):
    monkeypatch.setenv(
        "RTSP_CAMERA_GATE",
        "rtsp://guard:hunter2@192.0.2.10/stream")
    camera = rtsp_mod.load_camera("gate")
    assert camera.url.endswith("/stream")
    public = camera.public()
    assert "hunter2" not in json.dumps(public)
    assert public["url"].startswith("rtsp://guard:***@")
    assert public["password_exposed"] is False

    monkeypatch.setenv("RTSP_PASSWORD_GATE", "override-pass")
    assert "override-pass" in rtsp_mod.load_camera("gate").url

    listed = rtsp_mod.list_cameras()
    assert any(item["camera_id"] == "gate" for item in listed)
    assert all("hunter2" not in json.dumps(item) for item in listed)
    with pytest.raises(rtsp_mod.RtspConfigError):
        rtsp_mod.load_camera("missing_camera")


def test_rtsp_secrets_file_is_used_and_masked(tmp_path, monkeypatch):
    secrets = tmp_path / "rtsp.json"
    secrets.write_text(json.dumps({"cameras": {
        "vault": {"host": "10.1.1.9", "path": "/cam", "username": "ops",
                  "password": "vault-pass"}}}))
    secrets.chmod(0o600)
    monkeypatch.setenv("NEURAL_RTSP_SECRETS", str(secrets))
    monkeypatch.delenv("RTSP_CAMERA_VAULT", raising=False)
    monkeypatch.delenv("RTSP_PASSWORD_VAULT", raising=False)
    camera = rtsp_mod.load_camera("vault")
    assert "vault-pass" in camera.url
    public = camera.public()
    assert "vault-pass" not in json.dumps(public)
    status = rtsp_mod.secrets_status()
    assert status["exists"] is True


def test_api_reports_rtsp_as_optional_and_hides_credentials(client,
                                                            monkeypatch):
    monkeypatch.setenv("RTSP_CAMERA_DOOR", "rtsp://u:pass@example.test/s")
    response = client.get("/api/v1/rtsp/cameras")
    assert response.status_code == 200
    body = response.json()
    assert body["optional"] is True
    assert "Vercel" in body["deployment_note"]
    assert "u:pass@" not in json.dumps(body)

    system = client.get("/api/v1/system").json()
    assert system["rtsp"]["optional"] is True
    assert "Vercel" in system["rtsp"]["serverless_note"]


def test_rtsp_start_is_refused_with_a_clear_reason(client, monkeypatch):
    monkeypatch.setattr(rtsp_api, "has_rtsp_backend", lambda: False)
    response = client.post("/api/v1/rtsp/sessions", json={"camera_id": "door"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "rtsp_unavailable"
    assert "RTSP" in response.json()["error"]["message"]


def test_rtsp_unknown_camera_is_not_leaked(client, monkeypatch):
    monkeypatch.setattr(rtsp_api, "has_rtsp_backend", lambda: True)
    response = client.post("/api/v1/rtsp/sessions",
                           json={"camera_id": "not_configured"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "rtsp_config"
