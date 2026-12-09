"""Zone model v2: typed, per-zone policy with rectangle or polygon geometry.

Coordinates are relative to the frame (0..1), so a zone drawn on one
resolution applies to every resolution of the same camera. A zone carries its
own dwell limit, severity, allowed classes, access rule, alert cooldown and
timestamps; nothing is global except the frame size.

An access violation is only reported when the zone actually configures an
access rule. A person is never called unauthorized because they entered a
restricted zone: the system has no identity or access-control source.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

ZONE_TYPES = ("public", "restricted", "staff_only", "sensitive", "entry",
              "exit", "monitoring", "custom")
SEVERITIES = ("informational", "low", "medium", "high", "critical")
SEVERITY_SCORE = {"informational": 0.10, "low": 0.30, "medium": 0.50,
                  "high": 0.75, "critical": 1.00}
ACCESS_RULES = ("none", "class", "role")
_RESTRICTED_TYPES = ("restricted", "sensitive", "staff_only")


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "zone"


def _point_in_polygon(x: float, y: float,
                      points: tuple[tuple[float, float], ...]) -> bool:
    """Ray casting on relative coordinates; a point on an edge counts inside."""
    inside = False
    n = len(points)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = points[i]
        xj, yj = points[j]
        # Edge test first, so a boundary point is not lost to float rounding.
        cross = (x - xi) * (yj - yi) - (y - yi) * (xj - xi)
        if abs(cross) < 1e-12 and min(xi, xj) - 1e-12 <= x <= max(xi, xj) + 1e-12 \
                and min(yi, yj) - 1e-12 <= y <= max(yi, yj) + 1e-12:
            return True
        if ((yi > y) != (yj > y)):
            x_cross = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < x_cross:
                inside = not inside
        j = i
    return inside


@dataclass
class Zone:
    id: str
    name: str
    camera: str = ""
    zone_type: str = "monitoring"
    restricted: bool = False
    allowed_classes: tuple[str, ...] = ()
    allowed_roles: tuple[str, ...] = ()
    access_rule: str = "none"
    dwell_seconds: float = 3.0
    severity: str = "medium"
    cooldown_seconds: float = 0.0
    entry_rules: dict = field(default_factory=lambda: {"alert": True})
    exit_rules: dict = field(default_factory=lambda: {"alert": True})
    enabled: bool = True
    description: str = ""
    rect: tuple[float, float, float, float] | None = None
    polygon: tuple[tuple[float, float], ...] = ()
    created_ts: str | None = None
    updated_ts: str | None = None

    def __post_init__(self) -> None:
        if not self.id:
            self.id = _slug(self.name)
        if self.zone_type in _RESTRICTED_TYPES:
            self.restricted = True
        if not isinstance(self.entry_rules, dict):
            self.entry_rules = {"alert": bool(self.entry_rules)}
        if not isinstance(self.exit_rules, dict):
            self.exit_rules = {"alert": bool(self.exit_rules)}

    # ------------------------------------------------------------ geometry
    def contains(self, point: tuple[float, float],
                 frame_size: tuple[int, int]) -> bool:
        width, height = frame_size
        if width <= 0 or height <= 0:
            return False
        x, y = point[0] / width, point[1] / height
        if self.polygon:
            return _point_in_polygon(x, y, self.polygon)
        if self.rect is None:
            return False
        x1, y1, x2, y2 = self.rect
        return (min(x1, x2) <= x <= max(x1, x2)
                and min(y1, y2) <= y <= max(y1, y2))

    def overlap_fraction(self, centroid: tuple[float, float],
                         box_wh: tuple[float, float],
                         frame_size: tuple[int, int]) -> float:
        """Share of five box samples (centre + corners) inside the zone."""
        width, height = frame_size
        if width <= 0 or height <= 0:
            return 0.0
        bw, bh = box_wh
        cx, cy = centroid
        samples = ((cx, cy), (cx - bw / 2, cy - bh / 2),
                   (cx + bw / 2, cy - bh / 2), (cx - bw / 2, cy + bh / 2),
                   (cx + bw / 2, cy + bh / 2))
        hits = sum(1 for p in samples if self.contains(p, frame_size))
        return hits / len(samples)

    def class_allowed(self, class_name: str | None) -> bool | None:
        """True/False when a class is known, None when it cannot be judged."""
        if not self.allowed_classes or not class_name:
            return None
        return class_name.lower() in {c.lower() for c in self.allowed_classes}

    def matches_camera(self, camera: str | None) -> bool:
        """An empty zone camera applies to every camera."""
        if not self.camera:
            return True
        return bool(camera) and self.camera == str(camera)

    def access_verdict(self, class_name: str | None,
                       role: str | None = None) -> dict:
        """Explicit access policy result. Never guesses identity or intent.

        * ``not_configured`` - the zone has no access rule, so no violation.
        * ``allowed`` / ``class_not_allowed`` - the class rule decides.
        * ``role_not_verified`` - a role rule exists but no role source is
          connected, so the system cannot say whether the role is allowed.
        """
        if self.access_rule == "class":
            allowed = self.class_allowed(class_name)
            if allowed is None:
                return {"rule": "class", "verdict": "not_configured",
                        "authorized": None}
            return {"rule": "class",
                    "verdict": "allowed" if allowed else "class_not_allowed",
                    "authorized": allowed}
        if self.access_rule == "role":
            if role is None:
                return {"rule": "role", "verdict": "role_not_verified",
                        "authorized": None}
            allowed = role.lower() in {r.lower() for r in self.allowed_roles}
            return {"rule": "role",
                    "verdict": "allowed" if allowed else "role_not_allowed",
                    "authorized": allowed}
        return {"rule": "none", "verdict": "not_configured",
                "authorized": None}

    # ------------------------------------------------------------ payload
    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "camera": self.camera,
            "type": self.zone_type, "restricted": self.restricted,
            "allowed_classes": list(self.allowed_classes),
            "allowed_roles": list(self.allowed_roles),
            "access_rule": self.access_rule,
            "dwell_seconds": self.dwell_seconds, "severity": self.severity,
            "cooldown_seconds": self.cooldown_seconds,
            "entry_rules": dict(self.entry_rules),
            "exit_rules": dict(self.exit_rules),
            "enabled": self.enabled, "description": self.description,
            "rect": list(self.rect) if self.rect else None,
            "polygon": [list(p) for p in self.polygon] if self.polygon else [],
            "created_ts": self.created_ts,
            "updated_ts": self.updated_ts,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Zone":
        if not isinstance(data, dict):
            raise ValueError("zone must be a JSON object")
        name = str(data.get("name") or "").strip()
        if not name:
            raise ValueError("zone name is required")
        zone_type = str(data.get("type") or data.get("zone_type")
                        or "monitoring").strip().lower()
        rect = data.get("rect")
        if rect is None and all(k in data for k in ("x1", "y1", "x2", "y2")):
            rect = [data["x1"], data["y1"], data["x2"], data["y2"]]
        polygon = data.get("polygon") or []
        zone = cls(
            id=str(data.get("id") or _slug(name)),
            name=name,
            camera=str(data.get("camera") or ""),
            zone_type=zone_type,
            restricted=bool(data.get("restricted", False)),
            allowed_classes=tuple(str(c).lower()
                                  for c in (data.get("allowed_classes") or ())),
            allowed_roles=tuple(str(r) for r in (data.get("allowed_roles") or ())),
            access_rule=str(data.get("access_rule") or "none").lower(),
            dwell_seconds=float(data.get("dwell_seconds", 3.0)),
            severity=str(data.get("severity") or "medium").lower(),
            cooldown_seconds=float(data.get("cooldown_seconds", 0.0)),
            entry_rules=dict(data.get("entry_rules") or {"alert": True}),
            exit_rules=dict(data.get("exit_rules") or {"alert": True}),
            enabled=bool(data.get("enabled", True)),
            description=str(data.get("description") or ""),
            rect=(tuple(float(v) for v in rect) if rect else None),
            polygon=tuple((float(p[0]), float(p[1])) for p in polygon),
            created_ts=(None if data.get("created_ts") is None
                        else str(data["created_ts"])),
            updated_ts=(None if data.get("updated_ts") is None
                        else str(data["updated_ts"])),
        )
        problems = zone.validate()
        if problems:
            raise ValueError("; ".join(problems))
        return zone

    def validate(self) -> list[str]:
        problems: list[str] = []
        if self.zone_type not in ZONE_TYPES:
            problems.append(f"unknown zone type {self.zone_type!r}")
        if self.severity not in SEVERITIES:
            problems.append(f"unknown severity {self.severity!r}")
        if self.access_rule not in ACCESS_RULES:
            problems.append(f"unknown access rule {self.access_rule!r}")
        if self.dwell_seconds < 0:
            problems.append("dwell_seconds must be >= 0")
        if self.cooldown_seconds < 0:
            problems.append("cooldown_seconds must be >= 0")
        if self.rect is None and not self.polygon:
            problems.append("zone needs a rect or a polygon")
        if self.rect is not None:
            if len(self.rect) != 4:
                problems.append("rect needs four values")
            elif any(not (0.0 <= float(v) <= 1.0) for v in self.rect):
                problems.append("rect coordinates must be within 0..1")
            elif self.rect[0] == self.rect[2] or self.rect[1] == self.rect[3]:
                problems.append("rect has zero area")
        if self.polygon:
            if len(self.polygon) < 3:
                problems.append("polygon needs at least three points")
            for x, y in self.polygon:
                if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                    problems.append("polygon coordinates must be within 0..1")
                    break
        if self.access_rule == "class" and not self.allowed_classes:
            problems.append("access rule 'class' needs allowed_classes")
        if self.access_rule == "role" and not self.allowed_roles:
            problems.append("access rule 'role' needs allowed_roles")
        return problems

    def severity_score(self) -> float:
        return SEVERITY_SCORE.get(self.severity, 0.5)


def legacy_zone(data: dict) -> Zone:
    """Convert the old `{name, x1..y2}` config entry without changing policy."""
    return Zone.from_dict({
        "name": data.get("name", "zone"),
        "type": "monitoring",
        "restricted": False,
        "dwell_seconds": float(data.get("dwell_seconds", 3.0)),
        "severity": "medium",
        "rect": [data["x1"], data["y1"], data["x2"], data["y2"]],
    })
