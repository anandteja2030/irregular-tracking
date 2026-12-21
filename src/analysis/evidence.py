"""Deterministic, structured evidence for one elevated observation.

Every field is copied from a measured pipeline value or is `null`. Nothing is
invented: if the scene baseline is not ready, `expected` is null; if the
detector reported no class, `object.class_name` is null.

The record is the single source for the alert explanation. Scores are bounded
anomaly scores, not probabilities, and the explanation says so.
"""
from __future__ import annotations

from datetime import datetime, timezone

from src.analysis.alerts import (event_family, expected_behavior,
                                 evidence_text, observed_behavior,
                                 primary_rule)
from src.zones.model import SEVERITY_SCORE

_SEVERITY_BY_LEVEL = {"Normal": "informational", "Suspicious": "medium",
                      "Irregular": "high"}
_CONFIDENCE_NOTE = ("Rule, ML, scene and fused values are bounded anomaly "
                    "scores, not probabilities.")


def _severity(level: str, rules: list[dict],
              zones: list[dict]) -> str:
    candidates = [_SEVERITY_BY_LEVEL.get(level, "informational")]
    for zone in zones:
        if zone.get("severity"):
            candidates.append(str(zone["severity"]))
    for rule in rules:
        score = float(rule.get("severity") or 0.0)
        if score >= 0.9:
            candidates.append("critical")
        elif score >= 0.7:
            candidates.append("high")
        elif score >= 0.45:
            candidates.append("medium")
        elif score > 0:
            candidates.append("low")
    order = ["informational", "low", "medium", "high", "critical"]
    return max(candidates, key=lambda s: order.index(s)
               if s in order else 0)


def _recommended_action(level: str, rules: list[dict],
                        zones: list[dict]) -> str:
    names = {r.get("rule") for r in rules}
    if "zone_access_violation" in names:
        return ("Check the explicit access rule and its source before acting. "
                "The system reports a configured rule mismatch, not guilt.")
    if "restricted_entry" in names or "staff_only_presence" in names:
        return ("Review the zone entry against the site access policy. The "
                "system has no authorization list, so it does not label the "
                "person unauthorized.")
    if "zone_dwell" in names or "excessive_dwell" in names:
        return ("Review the associated footage and check whether the dwell is "
                "expected for this zone and task.")
    if "repeated_entry" in names:
        return "Review the repeated entries and the time between them."
    if "direction_against_flow" in names:
        return ("Review the trajectory against the learned dominant direction "
                "for this camera.")
    if "zone_unusual_movement" in names:
        return "Review the path inside the zone before acting on this event."
    if level == "Irregular":
        return "Review the frame and the track before acting on this event."
    if level == "Suspicious":
        return "Check the event if the zone or movement matters to the site."
    return "No action needed; the observation is inside the learned normal."


def _explanation(object_label: str, track_id: int, camera: str | None,
                 event_type: str, observed: str, expected: str,
                 evidence: str, level: str, action: str,
                 alert_id: str | None) -> list[str]:
    return [
        f"Alert: {alert_id or 'pending assignment'}",
        f"Object: {object_label}",
        f"Track ID: {track_id}",
        f"Camera: {camera or 'not configured'}",
        f"Event: {event_type.replace('_', ' ').title()}",
        f"Observed: {observed}",
        f"Expected: {expected}",
        f"Evidence: {evidence}",
        f"Classification: {level}",
        f"Recommended action: {action}",
    ]


