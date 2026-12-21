"""STAGE 7: camera-specific scene profiles and honest calibration.

Every profile is bound to one camera. Calibration is measured for that camera,
versioned, resettable without losing history, and a sufficient calibration is
the only thing that unlocks strong (Irregular) conclusions.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from config.config import load_config
from src.api import repository as repo
from src.api.main import app
from src.profiles import list_profiles
from src.scenes import build_profile, calibration as cal, store
from src.scenes.model import default_profile, validate_profile


@pytest.fixture(autouse=True)
def _isolated_db(tmp_path, monkeypatch):
    cfg = load_config()
    original = cfg.paths.db
    cfg.paths.db = tmp_path / "stage7.db"
    try:
        yield cfg.paths.db
    finally:
        cfg.paths.db = original


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _profile(camera_id: str = "bank_hall_01", scene_type: str = "banking"):
    profile = build_profile(scene_type, camera_id,
                            camera_label="Cash hall", location="Ground floor")
    store.save_profile(profile)
    return profile


# ------------------------------------------------------------------- profiles
def test_four_required_templates_are_served():
    ids = [profile.id for profile in list_profiles()]
    assert ids == ["banking", "college_campus", "restricted_area",
                   "general_security"]


def test_default_profile_is_camera_bound_and_complete():
    profile = default_profile("restricted_area", "perimeter_north")
    assert profile.camera_id == "perimeter_north"
    assert profile.profile_id == "restricted_area__perimeter-north"
    assert profile.zones, "a profile must carry its zone definitions"
    assert profile.allowed_classes
    assert {rule["rule"] for rule in profile.rules} >= {"restricted_entry"}
    assert profile.severity_defaults == {"normal": "informational",
                                        "suspicious": "medium",
                                        "irregular": "high"}
    # Movement and speed are unmeasured until this camera is calibrated.
    assert profile.movement["normal_directions"] == []
    assert profile.speed_distribution["p50"] is None
    assert profile.calibration["status"] == "not_started"
    assert validate_profile(profile) == []


def test_profile_rejects_a_class_outside_the_detector_allow_list():
    with pytest.raises(ValueError, match="allow-list"):
        build_profile("banking", "cam_1", allowed_classes=["weapon"])


def test_one_profile_per_camera_and_camera_identity_is_fixed():
    profile = _profile("cam_a")
    with pytest.raises(ValueError, match="already has profile"):
        store.save_profile(default_profile("college_campus", "cam_a"))
    moved = default_profile("banking", "cam_b")
    moved.profile_id = profile.profile_id
    with pytest.raises(ValueError, match="camera identity"):
        store.save_profile(moved)


# ---------------------------------------------------------------- calibration
def test_calibration_lifecycle_is_gated_and_versioned():
    profile = _profile()
    gate = cal.gate(profile.profile_id)
    assert gate["allowed"] is False
    assert gate["status"] == "not_started"
    assert gate["max_level"] == "Suspicious"

    started = cal.start(profile.profile_id, warmup_seconds=10,
                        min_samples=4, min_tracks=2)
    assert started["calibration"]["version"] == 1
    assert started["gate"]["allowed"] is False

    # Two tracks and four samples: still missing observed seconds.
    partial = cal.add_samples(
        profile.profile_id,
        [{"speed_px_s": 40, "direction_deg": 90, "track_id": "1"},
         {"speed_px_s": 44, "direction_deg": 95, "track_id": "2"},
         {"speed_px_s": 48, "direction_deg": 92, "track_id": "3"},
         {"speed_px_s": 52, "direction_deg": 88, "track_id": "4"}],
        observed_seconds=4.0)
    assert partial["calibration"]["status"] == "warming_up"
    assert partial["gate"]["allowed"] is False
    with pytest.raises(cal.CalibrationError) as excinfo:
        cal.complete(profile.profile_id)
    assert excinfo.value.code == "insufficient_calibration"

    finished = cal.add_samples(profile.profile_id, [], observed_seconds=6.5)
    assert finished["calibration"]["status"] == "calibrated"
    assert finished["gate"]["allowed"] is True
    assert finished["gate"]["max_level"] is None
    stored = store.get_profile(profile.profile_id)
    assert stored.speed_distribution["p50"] is not None
    assert stored.movement["normal_directions"] == [90.0]

    # A reset blocks strong conclusions but keeps the completed version.
    reset = cal.reset(profile.profile_id, "camera moved")
    assert reset["calibration"]["status"] == "reset"
    assert reset["gate"]["allowed"] is False
    history = cal.history(profile.profile_id)
    assert [item["status"] for item in history] == ["reset"]

    # A new start supersedes nothing complete; it becomes version 2.
    restarted = cal.start(profile.profile_id, warmup_seconds=5,
                          min_samples=1, min_tracks=1)
    assert restarted["calibration"]["version"] == 2
    assert restarted["calibration"]["status"] == "warming_up"


def test_restarting_an_unfinished_warmup_marks_it_superseded():
    profile = _profile()
    cal.start(profile.profile_id, warmup_seconds=10, min_samples=5,
              min_tracks=2)
    cal.start(profile.profile_id, warmup_seconds=10, min_samples=5,
              min_tracks=2)
    statuses = [item["status"] for item in cal.history(profile.profile_id)]
    assert statuses == ["warming_up", "superseded"]


def test_import_requires_confirmation_and_never_copies_silently(monkeypatch):
    profile = _profile("cam_import")
    with pytest.raises(cal.CalibrationError) as excinfo:
        cal.import_session_calibration(profile.profile_id, "some_session")
    assert excinfo.value.code == "camera_confirmation_required"

    snapshot = {
        "schema_version": 1,
        "captured_ts": "2026-12-14T10:00:00+00:00",
        "calibration": {
            "ready": True, "n_samples": 120, "n_tracks": 6,
            "observed_seconds": 30.0, "speed_p10": 20.0, "speed_p50": 35.0,
            "speed_p90": 55.0, "speed_mean": 36.0, "speed_std": 8.0,
            "direction_hist": {"E": 0.8, "NE": 0.2},
        },
        "parameters": {},
    }
    monkeypatch.setattr(repo, "read_calibration_snapshot",
                        lambda session: (snapshot, None))
    imported = cal.import_session_calibration(
        profile.profile_id, "session_a", confirm_camera=True)
    assert imported["calibration"]["status"] == "calibrated"
    assert imported["calibration"]["source_session"] == "session_a"
    assert imported["calibration"]["derived_from_session"] is True
    assert imported["gate"]["allowed"] is True
    assert imported["calibration"]["normal_directions"] == [0.0, 45.0]


# ----------------------------------------------------------------------- API
def test_api_creates_lists_updates_and_refuses_duplicate_camera(client):
    templates = client.get("/api/v1/scenes/templates")
    assert templates.status_code == 200
    assert templates.json()["count"] == 4

    created = client.post("/api/v1/scenes", json={
        "scene_type": "college_campus", "camera_id": "gate_east",
        "camera_label": "East gate"})
    assert created.status_code == 201, created.text
    profile_id = created.json()["profile"]["profile_id"]
    assert created.json()["calibration"]["gate"]["allowed"] is False

    duplicate = client.post("/api/v1/scenes", json={
        "scene_type": "banking", "camera_id": "gate_east"})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "camera_profile_exists"

    updated = client.put(f"/api/v1/scenes/{profile_id}",
                         json={"name": "Campus east gate"})
    assert updated.status_code == 200
    assert updated.json()["profile"]["name"] == "Campus east gate"

    listed = client.get("/api/v1/scenes")
    assert listed.json()["count"] == 1
    assert listed.status_code == 200


def test_api_calibration_flow_and_sufficiency_reporting(client):
    profile_id = client.post("/api/v1/scenes", json={
        "scene_type": "general_security", "camera_id": "lobby_01",
    }).json()["profile"]["profile_id"]

    started = client.post(f"/api/v1/scenes/{profile_id}/calibration/start",
                          json={"warmup_seconds": 5, "min_samples": 2,
                                "min_tracks": 1})
    assert started.status_code == 200
    samples = client.post(f"/api/v1/scenes/{profile_id}/calibration/samples",
                          json={"samples": [{"speed_px_s": 12, "direction_deg": 45},
                                            {"speed_px_s": 16, "direction_deg": 50}],
                                "observed_seconds": 5.5,
                                "track_ids": ["t1"]})
    assert samples.status_code == 200, samples.text
    payload = samples.json()
    assert payload["calibration"]["sufficiency"]["label"] == "sufficient"
    assert payload["gate"]["allowed"] is True

    complete = client.post(f"/api/v1/scenes/{profile_id}/calibration/complete")
    assert complete.status_code == 200
    history = client.get(f"/api/v1/scenes/{profile_id}/calibration/history")
    assert history.json()["count"] == 1

    reset = client.post(f"/api/v1/scenes/{profile_id}/calibration/reset",
                        json={"reason": "lens changed"})
    assert reset.status_code == 200
    assert reset.json()["calibration"]["status"] == "reset"
    assert reset.json()["gate"]["allowed"] is False


def test_api_rejects_invalid_samples_and_unknown_profile(client):
    profile_id = client.post("/api/v1/scenes", json={
        "scene_type": "banking", "camera_id": "counter_02"}).json()["profile"]["profile_id"]
    client.post(f"/api/v1/scenes/{profile_id}/calibration/start", json={})
    bad = client.post(f"/api/v1/scenes/{profile_id}/calibration/samples",
                      json={"samples": [{"speed_px_s": -1}]})
    assert bad.status_code == 422
    assert client.get("/api/v1/scenes/nope").status_code == 404
