"""Stage B/C/D: zones, lifecycle, movement rules, evidence, episodes, API."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from config.config import load_config
from src.analysis.episodes import EpisodeGrouper
from src.analysis.evidence import build_evidence
from src.analysis.features import TrajectoryStats
from src.analysis.logger import ResultLogger
from src.anomaly.rules import RuleEngine
from src.api.main import app
from src.zones import (Zone, ZoneEventTracker, delete_zone, get_zone,
                       list_zones, load_enabled_zones, upsert_zone)
from src.zones.model import legacy_zone


@pytest.fixture()
def db(tmp_path, monkeypatch):
    path = tmp_path / "zones.db"
    monkeypatch.setattr(load_config().paths, "db", path)
    return path


# ------------------------------------------------------------------- model
def test_rect_and_polygon_containment():
    rect = Zone.from_dict({"name": "vault", "type": "restricted",
                           "rect": [0.1, 0.1, 0.5, 0.5]})
    assert rect.contains((320, 180), (1000, 1000))
    assert not rect.contains((900, 900), (1000, 1000))

    poly = Zone.from_dict({"name": "yard", "type": "restricted",
                           "polygon": [[0.1, 0.1], [0.9, 0.1], [0.5, 0.9]]})
    assert poly.contains((500, 300), (1000, 1000))
    assert not poly.contains((100, 900), (1000, 1000))
    # A point on an edge is inside, not lost to rounding.
    assert poly.contains((500, 100), (1000, 1000))


def test_zone_validation_rejects_bad_geometry_and_type():
    with pytest.raises(ValueError):
        Zone.from_dict({"name": "x", "type": "nope",
                        "rect": [0, 0, 1, 1]})
    with pytest.raises(ValueError):
        Zone.from_dict({"name": "x", "polygon": [[0, 0], [1, 1]]})
    with pytest.raises(ValueError):
        Zone.from_dict({"name": "x", "rect": [0, 0, 0, 1]})
    with pytest.raises(ValueError):
        Zone.from_dict({"name": "x", "rect": [0, 0, 2, 1]})


def test_restricted_type_sets_the_flag_and_class_gate():
    zone = Zone.from_dict({"name": "server", "type": "restricted",
                           "allowed_classes": ["person"],
                           "rect": [0, 0, 1, 1]})
    assert zone.restricted is True
    assert zone.class_allowed("person") is True
    assert zone.class_allowed("suitcase") is False
    assert zone.class_allowed(None) is None


def test_legacy_config_zone_converts_without_restriction():
    zone = legacy_zone({"name": "old", "x1": 0, "y1": 0, "x2": 1, "y2": 1})
    assert zone.zone_type == "monitoring"
    assert zone.restricted is False


# ------------------------------------------------------------------ events
def _zone(**kw):
    data = {"name": "vault", "type": "restricted", "severity": "critical",
            "dwell_seconds": 0.3, "rect": [0.0, 0.0, 1.0, 1.0]}
    data.update(kw)
    return Zone.from_dict(data)


def test_entry_fires_once_and_dwell_fires_once():
    tracker = ZoneEventTracker([_zone()], miss_tolerance_frames=2)
    events = []
    for frame in range(6):
        events += tracker.update(1, (10, 10), frame, 10.0, (100, 100),
                                 class_name="person")
    kinds = [e["type"] for e in events]
    assert kinds.count("zone_entry") == 1
    assert kinds.count("zone_dwell") == 1
    assert events[0]["zone_name"] == "vault"
    assert events[0]["restricted"] is True


def test_exit_waits_for_miss_tolerance_and_finalize_closes_eof():
    tracker = ZoneEventTracker([_zone()], miss_tolerance_frames=2)
    tracker.update(1, (10, 10), 0, 10.0, (100, 100))
    # Two unseen frames are absorbed; the third closes the presence.
    assert tracker.tick(1, 10.0) == []
    assert tracker.tick(2, 10.0) == []
    exits = tracker.tick(3, 10.0)
    assert [e["type"] for e in exits] == ["zone_exit"]
    assert exits[0]["reason"] == "missed"

    tracker.update(2, (10, 10), 10, 10.0, (100, 100))
    eof = tracker.finalize(20, 10.0)
    assert [e["type"] for e in eof] == ["zone_exit"]
    assert eof[0]["reason"] == "end_of_video"


def test_repeat_entry_is_counted_and_flagged():
    tracker = ZoneEventTracker([_zone()], miss_tolerance_frames=0,
                               repeat_window_s=60)
    tracker.update(1, (10, 10), 0, 10.0, (100, 100))
    tracker.update(1, (500, 500), 1, 10.0, (100, 100))   # outside
    events = tracker.update(1, (10, 10), 2, 10.0, (100, 100))
    kinds = [e["type"] for e in events]
    assert "zone_entry" in kinds and "zone_repeat_entry" in kinds
    assert events[0]["entries"] == 2


# ------------------------------------------------------------------- rules
def _traj(**kw):
    base = dict(track_id=1, n_points=20, n_seconds=4.0,
                mean_speed_px_s=100.0, max_speed_px_s=150.0,
                path_length_px=400.0, net_displacement_px=10.0,
                straightness=0.1, direction_hist={"E": 10},
                dwell_seconds=4.0, start=(0, 0), end=(10, 10),
                bbox_extent=(200, 200))
    base.update(kw)
    return TrajectoryStats(**base)


def test_zone_policy_rules_and_class_gate():
    engine = RuleEngine()
    ctx = [{"zone_name": "vault", "zone_type": "restricted",
            "restricted": True, "severity_score": 1.0, "dwell_s": 0.0,
            "threshold_s": 0.0, "entries": 1, "class_allowed": None,
            "just_entered": True}]
    names = [s.rule for s in engine.rule_zone_policy(ctx)]
    assert "restricted_entry" in names

    blocked = [dict(ctx[0], class_allowed=False)]
    assert engine.rule_zone_policy(blocked) == []


def test_staff_only_and_excessive_dwell_rules():
    engine = RuleEngine()
    ctx = [{"zone_name": "counter", "zone_type": "staff_only",
            "restricted": True, "severity_score": 0.75, "dwell_s": 5.0,
            "threshold_s": 3.0, "entries": 1, "class_allowed": True,
            "just_entered": False}]
    names = [s.rule for s in engine.rule_zone_policy(ctx)]
    assert "staff_only_presence" in names
    assert "excessive_dwell" in names


def test_movement_rules_fire_on_their_positive_cases():
    engine = RuleEngine()
    assert engine.rule_sudden_stop(
        type("S", (), {"speed_px_s": 0.0})(), _traj(stop_seconds=2.0))
    assert engine.rule_repeated_passage(_traj(revisit_ratio=0.6))
    assert engine.rule_circular_motion(
        _traj(turn_total_deg=720.0, straightness=0.2))
    assert engine.rule_close_proximity(20.0)
    assert engine.rule_close_proximity(200.0) == []


# ---------------------------------------------------------------- evidence
def test_evidence_fields_trace_to_real_values():
    entry = {"frame_idx": 12, "track_id": 3, "level": "Irregular",
             "speed_px_s": 180.0, "direction_deg": 90.0,
             "fused_score": 0.9, "rule_score": 0.8, "ml_score": 0.7,
             "scene_score": 0.6, "class_name": "person", "color": "red",
             "shape": "circle", "confidence": 0.8,
             "rules": [{"rule": "excessive_speed", "severity": 0.9,
                        "description": "speed 180 px/s is 3x p90"}]}
    ev = build_evidence(entry, session="s1", camera="cam-1",
                        scene_stats=None, zones=[])
    assert ev["camera"] == "cam-1"
    assert ev["object"]["track_id"] == 3
    assert ev["measurements"][0]["measured"] == 180.0
    assert ev["measurements"][0]["expected"] is None      # no baseline
    assert ev["severity"] == "critical"
    assert ev["recommended_action"]
    assert ev["reason"].startswith("speed 180")


def test_evidence_uses_scene_baseline_when_ready():
    class Stats:
        ready = True
        speed_p90 = 60.0

    ev = build_evidence({"frame_idx": 1, "track_id": 0, "level": "Suspicious",
                         "speed_px_s": 90.0, "rules": []},
                        session="s", camera="c", scene_stats=Stats())
    assert ev["measurements"][0]["expected"] == 60.0
    assert ev["expected"]["scene_ready"] is True


# ---------------------------------------------------------------- episodes
def test_episodes_group_consecutive_rows_and_split_on_gap():
    grouper = EpisodeGrouper(gap_frames=5)
    first = grouper.assign(1, 0, "Suspicious")
    assert grouper.assign(1, 3, "Irregular") == first
    assert grouper.assign(1, 20, "Suspicious") != first
    assert grouper.assign(2, 21, "Normal") is None


# ------------------------------------------------------------- persistence
def test_zone_events_evidence_and_review_roundtrip(db):
    log = ResultLogger(db, session="s1")
    try:
        log.log_run({"session": "s1", "source": "x", "kind": "sample",
                     "synthetic": True, "frames": 10, "width": 100,
                     "height": 100, "fps": 10.0, "wall_s": 1.0,
                     "max_frames": None, "started_ts": "2026-01-01T00:00:00",
                     "ended_ts": "2026-01-01T00:00:01"})
        log.log_event(2, {"track_id": 1, "level": "Irregular",
                          "fused_score": 0.9, "rules": []})
        log.log_zone_events("s1", [{"type": "zone_entry", "zone_id": "v",
                                    "zone_name": "vault", "track_id": 1,
                                    "frame_idx": 2, "ts_s": 0.2,
                                    "dwell_s": 0.0, "severity": "critical"}])
        log.log_evidence("s1", [{"frame": 2, "track_id": 1,
                                 "severity": "high", "reason": "x"}])
        review = log.upsert_review("s1", 2, 1, "confirm", "checked", "op")
        assert review["status"] == "confirm"
        assert log.review_for("s1", 2, 1)["note"] == "checked"
        assert log.evidence_for("s1", 2, 1)["reason"] == "x"
        assert log.zone_events("s1")[0]["zone_name"] == "vault"
        assert log.track_end_reason("s1", 1) is None
    finally:
        log.close()


def test_zone_store_roundtrip_and_legacy_fallback(db):
    zone = _zone(name="vault", rect=[0.1, 0.1, 0.4, 0.4])
    upsert_zone(zone)
    assert get_zone(zone.id).name == "vault"
    assert [z.id for z in list_zones()] == [zone.id]
    assert [z.id for z in load_enabled_zones()] == [zone.id]
    assert delete_zone(zone.id) is True
    assert list_zones() == []


# --------------------------------------------------------------------- API
def test_zone_crud_api(db):
    client = TestClient(app)
    body = {"name": "vault", "type": "restricted", "severity": "critical",
            "dwell_seconds": 5, "rect": [0.1, 0.1, 0.4, 0.4],
            "allowed_classes": ["person"]}
    created = client.post("/api/v1/zones", json=body)
    assert created.status_code == 201, created.text
    zone_id = created.json()["zone"]["id"]
    assert client.get("/api/v1/zones").json()["count"] == 1

    updated = client.put(f"/api/v1/zones/{zone_id}",
                         json={**body, "dwell_seconds": 9})
    assert updated.status_code == 200
    assert updated.json()["zone"]["dwell_seconds"] == 9

    bad = client.post("/api/v1/zones", json={**body, "name": "bad",
                                             "rect": [0, 0, 0, 1]})
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "zone_invalid"

    assert client.delete(f"/api/v1/zones/{zone_id}").status_code == 200
    assert client.delete(f"/api/v1/zones/{zone_id}").status_code == 404


def test_anomaly_detail_exposes_evidence_and_review(db):
    log = ResultLogger(db, session="s1")
    try:
        log.log_run({"session": "s1", "source": "x", "kind": "sample",
                     "synthetic": True, "frames": 10, "width": 100,
                     "height": 100, "fps": 10.0, "wall_s": 1.0,
                     "max_frames": None, "started_ts": "2026-01-01T00:00:00",
                     "ended_ts": "2026-01-01T00:00:01"})
        log.log_event(2, {"track_id": 1, "level": "Irregular",
                          "fused_score": 0.9, "why": "speed"})
        log.log_evidence("s1", [{"frame": 2, "track_id": 1,
                                 "severity": "high", "reason": "speed"}])
    finally:
        log.close()
    client = TestClient(app)
    detail = client.get("/api/v1/sessions/s1/anomalies/1")
    assert detail.status_code == 200, detail.text
    assert detail.json()["structured_evidence"]["reason"] == "speed"
    assert detail.json()["review"] is None

    reviewed = client.post("/api/v1/sessions/s1/anomalies/1/review",
                           json={"status": "false_positive", "note": "bag"})
    assert reviewed.status_code == 200
    assert reviewed.json()["review"]["status"] == "false_positive"
    assert client.get("/api/v1/sessions/s1/anomalies/1").json()["review"][
        "note"] == "bag"

    bad = client.post("/api/v1/sessions/s1/anomalies/1/review",
                      json={"status": "maybe"})
    assert bad.status_code == 422


def test_zone_events_endpoint(db):
    log = ResultLogger(db, session="s1")
    try:
        log.log_run({"session": "s1", "source": "x", "kind": "sample",
                     "synthetic": True, "frames": 10, "width": 100,
                     "height": 100, "fps": 10.0, "wall_s": 1.0,
                     "max_frames": None, "started_ts": "2026-01-01T00:00:00",
                     "ended_ts": "2026-01-01T00:00:01"})
        log.log_zone_events("s1", [{"type": "zone_entry", "zone_id": "v",
                                    "zone_name": "vault", "track_id": 1,
                                    "frame_idx": 2, "ts_s": 0.2,
                                    "dwell_s": 0.0, "severity": "critical"}])
    finally:
        log.close()
    client = TestClient(app)
    body = client.get("/api/v1/sessions/s1/zone-events").json()
    assert body["count"] == 1
    assert body["events"][0]["zone_name"] == "vault"


def test_profile_apply_sets_zone_defaults(db):
    client = TestClient(app)
    applied = client.post("/api/v1/project/profiles/banking/apply")
    assert applied.status_code == 200
    assert applied.json()["active_profile"] == "banking"
    assert client.get("/api/v1/project/profiles/active").json()[
        "active_profile"] == "banking"
    # A zone created without policy inherits the banking vault defaults.
    created = client.post("/api/v1/zones", json={
        "name": "vault", "type": "restricted",
        "rect": [0.1, 0.1, 0.3, 0.3]})
    assert created.status_code == 201, created.text
    assert created.json()["zone"]["severity"] == "critical"
    assert created.json()["zone"]["dwell_seconds"] == 5.0


def test_token_gate_and_audit(db, monkeypatch):
    monkeypatch.setenv("NEURAL_API_TOKEN", "secret-token")
    from src.api.main import create_app
    secured = create_app()
    client = TestClient(secured)
    denied = client.post("/api/v1/zones", json={
        "name": "x", "rect": [0, 0, 1, 1]})
    assert denied.status_code == 401
    assert denied.json()["error"]["code"] == "unauthorized"
    allowed = client.post("/api/v1/zones", headers={
        "Authorization": "Bearer secret-token", "X-Operator": "alice"},
        json={"name": "x", "rect": [0, 0, 1, 1]})
    assert allowed.status_code == 201, allowed.text
    audit = client.get("/api/v1/admin/audit").json()
    assert any(row["actor"] == "alice" for row in audit["entries"])


def test_retention_purges_old_sessions(db):
    log = ResultLogger(db, session="old")
    try:
        old = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat(
            timespec="seconds")
        log.log_run({"session": "old", "source": "x", "kind": "sample",
                     "synthetic": True, "frames": 1, "width": 10,
                     "height": 10, "fps": 1.0, "wall_s": 1.0,
                     "max_frames": None, "started_ts": old, "ended_ts": old})
    finally:
        log.close()
    from src.api.retention import purge_expired_sessions
    result = purge_expired_sessions(1)
    assert "old" in result["deleted"]


def test_custom_zone_type_access_rules_and_cooldown_validation():
    custom = Zone.from_dict({"name": "custom", "type": "custom",
                             "rect": [0.1, 0.1, 0.2, 0.2]})
    assert custom.zone_type == "custom"
    with pytest.raises(ValueError):
        Zone.from_dict({"name": "bad", "access_rule": "class",
                        "rect": [0, 0, 1, 1]})
    with pytest.raises(ValueError):
        Zone.from_dict({"name": "bad", "cooldown_seconds": -1,
                        "rect": [0, 0, 1, 1]})

    role = Zone.from_dict({
        "name": "office", "type": "staff_only", "access_rule": "role",
        "allowed_roles": ["guard"], "rect": [0, 0, 1, 1]})
    # No role source: the system says unverified, never unauthorized.
    assert role.access_verdict("person")["verdict"] == "role_not_verified"
    assert role.access_verdict("person", role="guard")["authorized"] is True
    assert role.access_verdict("person", role="visitor")["verdict"] == \
        "role_not_allowed"


def test_overlapping_zones_emit_independent_events():
    a = _zone(name="inner", rect=[0.0, 0.0, 0.6, 0.6])
    b = _zone(name="outer", rect=[0.0, 0.0, 1.0, 1.0])
    tracker = ZoneEventTracker([a, b])
    events = tracker.update(1, (10, 10), 0, 10.0, (100, 100))
    assert [e["type"] for e in events].count("zone_entry") == 2
    assert {e["zone_name"] for e in events} == {"inner", "outer"}
    assert len(tracker.context(1, 0, 10.0)) == 2


def test_zone_alert_cooldown_suppresses_repeats_but_keeps_lifecycle():
    zone = _zone(name="vault", dwell_seconds=0.2, cooldown_seconds=5.0)
    tracker = ZoneEventTracker([zone])
    tracker.update(1, (10, 10), 0, 10.0, (100, 100))
    tracker.update(1, (500, 500), 1, 10.0, (100, 100))
    first = tracker.update(1, (10, 10), 2, 10.0, (100, 100))
    assert "zone_repeat_entry" in [e["type"] for e in first]
    tracker.update(1, (500, 500), 3, 10.0, (100, 100))
    second = tracker.update(1, (10, 10), 4, 10.0, (100, 100))
    # The first repeat alerts; a second repeat inside the cooldown stays quiet.
    assert "zone_repeat_entry" not in [e["type"] for e in second]
    # The lifecycle event is never suppressed.
    assert "zone_entry" in [e["type"] for e in second]


def test_entry_and_exit_rules_control_alert_flags():
    zone = Zone.from_dict({
        "name": "quiet", "type": "entry", "rect": [0, 0, 1, 1],
        "entry_rules": {"alert": False}, "exit_rules": {"alert": False}})
    tracker = ZoneEventTracker([zone])
    entry = tracker.update(1, (10, 10), 0, 10.0, (100, 100))
    assert entry[0]["type"] == "zone_entry" and entry[0]["alert"] is False
    exit_event = tracker.finalize(1, 10.0)[0]
    assert exit_event["type"] == "zone_exit" and exit_event["alert"] is False


def test_different_dwell_thresholds_per_zone():
    fast = _zone(name="fast", rect=[0.0, 0.0, 0.5, 1.0], dwell_seconds=0.5)
    slow = _zone(name="slow", rect=[0.0, 0.0, 1.0, 1.0], dwell_seconds=2.0)
    tracker = ZoneEventTracker([fast, slow])
    events = tracker.update(1, (10, 50), 0, 10.0, (100, 100))
    assert not [e for e in events if e["type"] == "zone_dwell"]
    for frame in range(1, 31):
        events += tracker.update(1, (10, 50), frame, 10.0, (100, 100))
        if frame == 10:
            names = {e["zone_name"] for e in events
                     if e["type"] == "zone_dwell"}
            assert names == {"fast"}
    names = {e["zone_name"] for e in events if e["type"] == "zone_dwell"}
    assert names == {"fast", "slow"}


def test_multiple_zones_transition_between_them():
    left = _zone(name="left", rect=[0.0, 0.0, 0.4, 1.0])
    right = _zone(name="right", rect=[0.6, 0.0, 1.0, 1.0])
    tracker = ZoneEventTracker([left, right])
    tracker.update(1, (20, 50), 0, 10.0, (100, 100))
    events = tracker.update(1, (20, 50), 1, 10.0, (100, 100))
    assert events == []
    move = tracker.update(1, (80, 50), 2, 10.0, (100, 100))
    kinds = [(e["type"], e["zone_name"]) for e in move]
    assert ("zone_exit", "left") in kinds
    assert ("zone_entry", "right") in kinds
    assert len(tracker.context(1, 2, 10.0)) == 1


def test_rule_cooldown_limits_repeated_dwell_signals():
    engine = RuleEngine()
    ctx = [{"zone_name": "vault", "zone_id": "vault", "zone_type": "restricted",
            "restricted": True, "severity_score": 1.0, "dwell_s": 9.0,
            "threshold_s": 5.0, "entries": 1, "class_allowed": None,
            "access": {"rule": "none", "verdict": "not_configured"},
            "just_entered": False, "entry_alert": True,
            "cooldown_s": 5.0, "frame_idx": 100, "fps": 10.0}]
    first = [s.rule for s in engine.rule_zone_policy(ctx, track_id=1)]
    assert "excessive_dwell" in first
    assert engine.rule_zone_policy(ctx, track_id=1) == []
    later = [{**ctx[0], "frame_idx": 200}]
    assert "excessive_dwell" in [s.rule for s in
                                 engine.rule_zone_policy(later, track_id=1)]


def test_zone_camera_filter_and_store_persistence(db):
    a = upsert_zone(_zone(name="a", camera="cam-a", rect=[0, 0, 0.5, 0.5]))
    b = upsert_zone(_zone(name="b", camera="cam-b", rect=[0, 0, 0.5, 0.5]))
    shared = upsert_zone(_zone(name="shared", camera="",
                               rect=[0.5, 0.5, 1, 1]))
    assert {z.id for z in list_zones(camera="cam-a")} == {a.id, shared.id}
    assert {z.id for z in list_zones(camera="cam-b")} == {b.id, shared.id}
    assert {z.id for z in load_enabled_zones(camera="cam-a")} == \
        {a.id, shared.id}
    # A new connection (process restart) reads the same zones.
    assert {z.id for z in list_zones(db, camera="cam-b")} == {b.id, shared.id}


def test_zone_timestamps_are_preserved_on_update(db):
    zone = upsert_zone(_zone(name="vault", rect=[0, 0, 0.5, 0.5]))
    created = zone.created_ts
    zone.name = "vault-renamed"
    zone.dwell_seconds = 12
    updated = upsert_zone(zone)
    assert updated.created_ts == created
    assert updated.updated_ts is not None
    assert get_zone(zone.id).dwell_seconds == 12


def test_profiles_include_the_named_example_zones():
    banking = {z.name for z in __import__(
        "src.profiles", fromlist=["get_profile"]).get_profile("banking").zones}
    assert {"entrance", "waiting_area", "cash_counter", "teller_counter",
            "staff_office", "secure_room"} <= banking
    college = {z.name for z in __import__(
        "src.profiles", fromlist=["get_profile"]).get_profile(
            "college_campus").zones}
    assert {"main_gate", "classroom_area", "laboratory", "library",
            "hostel_common", "parking_area", "staff_room"} <= college
    restricted = {z.name for z in __import__(
        "src.profiles", fromlist=["get_profile"]).get_profile(
            "restricted_area").zones}
    assert {"server_room", "lab_restricted", "staff_office",
            "secure_storage", "restricted_entrance"} <= restricted


def test_zone_overlay_draws_rectangle_and_polygon():
    import numpy as np
    from src.ui.visualization import draw_zone_models
    frame = np.zeros((100, 200, 3), np.uint8)
    rect = _zone(name="rect", rect=[0.1, 0.1, 0.5, 0.5])
    poly = Zone.from_dict({"name": "poly", "type": "restricted",
                           "polygon": [[0.2, 0.2], [0.8, 0.2], [0.5, 0.8]]})
    out = draw_zone_models(frame, [rect, poly])
    assert out.shape == frame.shape
    assert int(out.sum()) > 0


def test_console_deep_link_serves_shell_but_api_returns_json():
    index = Path("frontend/dist/index.html")
    if not index.is_file():
        pytest.skip("console build is absent")
    client = TestClient(app)
    shell = client.get("/zones", headers={"Accept": "text/html"})
    assert shell.status_code == 200
    assert "text/html" in shell.headers["content-type"]
    api = client.get("/zones")
    assert api.status_code == 200
    assert "zones" in api.json()


def test_rtsp_validation_and_redaction():
    from src.video.rtsp import probe_rtsp, redact_url, validate_rtsp_url
    assert validate_rtsp_url("rtsp://cam.local/stream")
    with pytest.raises(ValueError):
        validate_rtsp_url("http://cam.local/stream")
    with pytest.raises(ValueError):
        validate_rtsp_url("rtsp://")
    assert redact_url("rtsp://user:pass@cam.local:554/live") == \
        "rtsp://cam.local:554/live"
    bad = probe_rtsp("http://cam.local")
    assert bad["valid"] is False and "rtsp" in bad["error"]
