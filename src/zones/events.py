"""Zone lifecycle: entry, exit, dwell, repeated entry, with miss absorption.

One `ZoneEventTracker` runs per analysis session. It receives the observed
centroid of every reported track each frame and emits events only when state
changes:

* `zone_entry` once per continuous presence (no duplicate entry events),
* `zone_exit` after a short detector gap, so one missed frame does not end a
  presence,
* `zone_dwell` once when the per-zone threshold is crossed,
* `zone_repeat_entry` when the same track re-enters within the window.

Overlapping zones are independent: a point inside two zones creates one
presence per zone. Per-zone alert cooldowns suppress repeated dwell/repeat
alerts without losing the lifecycle event. `finalize()` closes every open
presence at end of video.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from src.zones.model import Zone


@dataclass
class Presence:
    zone: Zone
    track_id: int
    entered_frame: int
    last_seen_frame: int
    dwell_s: float = 0.0
    entries: int = 1
    dwell_fired: bool = False
    class_name: str | None = None


@dataclass
class ZoneEventTracker:
    zones: list[Zone]
    miss_tolerance_frames: int = 8
    repeat_window_s: float = 60.0
    _presence: dict[tuple[int, str], Presence] = field(default_factory=dict)
    _last_exit: dict[tuple[int, str], tuple[int, int]] = field(default_factory=dict)
    _cooldown: dict[tuple[int, str, str], int] = field(default_factory=dict)
    _last_frame: int = 0

    def _event(self, kind: str, presence: Presence, frame_idx: int,
               fps: float, *, alert: bool) -> dict:
        zone = presence.zone
        return {
            "type": kind,
            "zone_id": zone.id,
            "zone_name": zone.name,
            "zone_type": zone.zone_type,
            "camera": zone.camera or None,
            "restricted": zone.restricted,
            "severity": zone.severity,
            "track_id": presence.track_id,
            "frame_idx": int(frame_idx),
            "ts_s": round(frame_idx / max(fps, 1e-6), 3),
            "dwell_s": round(presence.dwell_s, 3),
            "threshold_s": zone.dwell_seconds,
            "entries": presence.entries,
            "class_name": presence.class_name,
            "class_allowed": zone.class_allowed(presence.class_name),
            "access": zone.access_verdict(presence.class_name),
            "alert": bool(alert),
            "cooldown_s": zone.cooldown_seconds,
        }

    def _alert(self, kind: str, zone: Zone, track_id: int,
               frame_idx: int, fps: float) -> bool:
        """True when this alert type is allowed now (per-zone cooldown)."""
        cooldown_frames = int(round(max(0.0, zone.cooldown_seconds)
                                    * max(fps, 1e-6)))
        if cooldown_frames <= 0:
            return True
        key = (track_id, zone.id, kind)
        last = self._cooldown.get(key)
        if last is not None and frame_idx - last < cooldown_frames:
            return False
        self._cooldown[key] = int(frame_idx)
        return True

    def _close(self, key: tuple[int, str], frame_idx: int, fps: float,
               reason: str) -> list[dict]:
        presence = self._presence.pop(key, None)
        if presence is None:
            return []
        alert = bool(presence.zone.exit_rules.get("alert", True))
        event = self._event("zone_exit", presence, frame_idx, fps, alert=alert)
        event["reason"] = reason
        self._last_exit[key] = (frame_idx, presence.entries)
        return [event]

    def tick(self, frame_idx: int, fps: float) -> list[dict]:
        """Age every presence; close those unseen beyond the tolerance."""
        self._last_frame = max(self._last_frame, int(frame_idx))
        events: list[dict] = []
        for key, presence in list(self._presence.items()):
            gap = frame_idx - presence.last_seen_frame
            if gap > self.miss_tolerance_frames:
                events += self._close(key, frame_idx, fps, "missed")
        return events

    def update(self, track_id: int, centroid: tuple[float, float],
               frame_idx: int, fps: float,
               frame_size: tuple[int, int],
               class_name: str | None = None,
               box_wh: tuple[float, float] = (0.0, 0.0)) -> list[dict]:
        """Observe one track; return the events caused by this observation."""
        self._last_frame = max(self._last_frame, int(frame_idx))
        events: list[dict] = []
        hits = [z for z in self.zones
                if z.enabled and z.contains(centroid, frame_size)]
        hit_ids = {z.id for z in hits}
        current = {key for key in self._presence if key[0] == track_id}

        # Leaving a zone (or moving out of an overlapping pair) closes only
        # the presences that no longer contain the track.
        for key in current:
            if key[1] not in hit_ids:
                events += self._close(key, frame_idx, fps, "left_zone")

        for zone in hits:
            key = (track_id, zone.id)
            presence = self._presence.get(key)
            if presence is None:
                previous = self._last_exit.get(key)
                entries = 1
                if previous is not None:
                    gap_s = (frame_idx - previous[0]) / max(fps, 1e-6)
                    if gap_s <= self.repeat_window_s:
                        entries = previous[1] + 1
                presence = Presence(zone=zone, track_id=track_id,
                                    entered_frame=int(frame_idx),
                                    last_seen_frame=int(frame_idx),
                                    entries=entries, class_name=class_name)
                self._presence[key] = presence
                entry_alert = bool(zone.entry_rules.get("alert", True))
                events.append(self._event("zone_entry", presence, frame_idx,
                                          fps, alert=entry_alert))
                if entries > 1 and self._alert("zone_repeat_entry", zone,
                                               track_id, frame_idx, fps):
                    events.append(self._event("zone_repeat_entry", presence,
                                              frame_idx, fps, alert=True))
            else:
                dt = max(0.0, (frame_idx - presence.last_seen_frame)
                         / max(fps, 1e-6))
                presence.dwell_s += dt
                presence.last_seen_frame = int(frame_idx)
                if class_name:
                    presence.class_name = class_name

            if (zone.dwell_seconds > 0 and not presence.dwell_fired
                    and presence.dwell_s >= zone.dwell_seconds):
                presence.dwell_fired = True
                if self._alert("zone_dwell", zone, track_id, frame_idx, fps):
                    events.append(self._event("zone_dwell", presence,
                                              frame_idx, fps, alert=True))
        return events

    def finalize(self, frame_idx: int, fps: float) -> list[dict]:
        """Close every open presence at end of video (EOF inside a zone)."""
        events: list[dict] = []
        for key in list(self._presence):
            events += self._close(key, frame_idx, fps, "end_of_video")
        return events

    def context(self, track_id: int, frame_idx: int | None = None,
                fps: float | None = None) -> list[dict]:
        """Current per-zone state for one track, for the rule engine."""
        out = []
        for (tid, _), presence in self._presence.items():
            if tid != track_id:
                continue
            zone = presence.zone
            out.append({
                "zone_id": zone.id, "zone_name": zone.name,
                "zone_type": zone.zone_type, "camera": zone.camera,
                "restricted": zone.restricted,
                "severity": zone.severity,
                "severity_score": zone.severity_score(),
                "dwell_s": round(presence.dwell_s, 3),
                "threshold_s": zone.dwell_seconds,
                "entries": presence.entries,
                "class_name": presence.class_name,
                "class_allowed": zone.class_allowed(presence.class_name),
                "access_rule": zone.access_rule,
                "access": zone.access_verdict(presence.class_name),
                "cooldown_s": zone.cooldown_seconds,
                "entry_alert": bool(zone.entry_rules.get("alert", True)),
                "exit_alert": bool(zone.exit_rules.get("alert", True)),
                "just_entered": presence.entered_frame == presence.last_seen_frame,
                "frame_idx": (int(frame_idx) if frame_idx is not None
                              else presence.last_seen_frame),
                "fps": (float(fps) if fps is not None else 1.0),
            })
        return out
