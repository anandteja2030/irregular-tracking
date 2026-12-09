"""Deterministic, structured evidence for one elevated observation.

Every field is copied from a measured pipeline value or is `null`. Nothing is
invented: if the scene baseline is not ready, `expected` is null; if the
detector reported no class, `object.class_name` is null.
"""
from __future__ import annotations

from datetime import datetime, timezone

from src.zones.model import SEVERITY_SCORE

_SEVERITY_BY_LEVEL = {"Normal": "informational", "Suspicious": "medium",
                      "Irregular": "high"}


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
    if "restricted_entry" in names or "staff_only_presence" in names:
        return ("Review the zone entry against the site access policy. The "
                "system has no authorization list, so it does not label the "
                "person unauthorized.")
    if "zone_dwell" in names or "excessive_dwell" in names:
        return "Check whether the dwell is expected for this zone and task."
    if "repeated_entry" in names:
        return "Review the repeated entries and the time between them."
    if level == "Irregular":
        return "Review the frame and the track before acting on this event."
    if level == "Suspicious":
        return "Check the event if the zone or movement matters to the site."
    return "No action needed; the observation is inside the learned normal."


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
    for zone in zones:
        measurements.append({
            "type": "zone_dwell", "measured": zone.get("dwell_s"),
            "expected": zone.get("threshold_s"), "unit": "s",
            "source": "zone_events",
            "frame": int(entry.get("frame_idx", 0)),
            "ts_utc": ts_utc, "confidence": None,
            "zone_id": zone.get("zone_id"),
        })
    reason = "; ".join(str(r.get("description") or r.get("rule"))
                       for r in rules) or str(entry.get("why") or "")
    return {
        "session": session,
        "camera": camera or None,
        "frame": int(entry.get("frame_idx", 0)),
        "ts_utc": ts_utc or datetime.now(timezone.utc).isoformat(
            timespec="seconds"),
        "object": {
            "track_id": int(entry.get("track_id", 0)),
            "class_name": entry.get("class_name"),
            "color": entry.get("color"),
            "shape": entry.get("shape"),
            "confidence": entry.get("confidence"),
        },
        "observed": {
            "level": level,
            "speed_px_s": speed,
            "direction_deg": entry.get("direction_deg"),
            "zone": (zones[0].get("zone_name") if zones else None),
            "zone_dwell_s": (zones[0].get("dwell_s") if zones else None),
        },
        "expected": {
            "scene_ready": bool(getattr(scene_stats, "ready", False)),
            "speed_p90_px_s": (round(float(expected_speed), 2)
                               if expected_speed is not None else None),
            "zone_threshold_s": (zones[0].get("threshold_s")
                                 if zones else None),
        },
        "reason": reason,
        "measurements": measurements,
        "severity": severity,
        "severity_score": SEVERITY_SCORE.get(severity, 0.5),
        "level": level,
        "recommended_action": _recommended_action(level, rules, zones),
        "confidence": {
            "fused_score": entry.get("fused_score"),
            "rule_score": entry.get("rule_score"),
            "ml_score": entry.get("ml_score"),
            "scene_score": entry.get("scene_score"),
            "detector_confidence": entry.get("confidence"),
        },
    }
