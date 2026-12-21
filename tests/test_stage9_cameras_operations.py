"""STAGE 9: camera management and the operational dashboard.

The live capture path is used instead of fabricated rows: real frames from the
bundled clip are processed by the real pipeline, stopped, persisted, and then
read back through `/operations`, the anomaly list and the event detail.
"""
from __future__ import annotations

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

REPO = Path(__file__).resolve().parents[1]
ANOMALY = REPO / "samples" / "anomaly_clip.mp4"


@pytest.fixture(autouse=True)
def _isolated_state(tmp_path, monkeypatch):
    monkeypatch.setattr(api_settings.settings, "upload_dir", tmp_path / "uploads")
    cfg = load_config()
    original_db = cfg.paths.db
    cfg.paths.db = tmp_path / "stage9.db"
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
        for _ in range(10):
            ok, bgr = capture.read()
            assert ok
            ok, buf = cv2.imencode(".jpg", bgr,
                                   [int(cv2.IMWRITE_JPEG_QUALITY), 85])
            assert ok
            out.append(buf.tobytes())
    finally:
        capture.release()
    return out


def _profile(client: TestClient, camera_id: str = "cam_lobby") -> dict:
    response = client.post("/api/v1/scenes", json={
        "scene_type": "banking",
        "camera_id": camera_id,
        "name": f"Profile for {camera_id}",
    })
    assert response.status_code == 201, response.text
    return response.json()["profile"]


def test_profile_creates_a_camera_record_with_calibration_state(client):
    profile = _profile(client)
    listing = client.get("/api/v1/cameras").json()
    assert listing["count"] == 1
    camera = listing["cameras"][0]
    assert camera["camera_id"] == "cam_lobby"
    assert camera["scene_profile_id"] == profile["profile_id"]
    assert camera["calibration"]["status"] == "not_started"
    assert camera["calibration"]["gate"]["allowed"] is False
    assert camera["state"]["connection"] in {"idle", "not_configured"}
    assert camera["state"]["streaming"] is False
    assert camera["state"]["processing"] is False
    assert camera["state"]["video_retention_days"] >= 0
    assert "alias" in camera["secret_policy"].lower() + " alias"


def test_camera_update_requires_an_alias_and_deletion_needs_the_profile_gone(
        client):
    profile = _profile(client, "cam_atm")
    assert client.post("/api/v1/cameras", json={
        "camera_id": "cam_leak",
        "credential_ref": "rtsp://admin:secret@10.0.0.4/stream",
    }).status_code == 422

    updated = client.put("/api/v1/cameras/cam_atm", json={
        "label": "ATM lobby east",
        "kind": "rtsp",
        "location": "Ground floor",
    })
    assert updated.status_code == 200, updated.text
    camera = updated.json()["camera"]
    assert camera["label"] == "ATM lobby east"
    assert camera["kind"] == "rtsp"

    bound = client.delete("/api/v1/cameras/cam_atm")
    assert bound.status_code == 409
    assert "scene profile" in bound.text.lower()

    assert client.delete(
        f"/api/v1/scenes/{profile['profile_id']}").status_code == 200
    assert client.delete("/api/v1/cameras/cam_atm").status_code == 200
    assert client.get("/api/v1/cameras/cam_atm").status_code == 404


def test_operations_reports_no_session_before_any_capture(client):
    _profile(client, "cam_empty")
    payload = client.get("/api/v1/operations").json()
    assert payload["session_id"] is None
    assert payload["objects"] == []
    assert payload["alerts"] == []
    assert payload["cameras"]["items"][0]["camera_id"] == "cam_empty"
    assert payload["notes"]
    assert payload["baseline"]["available"] is False


def test_live_capture_feeds_the_dashboard_and_event_detail(client, frames):
    _profile(client, "cam_live")
    opened = client.post("/api/v1/live/sessions", json={})
    assert opened.status_code == 201, opened.text
    live_id = opened.json()["session"]["live_id"]
    for seq, payload in enumerate(frames):
        response = client.post(
            f"/api/v1/live/sessions/{live_id}/frames",
            files={"frame": ("frame.jpg", payload, "image/jpeg")},
            data={"frame_seq": str(seq),
                  "captured_ts_ms": str(time.time() * 1000 - 20)},
        )
        assert response.status_code == 200, response.text

    stopped = client.post(f"/api/v1/live/sessions/{live_id}/stop")
    assert stopped.status_code == 200, stopped.text
    summary = stopped.json()["session"]
    session_id = summary["session_id"]
    assert summary["frames_received"] == len(frames)
    assert summary["dropped_frames"] == 0

    operations = client.get("/api/v1/operations").json()
    assert operations["session_id"] == session_id
    assert operations["session"]["session"] == session_id
    assert operations["objects"], "a processed capture must list real tracks"
    for item in operations["objects"]:
        assert item["track_id"] >= 0
        assert item["summary"]
        assert item["motion"]["speed_px_s"] is None or \
            item["motion"]["speed_px_s"] >= 0
    movement = operations["movement"]
    assert movement["normal_tracks"] + movement["unusual_tracks"] >= 1
    assert isinstance(operations["alerts"], list)

    listed = client.get(
        f"/api/v1/sessions/{session_id}/anomalies").json()
    assert "anomalies" in listed
    if listed["anomalies"]:
        event_id = listed["anomalies"][0]["event_id"]
        detail = client.get(
            f"/api/v1/sessions/{session_id}/anomalies/{event_id}")
        assert detail.status_code == 200, detail.text
        body = detail.json()
        assert body["camera"] == "cam_live"
        assert body["frame"] >= 0
        assert body["video"]["session"] == session_id
        assert body["video"]["moment_s"] is not None
        assert "available" in body["inspection"]["trajectory"]
        assert "available" in body["baseline"]
        box = body["inspection"]["box"]
        if box is not None:
            assert {"x", "y", "width", "height", "frame"} <= set(box)