def build_evidence(entry: dict, *, session: str, camera: str,
                   scene_stats=None, zones: list[dict] | None = None,
                   ts_utc: str | None = None) -> dict:
    """Build the evidence record for one pipeline entry (real values only)."""
    zones = zones or []
    rules = list(entry.get("rules") or [])
    level = str(entry.get("level") or "Normal")
    severity = _severity(level, rules, zones)
    speed = entry.get("speed_px_s")
    expected_speed = None
    if scene_stats is not None and getattr(scene_stats, "ready", False):
        expected_speed = getattr(scene_stats, "speed_p90", None)
    measurements: list[dict] = []
    if speed is not None:
        measurements.append({
            "type": "speed", "measured": round(float(speed), 2),
            "expected": (round(float(expected_speed), 2)
                         if expected_speed is not None else None),
            "unit": "px/s", "source": "movement_features",
            "frame": int(entry.get("frame_idx", 0)),
            "ts_utc": ts_utc, "confidence": None,
        })
    # Stage 4 movement evidence: real measurements from the movement layer.
    # A field is added only when the movement layer measured it this frame.
    movement = entry.get("movement") or {}
    if movement:
        if movement.get("speed_px_s") is not None:
            measurements.append({
                "type": "smoothed_speed",
                "measured": round(float(movement["speed_px_s"]), 2),
                "expected": None, "unit": "px/s",
                "source": "movement_analysis",
                "frame": int(entry.get("frame_idx", 0)),
                "ts_utc": ts_utc, "confidence": None,
            })
        if movement.get("stationary_s"):
            measurements.append({
                "type": "stationary_time",
                "measured": round(float(movement["stationary_s"]), 2),
                "expected": None, "unit": "s",
                "source": "movement_analysis",
                "frame": int(entry.get("frame_idx", 0)),
                "ts_utc": ts_utc, "confidence": None,
            })
        if movement.get("nearest_px") is not None:
            measurements.append({
                "type": "nearest_object_distance",
                "measured": round(float(movement["nearest_px"]), 2),
                "expected": None, "unit": "px",
                "source": "movement_analysis",
                "frame": int(entry.get("frame_idx", 0)),
                "ts_utc": ts_utc, "confidence": None,
            })
    for zone in zones:
        measurements.append({
            "type": "zone_dwell", "measured": zone.get("dwell_s"),
            "expected": zone.get("threshold_s"), "unit": "s",
            "source": "zone_events",
            "frame": int(entry.get("frame_idx", 0)),
            "ts_utc": ts_utc, "confidence": None,
            "zone_id": zone.get("zone_id"),
        })
    if rules:
        top = max(rules, key=lambda r: float(r.get("severity") or 0.0))
        measurements.append({
            "type": "rule_severity",
            "measured": round(float(top.get("severity") or 0.0), 3),
            "expected": None, "unit": "severity",
            "source": "rule_engine",
            "rule": top.get("rule"),
            "frame": int(entry.get("frame_idx", 0)),
            "ts_utc": ts_utc, "confidence": None,
        })
    action = _recommended_action(level, rules, zones)
    object_label = (str(entry.get("class_name") or "").replace("_", " ").title()
                    or "Unclassified object")
    expected_context = {
        "scene_ready": bool(getattr(scene_stats, "ready", False)),
        "speed_p90_px_s": expected_speed,
        "dominant_directions": list(
            getattr(scene_stats, "dominant_directions", []) or []),
    }
    observed = observed_behavior(entry, {"expected": expected_context})
    expected = expected_behavior(entry, {"expected": expected_context})
    evidence = evidence_text(entry, {"expected": expected_context})
    detector_confidence = entry.get("confidence")
    model_confidence = {
        "anomaly_score": entry.get("fused_score"),
        "ml_score": entry.get("ml_score"),
        "detector_confidence": detector_confidence,
        "uncertainty": (round(1.0 - float(detector_confidence), 3)
                        if detector_confidence is not None else None),
        "note": _CONFIDENCE_NOTE,
    }
    reason = "; ".join(str(r.get("description") or r.get("rule"))
                       for r in rules) or str(entry.get("why") or "")
    classification = level
    lines = _explanation(object_label, int(entry.get("track_id", 0)),
                         camera, event_family(entry), observed, expected,
                         evidence, classification, action, None)
    return {
        "alert_id": None,
        "session": session,
        "camera": camera or None,
        "frame": int(entry.get("frame_idx", 0)),
        "ts_utc": ts_utc or datetime.now(timezone.utc).isoformat(
            timespec="seconds"),
        "created_ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "object": {
            "track_id": int(entry.get("track_id", 0)),
            "class_name": entry.get("class_name"),
            "color": entry.get("color"),
            "shape": entry.get("shape"),
            "confidence": detector_confidence,
        },
        "observed": {
            "level": level,
            "speed_px_s": speed,
            "direction_deg": entry.get("direction_deg"),
            "zone": (zones[0].get("zone_name") if zones else None),
            "zone_dwell_s": (zones[0].get("dwell_s") if zones else None),
            "movement": ({k: movement.get(k) for k in (
                "speed_px_s", "acceleration_px_s2", "stationary_s",
                "nearest_px", "nearest_track_id", "timestamp_source")}
                if movement else None),
        },
        "observed_behavior": observed,
        "expected": {
            "scene_ready": bool(getattr(scene_stats, "ready", False)),
            "speed_p90_px_s": (round(float(expected_speed), 2)
                               if expected_speed is not None else None),
            "zone_threshold_s": (zones[0].get("threshold_s")
                                 if zones else None),
            "dominant_directions": expected_context["dominant_directions"],
        },
        "expected_behavior": expected,
        "event_type": event_family(entry),
        "applicable_rule": primary_rule(entry),
        "reason": reason,
        "measurements": measurements,
        "severity": severity,
        "severity_score": SEVERITY_SCORE.get(severity, 0.5),
        "classification": classification,
        "level": level,
        "anomaly_score": entry.get("fused_score"),
        "scene_profile": {
            "ready": bool(getattr(scene_stats, "ready", False)),
            "samples": getattr(scene_stats, "n_samples", None),
            "speed_p90_px_s": (round(float(expected_speed), 2)
                               if expected_speed is not None else None),
            "dominant_directions": list(
                getattr(scene_stats, "dominant_directions", []) or []),
        },
        "recommended_action": action,
        "review_status": "unreviewed",
        "confidence_note": _CONFIDENCE_NOTE,
        "explanation": "\n".join(lines),
        "explanation_lines": lines,
        "confidence": {
            "fused_score": entry.get("fused_score"),
            "rule_score": entry.get("rule_score"),
            "ml_score": entry.get("ml_score"),
            "scene_score": entry.get("scene_score"),
            "detector_confidence": detector_confidence,
        },
        "model_confidence": model_confidence,
    }
