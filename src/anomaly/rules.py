"""Phase 5 - rule-based anomaly detection.

The RuleEngine fires interpretable, expert-style rules against per-frame
movement snapshots (plus optional trajectory stats and the calibrated scene
baseline). Each rule emits a `RuleSignal` with a bounded severity (0..1) and a
plain-English description that later feeds the explanation generator.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from config.config import RuleConfig, load_config
from src.analysis.calibration import SceneStats, _angle_gap
from src.analysis.features import MovementSnapshot, TrajectoryStats, _octant


@dataclass
class RuleSignal:
    rule: str
    severity: float          # 0..1
    description: str


class RuleEngine:
    """Applies calibrated/absolute thresholds to one observation at a time."""

    def __init__(self, config: RuleConfig | None = None):
        self.cfg = config or load_config().anomaly.rule
        self.zone_cfg = load_config().zone
        # Per-(track, zone, rule) frame of the last alert. Per-zone cooldowns
        # stop one long dwell from producing a signal on every frame.
        self._zone_alert_frame: dict[tuple, int] = {}

    # ------------------------------------------------------------ facade
    def evaluate(self, snap: MovementSnapshot, stats: SceneStats | None,
                 traj: TrajectoryStats | None = None,
                 zone: tuple[str, float] | None = None,
                 zone_context: list[dict] | None = None,
                 nearest_px: float | None = None) -> list[RuleSignal]:
        out: list[RuleSignal] = []
        out += self.rule_excessive_speed(snap, stats)
        out += self.rule_against_flow(snap, stats)
        out += self.rule_erratic_heading(snap)
        out += self.rule_sudden_accel(snap, stats)
        if traj is not None:
            out += self.rule_loitering(snap, traj)
            out += self.rule_sudden_stop(snap, traj)
            out += self.rule_repeated_passage(traj)
            out += self.rule_circular_motion(traj)
        if zone is not None:
            out += self.rule_zone_violation(zone)
        if zone_context:
            out += self.rule_zone_policy(zone_context, track_id=snap.track_id)
            if traj is not None:
                out += self.rule_zone_movement_anomaly(
                    zone_context, traj, track_id=snap.track_id)
        if nearest_px is not None:
            out += self.rule_close_proximity(nearest_px)
        return out

    # ------------------------------------------------------------ rules
    def rule_excessive_speed(self, snap: MovementSnapshot,
                             stats: SceneStats | None) -> list[RuleSignal]:
        v = snap.speed_px_s
        if v <= 0 or stats is None:
            return []
        if stats.n_samples < 20:          # not calibrated: too little evidence
            return []
        if stats.speed_p90 <= 0:
            return []
        # Compare against the scene's fast envelope. A z-score would punish
        # objects that are simply closer to the camera (perspective makes a
        # near car read 5x faster than a far one in a perfectly normal scene).
        ratio = v / stats.speed_p90
        if ratio < 1.6:
            return []
        sev = min(1.0, 0.5 + 0.5 * (ratio - 1.6) / 1.4)
        return [RuleSignal(
            rule="excessive_speed",
            severity=round(sev, 3),
            description=(f"speed {v:.0f} px/s is {ratio:.1f}x the scene's "
                         f"fast envelope (p90 {stats.speed_p90:.0f} px/s)"),
        )]

    def rule_against_flow(self, snap: MovementSnapshot,
                          stats: SceneStats | None) -> list[RuleSignal]:
        if stats is None or snap.direction_deg is None:
            return []
        if not stats.ready or not stats.dominant_angles:
            return []
        if stats.flow_share < 0.30:
            return []     # multiple flows / diffuse scene: heading means little
        deviation = min(_angle_gap(snap.direction_deg, angle)
                        for angle in stats.dominant_angles)
        tolerance = self.cfg.flow_tolerance_deg
        if deviation <= tolerance:
            return []
        oct_ = _octant(snap.direction_deg)
        share = stats.direction_hist.get(oct_, 0.0)
        if share >= 0.25:
            return []     # this heading is common in its own right
        severity = 0.35 + 0.65 * min(1.0, (deviation - tolerance) /
                                     max(180.0 - tolerance, 1.0))
        return [RuleSignal(
            rule="direction_against_flow",
            severity=round(severity, 3),
            description=(f"heading is {deviation:.0f} deg off the scene's "
                         f"dominant flow ({', '.join(stats.dominant_directions)})"),
        )]

    def rule_erratic_heading(self, snap: MovementSnapshot) -> list[RuleSignal]:
        hc = snap.heading_change_deg
        if hc is None:
            return []
        thresh = self.cfg.direction_dev_deg
        if hc < thresh:
            return []
        sev = min(1.0, (hc - thresh) / (90.0 - thresh) + 0.3)
        return [RuleSignal(
            rule="erratic_heading",
            severity=round(sev, 3),
            description=f"heading changed by {hc:.0f} deg between consecutive steps",
        )]

    def rule_sudden_accel(self, snap: MovementSnapshot,
                          stats: SceneStats | None) -> list[RuleSignal]:
        a = snap.acceleration_px_s2
        # Detector boxes wobble by a few pixels, which at 30 fps reads as a
        # large instantaneous acceleration. 1200 px/s^2 is well above that
        # jitter while a real brake/swerve still crosses it.
        if abs(a) < 1200.0:
            return []
        sev = min(1.0, abs(a) / 4000.0 + 0.25)
        verb = "accelerating" if a > 0 else "decelerating"
        return [RuleSignal(
            rule="sudden_acceleration",
            severity=round(sev, 3),
            description=f"{verb} abruptly ({a:+.0f} px/s^2)",
        )]

    def rule_zone_violation(self, zone: tuple[str, float]) -> list[RuleSignal]:
        """Fires when an object dwells inside a restricted zone long enough.

        `zone` is (zone_name, dwell_seconds_so_far). The threshold comes from
        the (enabled) zone configuration, so the rule is silent unless zones
        are actually configured.
        """
        name, dwell = zone
        threshold = self.zone_cfg.dwell_seconds
        if not self.zone_cfg.enabled or dwell < threshold:
            return []
        sev = min(1.0, 0.5 + 0.5 * (dwell - threshold) / max(threshold * 2.0, 1e-6))
        return [RuleSignal(
            rule="zone_violation",
            severity=round(sev, 3),
            description=(f"dwelled {dwell:.1f} s inside restricted zone "
                         f"'{name}' (threshold {threshold:.1f} s)"),
        )]

    def _zone_alert_allowed(self, zone: dict, rule: str,
                            track_id: int | None) -> bool:
        cooldown = float(zone.get("cooldown_s") or 0.0)
        if cooldown <= 0:
            return True
        frame = int(zone.get("frame_idx") or 0)
        fps = max(float(zone.get("fps") or 1.0), 1e-6)
        key = (track_id, zone.get("zone_id"), rule)
        last = self._zone_alert_frame.get(key)
        if last is not None and frame - last < cooldown * fps:
            return False
        self._zone_alert_frame[key] = frame
        return True

    def rule_zone_policy(self, zones: list[dict],
                         track_id: int | None = None) -> list[RuleSignal]:
        """Per-zone rules from the zone lifecycle context.

        An access violation is reported only when the zone configures an
        explicit access rule. A class rule mismatch is described as a class
        mismatch, never as an unauthorized person. A role rule without a role
        source stays unverified and produces no violation.
        """
        out: list[RuleSignal] = []
        for zone in zones:
            name = zone.get("zone_name") or zone.get("zone_id") or "zone"
            severity = float(zone.get("severity_score") or 0.5)
            allowed = zone.get("class_allowed")
            access = zone.get("access") or {}
            verdict = access.get("verdict")
            if verdict == "class_not_allowed":
                out.append(RuleSignal(
                    rule="zone_access_violation", severity=severity,
                    description=(f"object class "
                                 f"'{zone.get('class_name') or 'unknown'}' "
                                 f"is not in the allowed classes for zone "
                                 f"'{name}'")))
            elif verdict == "role_not_allowed":
                out.append(RuleSignal(
                    rule="zone_access_violation", severity=severity,
                    description=(f"role is not in the allowed roles for "
                                 f"zone '{name}'")))
            # A role rule with no role source is unverified, not a violation.
            if allowed is False:
                continue
            if (zone.get("restricted") and zone.get("just_entered")
                    and zone.get("entry_alert", True)
                    and self._zone_alert_allowed(zone, "restricted_entry",
                                                 track_id)):
                out.append(RuleSignal(
                    rule="restricted_entry", severity=severity,
                    description=(f"entered restricted zone '{name}' "
                                 f"({zone.get('zone_type')})")))
            if (zone.get("zone_type") == "staff_only"
                    and float(zone.get("dwell_s") or 0) >= float(
                        zone.get("threshold_s") or 0)
                    and self._zone_alert_allowed(zone, "staff_only_presence",
                                                 track_id)):
                out.append(RuleSignal(
                    rule="staff_only_presence", severity=severity,
                    description=(f"present {float(zone.get('dwell_s')):.1f} s "
                                 f"in staff-only zone '{name}'")))
            threshold = float(zone.get("threshold_s") or 0)
            if (threshold > 0
                    and float(zone.get("dwell_s") or 0) >= threshold
                    and self._zone_alert_allowed(zone, "excessive_dwell",
                                                 track_id)):
                out.append(RuleSignal(
                    rule="excessive_dwell", severity=severity,
                    description=(f"dwelled {float(zone.get('dwell_s')):.1f} s "
                                 f"in zone '{name}' (threshold "
                                 f"{threshold:.1f} s)")))
            if (int(zone.get("entries") or 0) >= 2
                    and self._zone_alert_allowed(zone, "repeated_entry",
                                                 track_id)):
                out.append(RuleSignal(
                    rule="repeated_entry", severity=severity,
                    description=(f"entered zone '{name}' "
                                 f"{int(zone.get('entries'))} times")))
        return out

    def rule_zone_movement_anomaly(self, zones: list[dict],
                                   traj: TrajectoryStats,
                                   track_id: int | None = None
                                   ) -> list[RuleSignal]:
        """Unusual movement while inside a configured zone."""
        if not zones:
            return []
        suspicious = (traj.revisit_ratio >= 0.45
                      or traj.turn_total_deg >= 540.0)
        if not suspicious or traj.n_points < 12:
            return []
        zone = zones[0]
        if not self._zone_alert_allowed(zone, "zone_unusual_movement", track_id):
            return []
        name = zone.get("zone_name") or "zone"
        severity = float(zone.get("severity_score") or 0.5)
        return [RuleSignal(
            rule="zone_unusual_movement", severity=severity,
            description=(f"unusual path inside zone '{name}' "
                         f"(revisit {traj.revisit_ratio * 100:.0f}%, "
                         f"turn {traj.turn_total_deg:.0f} deg)"),
        )]

    def rule_sudden_stop(self, snap: MovementSnapshot,
                         traj: TrajectoryStats) -> list[RuleSignal]:
        """A moving object that has now stopped for a measurable time."""
        if traj.mean_speed_px_s < 60.0 or snap.speed_px_s > 5.0:
            return []
        if traj.stop_seconds < 1.0:
            return []
        sev = min(1.0, 0.35 + traj.stop_seconds / 10.0)
        return [RuleSignal(
            rule="sudden_stop", severity=round(sev, 3),
            description=(f"stopped after moving at {traj.mean_speed_px_s:.0f} "
                         f"px/s; stationary for {traj.stop_seconds:.1f} s"),
        )]

    def rule_repeated_passage(self, traj: TrajectoryStats) -> list[RuleSignal]:
        if traj.n_points < 12 or traj.revisit_ratio < 0.35:
            return []
        sev = min(1.0, 0.3 + traj.revisit_ratio)
        return [RuleSignal(
            rule="repeated_passage", severity=round(sev, 3),
            description=(f"revisited {traj.revisit_ratio * 100:.0f}% of its "
                         "own path cells (back-and-forth movement)"),
        )]

    def rule_circular_motion(self, traj: TrajectoryStats) -> list[RuleSignal]:
        if traj.n_points < 12 or traj.turn_total_deg < 540.0:
            return []
        if traj.straightness >= 0.5:
            return []
        sev = min(1.0, 0.3 + traj.turn_total_deg / 1800.0)
        return [RuleSignal(
            rule="circular_motion", severity=round(sev, 3),
            description=(f"turned {traj.turn_total_deg:.0f} deg in total "
                         "while staying in a small area"),
        )]

    def rule_close_proximity(self, nearest_px: float) -> list[RuleSignal]:
        if nearest_px > 60.0:
            return []
        sev = min(1.0, 0.35 + (60.0 - nearest_px) / 120.0)
        return [RuleSignal(
            rule="close_proximity", severity=round(sev, 3),
            description=(f"another tracked object is {nearest_px:.0f} px "
                         "away (close interaction)"),
        )]

    def rule_loitering(self, snap: MovementSnapshot, traj: TrajectoryStats) -> list[RuleSignal]:
        if traj.dwell_seconds < self.cfg.loiter_seconds:
            return []
        # Perspective-safe definition: an object that has stayed within a
        # couple of its own body lengths for the whole dwell is stationary in
        # the scene, however many pixels a distant object seems to move.
        size = math.hypot(*snap.bbox_wh) or 1.0
        if traj.net_displacement_px > self.cfg.loiter_stationary_factor * size:
            return []
        if traj.mean_speed_px_s >= 25.0:
            # In a moving-camera scene a followed car stays put on screen at
            # 100+ px/s; only a genuinely stopped object stays under this.
            return []
        sev = min(1.0, traj.dwell_seconds / (self.cfg.loiter_seconds * 6) * 0.8 + 0.2)
        return [RuleSignal(
            rule="loitering",
            severity=round(sev, 3),
            description=(f"only moved {traj.net_displacement_px:.0f} px in "
                         f"{traj.dwell_seconds:.1f} s (loitering/dwelling)"),
        )]
