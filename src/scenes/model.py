"""Camera-specific scene profiles.

A scene profile describes one camera: what it looks at, which classes the
scene cares about, which zones it needs, the movement and speed it normally
sees, the rules that apply and the severity each conclusion gets. The four
profile types come from the project catalog (banking, college campus,
restricted area, general security); a profile is always bound to one camera
identity, so calibration is never shared between unrelated views.

Everything here is a plain dataclass plus validation. Persistence lives in
`src.scenes.store`; calibration state lives in `src.scenes.calibration`.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from config.config import DetectorConfig
from src.profiles.catalog import (PROFILE_RULES, SEVERITIES, ZONE_TYPES,
                                  get_profile)

SCENE_TYPES = ("banking", "college_campus", "restricted_area",
               "general_security")
CALIBRATION_STATUSES = ("not_started", "warming_up", "calibrated", "reset")
DEFAULT_SEVERITY = {"normal": "informational", "suspicious": "medium",
                    "irregular": "high"}
DEFAULT_WARMUP = {"warmup_seconds": 20.0, "min_samples": 60,
                  "min_tracks": 3}
_CAMERA_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _finite(value) -> float | None:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _slug(value: str) -> str:
    text = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return text or "camera"


@dataclass
class ZoneDefinition:
    """One zone of a scene profile, in relative (0..1) frame coordinates."""

    zone_id: str
    name: str
    zone_type: str
    dwell_seconds: float = 0.0
    severity: str = "medium"
    allowed_classes: tuple[str, ...] = ()
    rect: tuple[float, float, float, float] | None = None
    polygon: tuple[tuple[float, float], ...] = ()
    description: str = ""
    enabled: bool = True

    def as_dict(self) -> dict:
        return {
            "zone_id": self.zone_id,
            "name": self.name,
            "zone_type": self.zone_type,
            "dwell_seconds": self.dwell_seconds,
            "severity": self.severity,
            "allowed_classes": list(self.allowed_classes),
            "rect": list(self.rect) if self.rect else None,
            "polygon": [list(p) for p in self.polygon],
            "description": self.description,
            "enabled": self.enabled,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ZoneDefinition":
        rect = data.get("rect")
        polygon = data.get("polygon") or []
        return cls(
            zone_id=str(data.get("zone_id") or data.get("id") or ""),
            name=str(data.get("name") or ""),
            zone_type=str(data.get("zone_type") or data.get("type")
                          or "monitoring"),
            dwell_seconds=float(data.get("dwell_seconds") or 0.0),
            severity=str(data.get("severity") or "medium"),
            allowed_classes=tuple(str(c) for c in
                                  (data.get("allowed_classes") or ())),
            rect=(tuple(float(v) for v in rect) if rect else None),
            polygon=tuple(tuple(float(v) for v in point) for point in polygon),
            description=str(data.get("description") or ""),
            enabled=bool(data.get("enabled", True)),
        )


@dataclass
class SceneProfile:
    """A full, configurable profile for one camera view."""

    profile_id: str
    name: str
    scene_type: str
    camera_id: str
    camera_label: str = ""
    location: str = ""
    allowed_classes: tuple[str, ...] = ()
    zones: tuple[ZoneDefinition, ...] = ()
    movement: dict = field(default_factory=dict)
    speed_distribution: dict = field(default_factory=dict)
    dwell: dict = field(default_factory=dict)
    rules: tuple[dict, ...] = ()
    severity_defaults: dict = field(default_factory=dict)
    calibration: dict = field(default_factory=dict)
    notes: tuple[str, ...] = ()
    created_ts: str | None = None
    updated_ts: str | None = None

    # ------------------------------------------------------------- payload
    def as_dict(self) -> dict:
        return {
            "profile_id": self.profile_id,
            "name": self.name,
            "scene_type": self.scene_type,
            "camera": {
                "camera_id": self.camera_id,
                "label": self.camera_label,
                "location": self.location,
            },
            "allowed_classes": list(self.allowed_classes),
            "zones": [zone.as_dict() for zone in self.zones],
            "zone_count": len(self.zones),
            "movement": dict(self.movement),
            "speed_distribution": dict(self.speed_distribution),
            "dwell": dict(self.dwell),
            "rules": [dict(rule) for rule in self.rules],
            "severity_defaults": dict(self.severity_defaults),
            "calibration": {
                **DEFAULT_WARMUP, **dict(self.calibration),
                "camera_id": self.camera_id,
                "status": self.calibration.get("status", "not_started"),
            },
            "notes": list(self.notes),
            "created_ts": self.created_ts,
            "updated_ts": self.updated_ts,
        }

    def summary(self) -> dict:
        return {
            "profile_id": self.profile_id,
            "name": self.name,
            "scene_type": self.scene_type,
            "camera_id": self.camera_id,
            "camera_label": self.camera_label,
            "location": self.location,
            "zones": len(self.zones),
            "allowed_classes": list(self.allowed_classes),
            "rules": [rule.get("rule") for rule in self.rules],
            "calibration_status": self.calibration.get("status",
                                                       "not_started"),
            "updated_ts": self.updated_ts,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SceneProfile":
        camera = data.get("camera") or {}
        return cls(
            profile_id=str(data["profile_id"]),
            name=str(data.get("name") or ""),
            scene_type=str(data.get("scene_type") or ""),
            camera_id=str(camera.get("camera_id") or data.get("camera_id")
                          or ""),
            camera_label=str(camera.get("label") or ""),
            location=str(camera.get("location") or ""),
            allowed_classes=tuple(str(c) for c in
                                  (data.get("allowed_classes") or ())),
            zones=tuple(ZoneDefinition.from_dict(z)
                        for z in (data.get("zones") or ())),
            movement=dict(data.get("movement") or {}),
            speed_distribution=dict(data.get("speed_distribution") or {}),
            dwell=dict(data.get("dwell") or {}),
            rules=tuple(dict(rule) for rule in (data.get("rules") or ())),
            severity_defaults=dict(data.get("severity_defaults") or
                                  DEFAULT_SEVERITY),
            calibration=dict(data.get("calibration") or {}),
            notes=tuple(str(n) for n in (data.get("notes") or ())),
            created_ts=data.get("created_ts"),
            updated_ts=data.get("updated_ts"),
        )


# ------------------------------------------------------------------- factory
def _zones_for(profile_type: str) -> tuple[ZoneDefinition, ...]:
    template = get_profile(profile_type)
    if template is None:
        return ()
    zones = []
    for zone in template.zones:
        zones.append(ZoneDefinition(
            zone_id=f"{profile_type}:{zone.name}",
            name=zone.name,
            zone_type=zone.zone_type,
            dwell_seconds=zone.dwell_seconds,
            severity=zone.severity,
            allowed_classes=tuple(zone.allowed_classes),
            description=zone.description,
        ))
    return tuple(zones)


def default_profile(scene_type: str, camera_id: str,
                    camera_label: str = "", location: str = "",
                    name: str | None = None) -> SceneProfile:
    """A complete starter profile for one camera of a given scene type.

    The zone templates, allowed classes and rules come from the project
    catalog. Movement directions and speed distribution stay empty: they are
    measured for this camera by calibration, never copied from another view.
    """
    template = get_profile(scene_type)
    if template is None:
        raise ValueError(f"unknown scene type {scene_type!r}")
    if not _CAMERA_RE.match(camera_id or ""):
        raise ValueError(
            "camera_id must be 1-64 characters of letters, digits, '_', '.', "
            "':' or '-' and must start with a letter or digit")
    return SceneProfile(
        profile_id=f"{scene_type}__{_slug(camera_id)}",
        name=(name or f"{template.name} - {camera_id}"),
        scene_type=scene_type,
        camera_id=camera_id,
        camera_label=camera_label,
        location=location,
        allowed_classes=tuple(template.allowed_classes),
        zones=_zones_for(scene_type),
        movement={"normal_directions": [], "tolerance_deg": 60.0,
                  "source": "uncalibrated"},
        speed_distribution={"samples": 0, "p10": None, "p50": None,
                            "p90": None, "mean": None, "std": None,
                            "source": "uncalibrated"},
        dwell={"typical_seconds": 0.0, "source": "zone_templates"},
        rules=tuple({"rule": rule, "enabled": True, "params": {}}
                    for rule in template.rules),
        severity_defaults=dict(DEFAULT_SEVERITY),
        calibration={**DEFAULT_WARMUP, "status": "not_started"},
        notes=tuple(template.notes) + (
            "Calibration belongs to this camera only. A profile for another "
            "camera never reuses it.",
        ),
    )


# ---------------------------------------------------------------- validation
def validate_zones(zones: tuple[ZoneDefinition, ...]) -> list[str]:
    problems: list[str] = []
    seen: set[str] = set()
    for zone in zones:
        if not zone.zone_id or zone.zone_id in seen:
            problems.append(f"zone id missing or duplicated: {zone.zone_id!r}")
        seen.add(zone.zone_id)
        if not zone.name:
            problems.append(f"{zone.zone_id}: zone name is empty")
        if zone.zone_type not in ZONE_TYPES:
            problems.append(f"{zone.zone_id}: unknown zone type "
                            f"{zone.zone_type!r}")
        if zone.severity not in SEVERITIES:
            problems.append(f"{zone.zone_id}: unknown severity "
                            f"{zone.severity!r}")
        if zone.dwell_seconds < 0:
            problems.append(f"{zone.zone_id}: dwell_seconds is negative")
        points = list(zone.polygon) + ([zone.rect[2:]] if zone.rect else [])
        if zone.rect:
            x1, y1, x2, y2 = zone.rect
            if not all(0.0 <= v <= 1.0 for v in (x1, y1, x2, y2)):
                problems.append(f"{zone.zone_id}: rect must be relative 0..1")
        for point in points:
            if len(point) != 2 or not all(0.0 <= float(v) <= 1.0
                                          for v in point):
                problems.append(f"{zone.zone_id}: polygon point outside 0..1")
    return problems


def validate_profile(profile: SceneProfile) -> list[str]:
    """Every way this profile is unusable, as short messages."""
    problems: list[str] = []
    if profile.scene_type not in SCENE_TYPES:
        problems.append(f"unknown scene type {profile.scene_type!r}")
    if not _CAMERA_RE.match(profile.camera_id or ""):
        problems.append("camera_id is empty or has invalid characters")
    if not profile.name.strip():
        problems.append("scene name is empty")
    allowed = set(DetectorConfig().classes)
    for name in profile.allowed_classes:
        if name not in allowed:
            problems.append(f"class {name!r} is not in the detector allow-list")
    if not profile.allowed_classes:
        problems.append("at least one allowed object class is required")
    problems.extend(validate_zones(profile.zones))
    directions = profile.movement.get("normal_directions") or []
    for value in directions:
        angle = _finite(value)
        if angle is None or not (0.0 <= angle < 360.0):
            problems.append(f"normal direction {value!r} is not 0..360 degrees")
    tolerance = _finite(profile.movement.get("tolerance_deg", 60.0))
    if tolerance is None or not (0.0 < tolerance <= 180.0):
        problems.append("movement.tolerance_deg must be between 0 and 180")
    speeds = profile.speed_distribution or {}
    values = {key: _finite(speeds.get(key))
              for key in ("p10", "p50", "p90", "mean", "std")}
    present = {k: v for k, v in values.items() if v is not None}
    if any(v < 0 for v in present.values()):
        problems.append("speed distribution has a negative value")
    if all(values[k] is not None for k in ("p10", "p50", "p90")):
        if not (values["p10"] <= values["p50"] <= values["p90"]):
            problems.append("speed distribution must satisfy p10 <= p50 <= p90")
    if (profile.speed_distribution.get("source") not in
            (None, "uncalibrated", "run_calibration", "session_snapshot")):
        problems.append("speed_distribution.source is not a known source")
    for rule in profile.rules:
        if rule.get("rule") not in PROFILE_RULES:
            problems.append(f"unknown rule {rule.get('rule')!r}")
    for key, severity in (profile.severity_defaults or {}).items():
        if key not in DEFAULT_SEVERITY:
            problems.append(f"unknown severity key {key!r}")
        elif severity not in SEVERITIES:
            problems.append(f"unknown severity {severity!r}")
    warmup = {**DEFAULT_WARMUP, **(profile.calibration or {})}
    for key in ("warmup_seconds", "min_samples", "min_tracks"):
        value = _finite(warmup.get(key))
        if value is None or value <= 0:
            problems.append(f"calibration.{key} must be greater than 0")
    return problems


def build_profile(scene_type: str, camera_id: str, *, name: str | None = None,
                  camera_label: str = "", location: str = "",
                  allowed_classes=None, zones=None, movement=None,
                  dwell=None, rules=None, severity_defaults=None,
                  calibration=None, notes=None) -> SceneProfile:
    """A default profile with the operator's overrides applied and validated."""
    profile = default_profile(scene_type, camera_id, camera_label=camera_label,
                              location=location, name=name)
    if allowed_classes is not None:
        profile.allowed_classes = tuple(str(c) for c in allowed_classes)
    if zones is not None:
        parsed = []
        for i, zone in enumerate(zones):
            item = dict(zone)
            item.setdefault("zone_id", f"{scene_type}:zone-{i + 1}")
            parsed.append(ZoneDefinition.from_dict(item))
        profile.zones = tuple(parsed)
    if movement is not None:
        profile.movement = {**profile.movement, **movement}
    if dwell is not None:
        profile.dwell = {**profile.dwell, **dwell}
    if rules is not None:
        merged = {rule["rule"]: dict(rule) for rule in profile.rules}
        for rule in rules:
            name_ = str(rule.get("rule"))
            if name_ not in merged:
                merged[name_] = {"rule": name_}
            merged[name_].update({k: v for k, v in rule.items()
                                  if k != "rule"})
        profile.rules = tuple(merged.values())
    if severity_defaults is not None:
        profile.severity_defaults = {**profile.severity_defaults,
                                    **severity_defaults}
    if calibration is not None:
        profile.calibration = {**profile.calibration, **calibration}
    if notes is not None:
        profile.notes = tuple(str(n) for n in notes)
    problems = validate_profile(profile)
    if problems:
        raise ValueError("; ".join(problems))
    return profile


def apply_measurements(profile: SceneProfile, *, speeds: dict | None = None,
                       directions: dict | None = None,
                       typical_dwell_s: float | None = None) -> SceneProfile:
    """Write calibrated measurements into the profile's normal behaviour.

    Only values that were measured are written; a missing measurement stays
    as it was instead of being replaced with a guess.
    """
    if speeds:
        profile.speed_distribution = {**profile.speed_distribution, **speeds}
    if directions:
        profile.movement = {**profile.movement, **directions}
    if typical_dwell_s is not None:
        profile.dwell = {**profile.dwell,
                        "typical_seconds": float(typical_dwell_s),
                        "source": "measured_zones"}
    return profile
