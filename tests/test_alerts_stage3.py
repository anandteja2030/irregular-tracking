"""Stage 3: structured evidence, explanations, episodes and review."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from config.config import load_config
from src.analysis.alerts import AlertTracker
from src.analysis.evidence import build_evidence
from src.analysis.logger import ResultLogger
from src.api.main import app

REQUIRED_ALERT_FIELDS = {
    "alert_id", "session", "camera", "track_id", "object_class",
    "object_confidence", "start_ts", "start_frame", "event_type", "severity",
    "classification", "observed_behavior", "expected_behavior",
    "evidence_measurements", "applicable_rule", "scene_profile",
    "anomaly_score", "model_confidence", "explanation",
    "recommended_action", "review_status", "created_ts", "end_frame",
    "end_ts", "repeated_count", "status",
}


class Stats:
    ready = True
    speed_p90 = 60.0
    n_samples = 40
    dominant_directions = ["east"]


def entry(frame=30, rule="excessive_dwell", level="Suspicious", **kw):
    data = {
        "frame_idx": frame, "track_id": 14, "level": level,
        "class_name": "person", "color": "blue", "shape": "rectangle",
        "confidence": 0.8, "speed_px_s": 15.0, "direction_deg": 10.0,
        "fused_score": 0.55, "rule_score": 0.5, "ml_score": 0.2,
        "scene_score": 0.1,
        "rules": [{"rule": rule, "severity": 0.5,
                   "description": f"measured {rule}"}],
        "zones": [{"zone_id": "vault", "zone_name": "bank entrance",
                   "dwell_s": 95.0, "threshold_s": 45.0,
                   "severity": "critical"}],
        "zone_id": "vault", "why": "measured dwell",
    }
    data.update(kw)
    return data


@pytest.fixture()
def db(tmp_path, monkeypatch):
    path = tmp_path / "alerts.db"
    monkeypatch.setattr(load_config().paths, "db", path)
    return path


def test_alert_has_every_required_field_and_real_explanation():
    item = entry()
    evidence = build_evidence(item, session="s1",
                              camera="Bank entrance camera",
                              scene_stats=Stats(), zones=item["zones"])
    alert = AlertTracker().observe(item, evidence, fps=10.0)
    assert REQUIRED_ALERT_FIELDS <= set(alert)
    assert alert["alert_id"] == "AL00001"
    assert alert["session"] == "s1"
    assert alert["camera"] == "Bank entrance camera"
    assert alert["track_id"] == 14
    assert alert["object_class"] == "person"
    assert alert["object_confidence"] == 0.8
    assert alert["classification"] == "Suspicious"
    assert alert["severity"] == "critical"
    assert alert["anomaly_score"] == 0.55
    assert alert["applicable_rule"] == "excessive_dwell"
    assert alert["review_status"] == "unreviewed"
    assert alert["start_frame"] == alert["end_frame"] == 30
    assert alert["repeated_count"] == 1

    text = alert["explanation"]
    assert "Object: Person" in text
    assert "Track ID: 14" in text
    assert "Camera: Bank entrance camera" in text
    assert "Event: Prolonged dwell" in text
    assert "95.0" in text and "45.0" in text and "50.0" in text
    assert "Classification: Suspicious" in text
    assert "Recommended action:" in text
    assert "not probabilities" in alert["confidence_note"]
    assert alert["model_confidence"]["detector_confidence"] == 0.8
    assert alert["model_confidence"]["uncertainty"] == 0.2


def test_episode_suppression_updates_one_alert_and_splits_incidents():
    tracker = AlertTracker(max_gap_s=2.0, cooldown_s=3.0)
    alerts = []
    for frame in range(20):
        item = entry(frame=frame)
        ev = build_evidence(item, session="s1", camera="cam")
        alerts.append(tracker.observe(item, ev, fps=10.0))
    tracker.finalize()
    assert len(tracker.alerts) == 1
    only = alerts[0]
    assert only["repeated_count"] == 20
    assert only["start_frame"] == 0 and only["end_frame"] == 19
    assert only["duration_s"] == 1.9
    assert only["status"] == "closed"
    assert all(a["alert_id"] == "AL00001" for a in alerts)

    # Another track is a separate incident.
    other = entry(frame=20, track_id=15)
    ev = build_evidence(other, session="s1", camera="cam")
    second = tracker.observe(other, ev, fps=10.0)
    assert second["alert_id"] != only["alert_id"]

    # A different behaviour on the same track is also separate.
    moved = entry(frame=21, rule="direction_against_flow")
    ev = build_evidence(moved, session="s1", camera="cam")
    third = tracker.observe(moved, ev, fps=10.0)
    assert third["alert_id"] not in {only["alert_id"], second["alert_id"]}

    # The same behaviour again inside the cooldown is suppressed.
    again = entry(frame=22)
    ev = build_evidence(again, session="s1", camera="cam")
    assert tracker.observe(again, ev, fps=10.0)["alert_id"] == "AL00001"


def test_alert_persistence_and_review_api(db):
    item = entry(frame=7, level="Irregular", fused_score=0.75)
    evidence = build_evidence(item, session="s1", camera="cam-1",
                              scene_stats=Stats(), zones=item["zones"])
    alert = AlertTracker().observe(item, evidence, fps=10.0)
    alert = dict(alert, status="closed")
    log = ResultLogger(db, session="s1")
    try:
        log.log_run({"session": "s1", "source": "x", "kind": "sample",
                     "synthetic": True, "frames": 10, "width": 100,
                     "height": 100, "fps": 10.0, "wall_s": 1.0,
                     "max_frames": None, "started_ts": "2026-01-01T00:00:00",
                     "ended_ts": "2026-01-01T00:00:01"})
        log.log_event(7, {**item, "alert_id": alert["alert_id"]})
        assert log.log_alerts("s1", [alert]) == 1
        assert log.alert_for("s1", alert["alert_id"])["alert_id"] == \
            alert["alert_id"]
    finally:
        log.close()

    client = TestClient(app)
    listed = client.get("/api/v1/sessions/s1/alerts")
    assert listed.status_code == 200, listed.text
    assert listed.json()["count"] == 1
    assert listed.json()["alerts"][0]["alert_id"] == "AL00001"
    detail = client.get("/api/v1/sessions/s1/alerts/AL00001")
    assert detail.status_code == 200
    assert detail.json()["applicable_rule"] == "excessive_dwell"
    assert detail.json()["review_status"] == "unreviewed"

    reviewed = client.post("/api/v1/sessions/s1/alerts/AL00001/review",
                           json={"status": "confirmed", "note": "checked",
                                 "reviewer": "operator-1"})
    assert reviewed.status_code == 200, reviewed.text
    body = reviewed.json()
    assert body["review"]["status"] == "confirmed"
    assert body["ai_classification"] == "Irregular"
    assert body["alert"]["classification"] == "Irregular"
    assert body["alert"]["review_status"] == "confirmed"

    resolved = client.post("/api/v1/sessions/s1/alerts/AL00001/review",
                           json={"status": "resolved"})
    assert resolved.status_code == 200
    assert resolved.json()["review"]["status"] == "resolved"
    assert resolved.json()["review"]["note"] is None

    bad = client.post("/api/v1/sessions/s1/alerts/AL00001/review",
                      json={"status": "maybe"})
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "invalid_review_status"
    assert client.get("/api/v1/sessions/s1/alerts/AL99999").status_code == 404

    # The anomaly detail carries the same grouped alert beside the event.
    anomaly = client.get("/api/v1/sessions/s1/anomalies/1")
    assert anomaly.status_code == 200
    assert anomaly.json()["alert"]["alert_id"] == "AL00001"


def test_direction_explanation_uses_learned_baseline_and_real_heading():
    item = entry(rule="direction_against_flow", direction_deg=250.0,
                 zones=[], zone_id=None)
    evidence = build_evidence(item, session="s1", camera="Hall camera",
                              scene_stats=Stats())
    alert = AlertTracker().observe(item, evidence, fps=10.0)
    text = alert["explanation"]
    assert "Event: Unusual direction" in text
    assert ("Expected: The calibrated scene baseline has dominant movement "
            "direction(s): east.") in text
    assert "Measured heading 250.0 degrees" in text
    assert "east" in text
    # The dwell example must not leak into a direction alert.
    assert "95.0" not in text and "45.0" not in text
    assert alert["expected"]["dominant_directions"] == ["east"]


@pytest.mark.parametrize("rule_score,level,expected", [
    (0.95, "Suspicious", "critical"),
    (0.75, "Suspicious", "high"),
    (0.5, "Suspicious", "medium"),
    # A Suspicious classification has a medium floor; low needs a Normal row.
    (0.2, "Normal", "low"),
])
def test_severity_follows_rule_score(rule_score, level, expected):
    item = entry(level=level, zones=[], zone_id=None,
                 rules=[{"rule": "excessive_speed", "severity": rule_score,
                         "description": "measured speed"}])
    evidence = build_evidence(item, session="s1", camera="cam")
    assert evidence["severity"] == expected


def test_normal_observation_has_informational_severity():
    item = entry(level="Normal", rules=[], zones=[], zone_id=None)
    evidence = build_evidence(item, session="s1", camera="cam")
    assert evidence["severity"] == "informational"


def test_alert_type_follows_the_strongest_rule():
    item = entry(zones=[], zone_id=None, rules=[
        {"rule": "loitering", "severity": 0.4,
         "description": "stayed in a small area"},
        {"rule": "repeated_passage", "severity": 1.0,
         "description": "revisited 77% of its own path cells"},
    ])
    evidence = build_evidence(item, session="s1", camera="cam")
    alert = AlertTracker().observe(item, evidence, fps=10.0)
    assert alert["event_type"] == "movement"
    assert alert["applicable_rule"] == "repeated_passage"
    assert "Event: Unusual movement inside a zone" in alert["explanation"]
    assert "revisited 77%" in alert["observed_behavior"]
    rule_measure = [m for m in alert["evidence_measurements"]
                    if m["type"] == "rule_severity"]
    assert rule_measure and rule_measure[0]["measured"] == 1.0
    assert rule_measure[0]["rule"] == "repeated_passage"


def test_repeat_after_cooldown_is_a_separate_incident():
    tracker = AlertTracker(max_gap_s=1.0, cooldown_s=1.0)
    first = entry(frame=0)
    ev = build_evidence(first, session="s1", camera="cam")
    one = tracker.observe(first, ev, fps=10.0)
    later = entry(frame=20)
    ev = build_evidence(later, session="s1", camera="cam")
    two = tracker.observe(later, ev, fps=10.0)
    assert one["alert_id"] != two["alert_id"]
    assert len(tracker.alerts) == 2


def test_review_filters_and_ai_result_survive_resave(db):
    tracker = AlertTracker(max_gap_s=0.0, cooldown_s=0.0)
    first = entry(frame=1)
    ev1 = build_evidence(first, session="s1", camera="cam")
    one = tracker.observe(first, ev1, fps=10.0)
    second = entry(frame=2, track_id=15, rule="excessive_speed",
                   level="Irregular", fused_score=0.8)
    ev2 = build_evidence(second, session="s1", camera="cam")
    two = tracker.observe(second, ev2, fps=10.0)

    log = ResultLogger(db, session="s1")
    try:
        log.log_run({"session": "s1", "source": "x", "kind": "sample",
                     "synthetic": True, "frames": 10, "width": 100,
                     "height": 100, "fps": 10.0, "wall_s": 1.0,
                     "max_frames": None, "started_ts": "2026-01-01T00:00:00",
                     "ended_ts": "2026-01-01T00:00:01"})
        log.log_alerts("s1", [one, two])
        review = log.upsert_alert_review("s1", one["alert_id"],
                                         "false_alert", "wrong track", "op-1")
        assert review["status"] == "false_alert"
        # Saving the AI result again must not clear the human decision.
        log.log_alerts("s1", [dict(one, status="closed"),
                              dict(two, status="closed")])
        kept = log.alert_for("s1", one["alert_id"])
        assert kept["review_status"] == "false_alert"
        assert kept["review"]["note"] == "wrong track"
        assert kept["classification"] == "Suspicious"
    finally:
        log.close()

    client = TestClient(app)
    filtered = client.get("/api/v1/sessions/s1/alerts",
                          params={"review_status": "false_alert"})
    assert filtered.status_code == 200, filtered.text
    assert filtered.json()["count"] == 1
    assert filtered.json()["alerts"][0]["alert_id"] == one["alert_id"]
    assert filtered.json()["alerts"][0]["classification"] == "Suspicious"

    irregular = client.get("/api/v1/sessions/s1/alerts",
                           params={"severity": "Irregular"})
    assert irregular.json()["count"] == 1
    assert irregular.json()["alerts"][0]["alert_id"] == two["alert_id"]

    clean = client.get("/api/v1/sessions/s1/alerts",
                       params={"review_status": "confirmed"})
    assert clean.json()["count"] == 0


def test_resave_replaces_stale_alerts_and_keeps_review(db):
    tracker = AlertTracker(max_gap_s=0.0, cooldown_s=0.0)
    first = entry(frame=1)
    one = tracker.observe(first, build_evidence(first, session="s1",
                                                camera="cam"), fps=10.0)
    second = entry(frame=2, track_id=15, rule="excessive_speed")
    two = tracker.observe(second, build_evidence(second, session="s1",
                                                 camera="cam"), fps=10.0)
    log = ResultLogger(db, session="s1")
    try:
        log.log_run({"session": "s1", "source": "x", "kind": "sample",
                     "synthetic": True, "frames": 10, "width": 100,
                     "height": 100, "fps": 10.0, "wall_s": 1.0,
                     "max_frames": None, "started_ts": "2026-01-01T00:00:00",
                     "ended_ts": "2026-01-01T00:00:01"})
        log.log_evidence("s1", [{"frame": 1, "track_id": 14}])
        log.log_alerts("s1", [one, two])
        log.upsert_alert_review("s1", one["alert_id"], "needs_review",
                                "second look", "op-2")
        # A re-save clears the episodes of the old run, so an alert that the
        # new run did not produce cannot linger.
        assert log.clear_session_alerts("s1") == 2
        assert log.clear_session_evidence("s1") == 1
        log.log_alerts("s1", [dict(one, status="closed")])
        assert [a["alert_id"] for a in log.alerts("s1")] == [one["alert_id"]]
        assert log.alert_for("s1", two["alert_id"]) is None
        kept = log.alert_for("s1", one["alert_id"])
        assert kept["review_status"] == "needs_review"
        assert kept["review"]["reviewer"] == "op-2"
        assert log.evidence_for("s1", 1, 14) is None
    finally:
        log.close()


def test_anomaly_review_accepts_resolved(db):
    log = ResultLogger(db, session="s2")
    try:
        log.log_event(1, {"track_id": 1, "level": "Suspicious",
                          "fused_score": 0.6})
    finally:
        log.close()
    client = TestClient(app)
    out = client.post("/api/v1/sessions/s2/anomalies/1/review",
                      json={"status": "resolved", "note": "closed"})
    assert out.status_code == 200
    assert out.json()["review"]["status"] == "resolved"
