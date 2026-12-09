"""The four NEURAL COMMAND surveillance profiles.

Part 0 of the brief names four application profiles: banking, college campus,
restricted area and general building/institutional security. Each profile is a
real, inspectable preset - the zone types a scene of that kind needs, the
object classes that matter, per-zone dwell limits and the rules that apply.

This catalog does not silently change the running engine. It is the shared
vocabulary that zone configuration, the console and the tests use, and it is
served read-only at `GET /api/v1/project/profiles`. Applying a profile to a
live scene is zone configuration work, which is separate from declaring the
profile.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from config.config import DetectorConfig
from src.profiles.identity import (ANALYSIS_CHAIN, APPLICATION_PROFILES, DOMAIN,
                                   HONESTY, NON_GOALS, PROJECT_NAME,
                                   PROJECT_SUBTITLE, PROJECT_TITLE, PURPOSE,
                                   SCOPE_GUARDRAILS)

ZONE_TYPES = ("public", "restricted", "staff_only", "entry", "exit",
              "monitoring", "sensitive")
SEVERITIES = ("informational", "low", "medium", "high", "critical")
PROFILE_RULES = ("restricted_entry", "staff_only_presence", "excessive_dwell",
                 "repeated_entry", "movement_anomaly")


@dataclass(frozen=True)
class ZoneTemplate:
    """One zone a profile expects, without a drawn geometry.

    Geometry is per camera (relative coordinates on the frame), so a profile
    describes *which* zones a scene needs and how they behave. The operator
    draws them on the scene.
    """

    name: str
    zone_type: str
    description: str
    dwell_seconds: float
    severity: str
    allowed_classes: tuple[str, ...] = ()

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class SceneProfile:
    id: str
    name: str
    setting: str
    description: str
    allowed_classes: tuple[str, ...]
    zones: tuple[ZoneTemplate, ...]
    rules: tuple[str, ...]
    notes: tuple[str, ...]

    def summary(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "setting": self.setting,
            "description": self.description,
            "zones": len(self.zones),
            "rules": list(self.rules),
            "allowed_classes": list(self.allowed_classes),
        }

    def as_dict(self) -> dict:
        return {
            **self.summary(),
            "zone_templates": [z.as_dict() for z in self.zones],
            "notes": list(self.notes),
        }


_PERSON_BAG = ("person", "backpack", "handbag", "suitcase")

_PROFILES = (
    SceneProfile(
        id="banking",
        name="Banking CCTV",
        setting="Bank branch, cash hall and ATM lobby",
        description=(
            "A staffed bank branch. The cash counter and the vault door are "
            "the security-critical areas; the public floor and the ATM lobby "
            "are monitored for unusual movement and excessive dwell."),
        allowed_classes=_PERSON_BAG,
        zones=(
            ZoneTemplate("teller_counter", "staff_only",
                         "Behind-counter area reserved for bank staff.",
                         20.0, "high", ("person",)),
            ZoneTemplate("cash_counter", "sensitive",
                         "Cash handling point in front of the counter.",
                         10.0, "critical", ("person",)),
            ZoneTemplate("vault_door", "restricted",
                         "Vault door and its approach.",
                         5.0, "critical", ("person",)),
            ZoneTemplate("atm_lobby", "monitoring",
                         "Self-service ATM area.",
                         300.0, "low", _PERSON_BAG),
            ZoneTemplate("waiting_area", "public",
                         "Customer waiting and seating area.",
                         900.0, "informational", _PERSON_BAG),
            ZoneTemplate("public_floor", "public",
                         "Customer area of the branch.",
                         900.0, "informational", _PERSON_BAG),
            ZoneTemplate("staff_office", "staff_only",
                         "Staff office behind the public floor.",
                         60.0, "medium", ("person",)),
            ZoneTemplate("secure_room", "restricted",
                         "Secure room for valuables.",
                         5.0, "critical", ("person",)),
            ZoneTemplate("entrance", "entry",
                         "Main customer entrance.",
                         0.0, "informational", _PERSON_BAG),
        ),
        rules=("restricted_entry", "staff_only_presence", "excessive_dwell",
               "repeated_entry"),
        notes=(
            "These are scene configurations for access and movement. They "
            "do not detect fraud or robbery, and a person is never called "
            "unauthorized without an explicit access rule and role source.",
            "Cash counters and vault approaches use shorter dwell limits "
            "than the public floor.",
        ),
    ),
    SceneProfile(
        id="college_campus",
        name="College campus CCTV",
        setting="Campus gate, corridors, laboratories and library",
        description=(
            "An academic campus. Gates record entries and exits; laboratories "
            "and after-hours blocks are sensitive; corridors and the library "
            "are monitored for unusual movement."),
        allowed_classes=("person", "backpack", "handbag", "suitcase",
                         "bicycle"),
        zones=(
            ZoneTemplate("main_gate", "entry",
                         "Campus gate used by students and staff.",
                         0.0, "informational", ("person", "bicycle")),
            ZoneTemplate("laboratory", "sensitive",
                         "Laboratory with restricted equipment.",
                         30.0, "high", ("person",)),
            ZoneTemplate("exam_corridor", "monitoring",
                         "Corridor outside examination halls.",
                         120.0, "low", ("person",)),
            ZoneTemplate("classroom_area", "monitoring",
                         "Teaching rooms and their corridor.",
                         300.0, "low", ("person", "backpack")),
            ZoneTemplate("library", "public",
                         "Reading area open to students.",
                         900.0, "informational", ("person", "backpack")),
            ZoneTemplate("hostel_common", "monitoring",
                         "Hostel common room and entry hall.",
                         600.0, "low", ("person", "backpack")),
            ZoneTemplate("parking_area", "monitoring",
                         "Campus parking and bicycle stands.",
                         600.0, "low", ("person", "bicycle", "car",
                                          "motorcycle")),
            ZoneTemplate("staff_room", "staff_only",
                         "Staff-only room.",
                         60.0, "medium", ("person",)),
            ZoneTemplate("after_hours_block", "restricted",
                         "Teaching block outside permitted hours.",
                         10.0, "high", ("person",)),
        ),
        rules=("restricted_entry", "excessive_dwell", "repeated_entry",
               "movement_anomaly"),
        notes=(
            "The campus profile treats bags and bicycles as expected "
            "objects, not as anomalies by themselves.",
            "The after-hours block is a zone of its type; applying a time "
            "window to it is operator policy, not an inferred rule.",
        ),
    ),
    SceneProfile(
        id="restricted_area",
        name="Restricted-area CCTV",
        setting="Perimeter, server room, equipment yard and guard post",
        description=(
            "A high-security site. Restricted and sensitive zones use the "
            "shortest dwell limits and the highest severity; every entry is "
            "an event a human reviews."),
        allowed_classes=("person", "backpack", "suitcase"),
        zones=(
            ZoneTemplate("perimeter", "restricted",
                         "Outer perimeter of the site.",
                         5.0, "critical", ("person",)),
            ZoneTemplate("server_room", "restricted",
                         "Locked server room.",
                         5.0, "critical", ("person",)),
            ZoneTemplate("equipment_yard", "restricted",
                         "Outdoor equipment storage yard.",
                         15.0, "high", ("person", "suitcase")),
            ZoneTemplate("lab_restricted", "restricted",
                         "Restricted laboratory space.",
                         5.0, "high", ("person",)),
            ZoneTemplate("secure_storage", "restricted",
                         "Secure storage room.",
                         5.0, "critical", ("person", "suitcase")),
            ZoneTemplate("staff_office", "staff_only",
                         "Staff-only office.",
                         60.0, "medium", ("person",)),
            ZoneTemplate("guard_post", "staff_only",
                         "Staffed guard position.",
                         120.0, "low", ("person",)),
            ZoneTemplate("restricted_entrance", "entry",
                         "Controlled entrance to the restricted area.",
                         0.0, "high", ("person",)),
            ZoneTemplate("access_gate", "entry",
                         "Controlled access gate.",
                         0.0, "informational", ("person",)),
        ),
        rules=("restricted_entry", "staff_only_presence", "excessive_dwell",
               "repeated_entry", "movement_anomaly"),
        notes=(
            "A restricted-zone entry is reported as a restricted-zone "
            "event. It is not labelled 'unauthorized' because no "
            "authorization source is configured.",
            "Perimeter, server room and yard rules use short dwell limits "
            "so a crossing is not mistaken for loitering.",
        ),
    ),
    SceneProfile(
        id="general_security",
        name="General building security CCTV",
        setting="Lobby, corridors, loading bay and fire exits",
        description=(
            "An ordinary institutional building. The lobby is public, the "
            "service corridor is staff-only, the loading bay is monitored "
            "and the fire exit is restricted."),
        allowed_classes=("person", "backpack", "handbag", "suitcase",
                         "chair"),
        zones=(
            ZoneTemplate("main_lobby", "public",
                         "Public reception and lobby.",
                         600.0, "informational", ("person", "backpack")),
            ZoneTemplate("fire_exit", "restricted",
                         "Fire exit that must stay clear.",
                         10.0, "high", ("person", "suitcase")),
            ZoneTemplate("loading_bay", "monitoring",
                         "Goods delivery and loading area.",
                         180.0, "medium", ("person", "suitcase")),
            ZoneTemplate("service_corridor", "staff_only",
                         "Staff-only service corridor.",
                         60.0, "medium", ("person",)),
            ZoneTemplate("entrance", "entry",
                         "Main building entrance.",
                         0.0, "informational", ("person",)),
            ZoneTemplate("exit", "exit",
                         "Main building exit.",
                         0.0, "informational", ("person",)),
        ),
        rules=("restricted_entry", "staff_only_presence", "excessive_dwell"),
        notes=(
            "This is the baseline profile: a scene with no special "
            "domain can start here and add zones.",
            "Entry and exit zones record crossings; they do not raise a "
            "dwell alert.",
        ),
    ),
)

PROFILES = {profile.id: profile for profile in _PROFILES}


def list_profiles() -> list[SceneProfile]:
    """Profiles in the order the brief names them."""
    return [PROFILES[i] for i in APPLICATION_PROFILES]


def get_profile(profile_id: str) -> SceneProfile | None:
    return PROFILES.get(profile_id)


def catalog_problems() -> list[str]:
    """Every way the catalog can be internally inconsistent, as messages.

    Returns an empty list when the catalog is valid. Used by the tests (and
    callable at runtime) so a malformed profile cannot reach the console.
    """
    problems: list[str] = []
    allowed_by_detector = set(DetectorConfig().classes)
    if tuple(PROFILES) != APPLICATION_PROFILES:
        problems.append("profile ids do not match the four application profiles")
    for profile in PROFILES.values():
        if not profile.zones:
            problems.append(f"{profile.id}: no zone templates")
        if not profile.rules:
            problems.append(f"{profile.id}: no rules")
        for rule in profile.rules:
            if rule not in PROFILE_RULES:
                problems.append(f"{profile.id}: unknown rule {rule!r}")
        for zone in profile.zones:
            if zone.zone_type not in ZONE_TYPES:
                problems.append(f"{profile.id}/{zone.name}: bad type")
            if zone.severity not in SEVERITIES:
                problems.append(f"{profile.id}/{zone.name}: bad severity")
            if zone.dwell_seconds < 0:
                problems.append(f"{profile.id}/{zone.name}: negative dwell")
            for name in zone.allowed_classes:
                if name not in allowed_by_detector:
                    problems.append(
                        f"{profile.id}/{zone.name}: class {name!r} is not in "
                        "the detector allow-list")
        for name in profile.allowed_classes:
            if name not in allowed_by_detector:
                problems.append(
                    f"{profile.id}: class {name!r} is not in the detector "
                    "allow-list")
    return problems


def project_document() -> dict:
    """The Part 0 statement: identity, scope, chain and profile summaries."""
    return {
        "name": PROJECT_NAME,
        "subtitle": PROJECT_SUBTITLE,
        "title": PROJECT_TITLE,
        "domain": DOMAIN,
        "application_profiles": list(APPLICATION_PROFILES),
        "purpose": list(PURPOSE),
        "chain": [dict(step) for step in ANALYSIS_CHAIN],
        "scope": {
            "guardrails": list(SCOPE_GUARDRAILS),
            "non_goals": list(NON_GOALS),
        },
        "honesty": {
            **HONESTY,
            "prohibited_claims": list(HONESTY["prohibited_claims"]),
        },
        "profiles": [profile.summary() for profile in list_profiles()],
    }
