"""Alert episodes: one alert per ongoing incident, not one per frame.

The pipeline still scores every observation. This module turns consecutive
elevated observations of the same behaviour on the same track into one alert
episode:

* a continuing behaviour updates the open episode (end frame, count, peak
  score) instead of creating a new alert;
* a short detector gap does not split an incident;
* a different behaviour, another track, or a gap longer than the cooldown
  starts a new alert;
* a repeat of the same behaviour inside the cooldown is suppressed (the
  previous episode is extended), so a brief re-detection does not duplicate
  the alert.

An episode has no invented values. Its explanation is generated from the
measurements that produced it: rule descriptions, zone dwell and threshold,
scene baseline and fused/rule/ML/scene scores.
"""
from __future__ import annotations

from datetime import datetime, timezone

# A behaviour that disappears for longer than this is a new incident.
DEFAULT_MAX_GAP_S = 15.0
# Minimum time before the same behaviour on the same track can alert again.
DEFAULT_COOLDOWN_S = 30.0

LEVELS = ("Normal", "Suspicious", "Irregular")

_FAMILIES = {
    "excessive_dwell": "dwell", "zone_dwell": "dwell",
    "loitering": "dwell", "staff_only_presence": "dwell",
    "repeated_entry": "repeat_entry",
    "restricted_entry": "restricted_entry",
    "zone_access_violation": "access",
    "direction_against_flow": "direction",
    "erratic_heading": "direction",
    "zone_unusual_movement": "movement",
    "circular_motion": "movement", "repeated_passage": "movement",
    "sudden_stop": "movement", "sudden_acceleration": "movement",
    "excessive_speed": "speed",
    "close_proximity": "proximity",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def event_family(entry: dict) -> str:
    """Coarse behaviour class used to keep separate incidents separate.

    The strongest rule decides the family, so the alert type matches the rule
    shown as observed behaviour and applicable rule.
    """
    rules = entry.get("rules") or []
    if rules:
        top = max(rules, key=lambda r: float(r.get("severity") or 0.0))
        family = _FAMILIES.get(str(top.get("rule")))
        if family:
            return family
    return "fused"


def primary_rule(entry: dict) -> str | None:
    rules = entry.get("rules") or []
    if not rules:
        return None
    return str(max(rules, key=lambda r: float(r.get("severity") or 0.0))
               .get("rule"))


def _zone_name(entry: dict) -> str | None:
    for zone in entry.get("zones") or []:
        if zone.get("zone_name"):
            return str(zone["zone_name"])
    return entry.get("in_zone")


def _object_label(entry: dict) -> str:
    name = entry.get("class_name")
    if name:
        return str(name).replace("_", " ").title()
    colour = entry.get("color")
    shape = entry.get("shape")
    if colour or shape:
        return " ".join(x for x in (colour, shape) if x).title()
    return "Unclassified object"


def observed_behavior(entry: dict, evidence: dict) -> str:
    """What the system measured, from the rule or the fused score."""
    rules = entry.get("rules") or []
    if rules:
        top = max(rules, key=lambda r: float(r.get("severity") or 0.0))
        return str(top.get("description") or top.get("rule"))
    level = entry.get("level") or "Normal"
    return (f"The fused anomaly score reached {float(entry.get('fused_score') or 0):.2f} "
            f"({level}).")


def expected_behavior(entry: dict, evidence: dict) -> str:
    """The configured or learned baseline this observation departed from."""
    zones = entry.get("zones") or []
    expected = evidence.get("expected") or {}
    if zones:
        zone = zones[0]
        threshold = zone.get("threshold_s")
        if threshold is not None and threshold > 0:
            return (f"The configured dwell threshold for zone "
                    f"'{zone.get('zone_name')}' is {float(threshold):.1f} seconds.")
    dominant = expected.get("dominant_directions") or []
    if expected.get("scene_ready") and dominant and \
            event_family(entry) == "direction":
        return ("The calibrated scene baseline has dominant movement "
                f"direction(s): {', '.join(str(d) for d in dominant)}.")
    if expected.get("scene_ready") and expected.get("speed_p90_px_s") is not None:
        return (f"The calibrated scene baseline has a speed envelope of "
                f"p90 {float(expected['speed_p90_px_s']):.0f} px/s.")
    return ("No calibrated scene baseline or zone threshold was available; "
            "the expected behaviour is not asserted.")


def evidence_text(entry: dict, evidence: dict) -> str:
    """The measured difference that supports the alert, in plain words."""
    zones = entry.get("zones") or []
    if zones:
        zone = zones[0]
        dwell = zone.get("dwell_s")
        threshold = zone.get("threshold_s")
        if dwell is not None and threshold:
            over = float(dwell) - float(threshold)
            if over >= 0:
                return (f"Measured dwell time exceeded the configured threshold "
                        f"by {over:.1f} seconds ({float(dwell):.1f} s measured, "
                        f"{float(threshold):.1f} s configured).")
    rules = entry.get("rules") or []
    if rules and event_family(entry) == "direction":
        expected = evidence.get("expected") or {}
        dominant = expected.get("dominant_directions") or []
        heading = entry.get("direction_deg")
        if dominant and heading is not None:
            return (f"Measured heading {float(heading):.1f} degrees against "
                    "the learned dominant direction(s) "
                    f"{', '.join(str(d) for d in dominant)}.")
    if rules:
        top = max(rules, key=lambda r: float(r.get("severity") or 0.0))
        return (f"Rule '{top.get('rule')}' measured severity "
                f"{float(top.get('severity') or 0):.2f}: {top.get('description')}.")
    return (f"Fused score {float(entry.get('fused_score') or 0):.2f}; rule "
            f"{float(entry.get('rule_score') or 0):.2f}, ML "
            f"{float(entry.get('ml_score') or 0):.2f}, scene "
            f"{float(entry.get('scene_score') or 0):.2f}.")


def event_label(entry: dict) -> str:
    return {
        "dwell": "Prolonged dwell",
        "repeat_entry": "Repeated entry",
        "restricted_entry": "Restricted-zone entry",
        "access": "Configured access-rule violation",
        "direction": "Unusual direction",
        "movement": "Unusual movement inside a zone",
        "speed": "Excessive speed",
        "proximity": "Close proximity",
        "fused": "Fused anomaly",
    }.get(event_family(entry), "Anomaly")


def explanation_lines(entry: dict, evidence: dict, alert_id: str) -> list[str]:
    label = event_label(entry)
    camera = evidence.get("camera") or "not configured"
    return [
        f"Alert: {alert_id}",
        f"Object: {_object_label(entry)}",
        f"Track ID: {int(entry.get('track_id') or 0)}",
        f"Camera: {camera}",
        f"Event: {label}",
        f"Observed: {observed_behavior(entry, evidence)}",
        f"Expected: {expected_behavior(entry, evidence)}",
        f"Evidence: {evidence_text(entry, evidence)}",
        f"Classification: {entry.get('level') or 'Suspicious'}",
        f"Recommended action: {evidence.get('recommended_action')}",
    ]


def build_explanation(entry: dict, evidence: dict, alert_id: str) -> str:
    return "\n".join(explanation_lines(entry, evidence, alert_id))


class AlertTracker:
    """Groups elevated observations into durable alert episodes."""

    def __init__(self, max_gap_s: float = DEFAULT_MAX_GAP_S,
                 cooldown_s: float = DEFAULT_COOLDOWN_S):
        self.max_gap_s = max(0.0, float(max_gap_s))
        self.cooldown_s = max(0.0, float(cooldown_s))
        self._active: dict[tuple[int, str, str], dict] = {}
        self._last: dict[tuple[int, str, str], dict] = {}
        self._count = 0
        self.alerts: dict[str, dict] = {}

    @staticmethod
    def _key(entry: dict) -> tuple[int, str, str]:
        return (int(entry.get("track_id") or 0),
                str(entry.get("zone_id") or _zone_name(entry) or ""),
                event_family(entry))

    def _new(self, entry: dict, evidence: dict, frame_idx: int,
             fps: float) -> dict:
        self._count += 1
        alert_id = f"AL{self._count:05d}"
        now = _now()
        record = {
            "alert_id": alert_id,
            "session": evidence.get("session"),
            "camera": evidence.get("camera"),
            "track_id": int(entry.get("track_id") or 0),
            "zone_id": entry.get("zone_id") or _zone_name(entry) or "",
            "object_class": entry.get("class_name"),
            "object_confidence": entry.get("confidence"),
            "event_type": event_family(entry),
            "applicable_rule": primary_rule(entry),
            "severity": evidence.get("severity"),
            "severity_score": evidence.get("severity_score"),
            "classification": entry.get("level"),
            "anomaly_score": entry.get("fused_score"),
            "rule_score": entry.get("rule_score"),
            "ml_score": entry.get("ml_score"),
            "scene_score": entry.get("scene_score"),
            "observed_behavior": observed_behavior(entry, evidence),
            "expected_behavior": expected_behavior(entry, evidence),
            "evidence_summary": evidence_text(entry, evidence),
            "recommended_action": evidence.get("recommended_action"),
            "evidence_measurements": evidence.get("measurements") or [],
            "scene_profile": evidence.get("scene_profile") or {},
            "observed": evidence.get("observed") or {},
            "expected": evidence.get("expected") or {},
            "model_confidence": evidence.get("model_confidence") or {},
            "confidence_note": evidence.get("confidence_note"),
            "start_frame": int(frame_idx),
            "end_frame": int(frame_idx),
            "start_ts": evidence.get("ts_utc") or now,
            "end_ts": evidence.get("ts_utc") or now,
            "start_s": round(frame_idx / max(fps, 1e-6), 3),
            "end_s": round(frame_idx / max(fps, 1e-6), 3),
            "duration_s": 0.0,
            "repeated_count": 1,
            "peak_score": entry.get("fused_score"),
            "review_status": "unreviewed",
            "status": "open",
            "created_ts": now,
            "updated_ts": now,
        }
        record["explanation"] = build_explanation(entry, evidence, alert_id)
        record["explanation_lines"] = explanation_lines(entry, evidence,
                                                        alert_id)
        self.alerts[alert_id] = record
        self._active[self._key(entry)] = record
        return record

    def _extend(self, record: dict, entry: dict, evidence: dict,
                frame_idx: int, fps: float) -> dict:
        record["end_frame"] = int(frame_idx)
        record["end_s"] = round(frame_idx / max(fps, 1e-6), 3)
        record["end_ts"] = evidence.get("ts_utc") or _now()
        record["updated_ts"] = _now()
        record["duration_s"] = round(record["end_s"] - record["start_s"], 3)
        record["repeated_count"] = int(record["repeated_count"]) + 1
        score = entry.get("fused_score")
        if score is not None and (record.get("peak_score") is None
                                  or score > record["peak_score"]):
            record["peak_score"] = score
        return record

    def observe(self, entry: dict, evidence: dict,
                fps: float) -> dict | None:
        """Record one elevated observation; return its alert episode."""
        level = entry.get("level")
        if level == "Normal":
            # A normal observation closes the incident only after the gap
            # window; the caller's next elevated frame decides continuation.
            return None
        frame_idx = int(entry.get("frame_idx") or 0)
        key = self._key(entry)
        active = self._active.get(key)
        if active is not None:
            gap_s = (frame_idx - int(active["end_frame"])) / max(fps, 1e-6)
            if gap_s <= self.max_gap_s:
                return self._extend(active, entry, evidence, frame_idx, fps)
            active["status"] = "closed"
            self._last[key] = active
            self._active.pop(key, None)
        else:
            previous = self._last.get(key)
            if previous is not None:
                gap_s = (frame_idx - int(previous["end_frame"])) / max(fps, 1e-6)
                if gap_s <= self.cooldown_s:
                    # Same behaviour again inside the cooldown is the same
                    # incident, not a second alert.
                    self._active[key] = previous
                    previous["status"] = "open"
                    return self._extend(previous, entry, evidence,
                                        frame_idx, fps)
        return self._new(entry, evidence, frame_idx, fps)

    def finalize(self) -> list[dict]:
        for key, record in list(self._active.items()):
            record["status"] = "closed"
            self._last[key] = record
        self._active.clear()
        return list(self.alerts.values())
