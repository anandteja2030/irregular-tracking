"""Stage 4 - advanced movement intelligence.

This module analyses the movement of every tracked object without changing the
tracking engine. It is additive: the tracker still produces the identities and
trajectories; this layer measures what each identity does over time.

Measured per track
------------------
position, direction, speed, acceleration, deceleration, sudden stops,
direction changes, erratic movement, repeated paths, back-and-forth movement,
circular movement (when it can be measured reliably), loitering, long
stationary periods, zone entry / exit / dwell / transitions, proximity to
other visible objects, group movement, trajectory changes, and an evidence
based classification of why a track disappeared.

Quality rules
-------------
* Speed uses the real time between samples. A sample interval comes from the
  frame timestamp when the source supplies one, else from frame index / fps.
  Equal frame steps are never assumed when the timestamps differ.
* Speeds and headings are exponentially smoothed over time, not frame count,
  so a variable frame interval does not change the smoothing.
* Every distance is pixels and every speed is pixels per second. No physical
  unit is reported: the cameras are not geometrically calibrated.
* Proximity is a pixel distance between visible objects. It never implies
  confrontation, theft, aggression or intent.

All thresholds live in ``config.MovementConfig``.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable

from config.config import MovementConfig, load_config

SPEED_UNIT = "px/s"
DISTANCE_UNIT = "px"
_CAUSES = ("left_view", "occluded", "detector_miss", "tracker_loss",
           "uncertain_disappearance")

_LIMITS = [
    "Distances and speeds are pixel measurements; the camera is not "
    "geometrically calibrated.",
    "A pixel distance near another object is not evidence of an interaction, "
    "confrontation, theft or intent.",
    "Group movement is a co-movement measurement of nearby tracks with similar "
    "heading and speed, not a claim about who belongs together.",
    "Circular movement is reported only when the path length and radius are "
    "large enough for the turn to be distinguishable from detector noise.",
    "The disappearance cause is an inference from measured evidence, not a "
    "certainty; every possible cause stays listed.",
]


def _finite(value) -> float | None:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _round(value, digits: int = 1):
    out = _finite(value)
    return None if out is None else round(out, digits)


def _bear(dx: float, dy: float) -> float:
    """Image bearing: 0 deg = right, counter-clockwise positive."""
    return (math.degrees(math.atan2(-dy, dx)) + 360.0) % 360.0


def _angle_delta(a: float, b: float) -> float:
    """Shortest signed difference a - b in [-180, 180)."""
    return (a - b + 540.0) % 360.0 - 180.0


def _heading_ema(previous: float | None, sample: float, alpha: float) -> float:
    if previous is None:
        return sample % 360.0
    return (previous + alpha * _angle_delta(sample, previous)) % 360.0


def _medium_heading(angles: Iterable[float]) -> float | None:
    values = [a for a in angles if a is not None]
    if not values:
        return None
    x = sum(math.cos(math.radians(a)) for a in values)
    y = sum(math.sin(math.radians(a)) for a in values)
    if abs(x) < 1e-9 and abs(y) < 1e-9:
        return None
    return math.degrees(math.atan2(y, x)) % 360.0


def _resample(points: list[tuple[float, float]], count: int = 12
              ) -> list[tuple[float, float]]:
    """Resample a polyline to `count` points at equal arc-length steps."""
    if len(points) < 2:
        return list(points)
    lengths = [0.0]
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        lengths.append(lengths[-1] + math.hypot(x2 - x1, y2 - y1))
    total = lengths[-1]
    if total <= 1e-9:
        return [points[0]] * count
    out: list[tuple[float, float]] = []
    j = 0
    for i in range(count):
        target = total * i / max(count - 1, 1)
        while j < len(lengths) - 2 and lengths[j + 1] < target:
            j += 1
        span = lengths[j + 1] - lengths[j]
        t = 0.0 if span <= 1e-9 else (target - lengths[j]) / span
        x = points[j][0] + t * (points[j + 1][0] - points[j][0])
        y = points[j][1] + t * (points[j + 1][1] - points[j][1])
        out.append((x, y))
    return out


def _path_distance(a: list[tuple[float, float]], b: list[tuple[float, float]]
                   ) -> float | None:
    """Symmetric mean point distance of two resampled polylines.

    This is a scale-relative trajectory similarity measure: two legs match only
    when their shape and travel direction agree, not merely when they pass the
    same place.
    """
    if len(a) < 2 or len(b) < 2:
        return None
    ra, rb = _resample(a), _resample(b)
    # The comparison follows the travel direction: a path walked the opposite
    # way is a different trajectory even when it covers the same pixels.
    return sum(math.hypot(x1 - x2, y1 - y2)
               for (x1, y1), (x2, y2) in zip(ra, rb)) / len(ra)


@dataclass
class _Point:
    frame: int
    ts: float
    x: float
    y: float
    w: float
    h: float
    confidence: float | None = None


@dataclass
class _State:
    track_id: int
    points: list[_Point]
    speeds: list[tuple[float, float]] = None      # (ts, smoothed px/s)
    class_name: str | None = None
    speed: float | None = None
    acceleration: float | None = None
    heading: float | None = None
    stationary_s: float = 0.0
    stationary_start_ts: float | None = None
    stop_reported: bool = False
    stops: list = None
    direction_changes: list = None
    last_change_ts: float | None = None
    zone: str | None = None
    zone_seconds: dict = None
    zone_entries: int = 0
    zone_exits: int = 0
    zone_transitions: list = None
    last_zone_exit: str | None = None
    nearest_px: float | None = None
    nearest_track: int | None = None
    close_seconds: float = 0.0
    ts_source: str = "frame_index/fps"

    def __post_init__(self):
        self.speeds = [] if self.speeds is None else self.speeds
        self.stops = [] if self.stops is None else self.stops
        self.direction_changes = ([] if self.direction_changes is None
                                  else self.direction_changes)
        self.zone_seconds = {} if self.zone_seconds is None else self.zone_seconds
        self.zone_transitions = ([] if self.zone_transitions is None
                                 else self.zone_transitions)


class TrackMovementAnalyzer:
    """Accumulates movement measurements for every tracked object.

    One instance runs per session. Feed every reported visible track to
    :meth:`observe_frame`; read :meth:`frame_features` for the current values
    and :meth:`profiles` once at the end of the run.
    """

    def __init__(self, config: MovementConfig | None = None):
        self.cfg = config or load_config().movement
        self._state: dict[int, _State] = {}
        self._pairs: dict[tuple[int, int], dict] = {}
        self._co_pairs: dict[tuple[int, int], dict] = {}
        self._frame_ts: dict[int, float] = {}
        self._last_frame_idx: int | None = None
        self._last_ts: float | None = None
        self._end_frame = 0
        self._end_info: dict[int, dict] = {}
        self._zone_events: list[dict] = []

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _pair_key(a: int, b: int) -> tuple[int, int]:
        return (a, b) if a < b else (b, a)

    def _state_for(self, track_id: int) -> _State:
        state = self._state.get(track_id)
        if state is None:
            state = _State(track_id=int(track_id), points=[])
            self._state[int(track_id)] = state
        return state

    @staticmethod
    def _point_before(state: _State, ts: float) -> _Point | None:
        for point in reversed(state.points):
            if point.ts <= ts + 1e-9:
                return point
        return None

    def _window(self, state: _State, p: _Point, span_s: float) -> tuple[float, float] | None:
        ref = self._point_before(state, p.ts - max(span_s, 1e-3))
        if ref is None or ref is p:
            return None
        dt = p.ts - ref.ts
        if dt <= 1e-6:
            return None
        return math.hypot(p.x - ref.x, p.y - ref.y) / dt, dt

    def _heading_before(self, state: _State, ts: float) -> float | None:
        point = self._point_before(state, ts)
        if point is None:
            return None
        older = self._point_before(state, point.ts - self.cfg.heading_window_s)
        if older is None or older is point:
            return None
        dx, dy = point.x - older.x, point.y - older.y
        if math.hypot(dx, dy) < 0.5:
            return None
        return _bear(dx, dy)

    def _trim(self, state: _State) -> None:
        if len(state.points) > self.cfg.point_buffer:
            del state.points[:len(state.points) - self.cfg.point_buffer]
        if len(state.speeds) > self.cfg.speed_buffer:
            del state.speeds[:len(state.speeds) - self.cfg.speed_buffer]

    # ------------------------------------------------------------- ingest
    def observe_frame(self, tracks: list, frame_idx: int, fps: float,
                      ts_s: float | None = None,
                      zones: dict[int, str | None] | None = None,
                      ) -> dict[int, dict]:
        """Measure one frame of visible tracks.

        `tracks` only needs `track_id`, `centroid` and `box_wh`; `class_name`
        and `confidence` are used when present. `ts_s` is the real capture time
        of this frame. When it is None the frame index divided by fps is used,
        and the profile says so.
        """
        fps = max(float(fps or 0.0), 1e-6)
        timestamp = (float(ts_s) if ts_s is not None
                     else float(frame_idx) / fps)
        source = "frame_timestamp" if ts_s is not None else "frame_index/fps"
        self._frame_ts[int(frame_idx)] = timestamp
        self._end_frame = max(self._end_frame, int(frame_idx))
        zones = zones or {}
        now = [t for t in tracks if getattr(t, "track_id", None) is not None]
        frame_dt = max(timestamp - self._last_ts, 0.0) \
            if self._last_ts is not None else 0.0
        self._last_ts = timestamp
        self._last_frame_idx = int(frame_idx)

        for track in now:
            track_id = int(track.track_id)
            cx, cy = track.centroid
            w, h = getattr(track, "box_wh", (0.0, 0.0))
            state = self._state_for(track_id)
            state.class_name = getattr(track, "class_name", None) or state.class_name
            state.ts_source = source
            p = _Point(frame=int(frame_idx), ts=timestamp, x=float(cx),
                       y=float(cy), w=float(w), h=float(h),
                       confidence=_finite(getattr(track, "confidence", None)))
            previous = state.points[-1] if state.points else None
            state.points.append(p)
            self._ingest(state, p, previous)
            zone_name = zones.get(track_id)
            self._observe_zone(state, zone_name, frame_dt, frame_idx)
            self._trim(state)

        self._observe_pairs(now, frame_dt)
        self._observe_groups(now, frame_dt)
        return {t.track_id: self.frame_features(int(t.track_id))
                for t in now}

    def _ingest(self, state: _State, p: _Point, previous: _Point | None) -> None:
        if previous is None or p.ts <= previous.ts:
            return
        dt = p.ts - previous.ts
        windowed = self._window(state, p, self.cfg.speed_window_s)
        instant = math.hypot(p.x - previous.x, p.y - previous.y) / dt
        raw_speed = windowed[0] if windowed is not None else instant
        alpha = 1.0 - math.exp(-dt / max(self.cfg.speed_smoothing_s, 1e-3))
        previous_speed = state.speed
        state.speed = (raw_speed if previous_speed is None
                       else previous_speed + alpha * (raw_speed - previous_speed))
        if previous_speed is not None:
            measured = (state.speed - previous_speed) / dt
            state.acceleration = (measured if state.acceleration is None
                                  else state.acceleration + alpha
                                  * (measured - state.acceleration))
        state.speeds.append((p.ts, state.speed))

        heading_sample = self._heading_before(state, p.ts)
        if heading_sample is not None:
            state.heading = _heading_ema(state.heading, heading_sample, alpha)
            self._observe_change(state, p)

        # Stationary time and a persistent sudden stop.
        if state.speed is not None and state.speed <= self.cfg.stop_speed_px_s:
            if state.stationary_s <= 0:
                state.stationary_start_ts = p.ts
            state.stationary_s += dt
            if (not state.stop_reported
                    and state.stationary_s >= self.cfg.sudden_stop_persist_s):
                self._record_stop(state, p)
        else:
            was_stationary = state.stationary_s > 0
            state.stationary_s = 0.0
            state.stationary_start_ts = None
            state.stop_reported = False
            if was_stationary and state.speed is not None \
                    and state.speed >= self.cfg.moving_speed_px_s:
                state.speeds.append((p.ts, state.speed))

    def _record_stop(self, state: _State, p: _Point) -> None:
        onset = state.stationary_start_ts
        if onset is None:
            return
        lookback = max(onset - self.cfg.sudden_stop_lookback_s, 0.0)
        prior = [(ts, v) for ts, v in state.speeds
                 if lookback <= ts <= onset + 1e-9]
        if not prior:
            return
        peak_ts, peak = max(prior, key=lambda item: item[1])
        if peak < self.cfg.sudden_stop_min_speed_px_s:
            return
        elapsed = max(onset - peak_ts, 1e-3)
        state.stops.append({
            "frame": int(p.frame),
            "ts_s": round(p.ts, 3),
            "from_speed_px_s": round(float(peak), 1),
            "to_speed_px_s": round(float(state.speed or 0.0), 1),
            "deceleration_px_s2": round(-(peak - float(state.speed or 0.0))
                                        / elapsed, 1),
            "stationary_s": round(state.stationary_s, 2),
            "unit": SPEED_UNIT,
        })
        state.stop_reported = True

    def _observe_change(self, state: _State, p: _Point) -> None:
        if state.heading is None:
            return
        reference = self._heading_before(state, p.ts - 0.35)
        if reference is None:
            return
        delta = abs(_angle_delta(state.heading, reference))
        if delta < self.cfg.direction_change_deg:
            return
        if (state.last_change_ts is not None
                and p.ts - state.last_change_ts < self.cfg.direction_change_cooldown_s):
            return
        state.direction_changes.append({
            "frame": int(p.frame),
            "ts_s": round(p.ts, 3),
            "from_deg": round(reference, 1),
            "to_deg": round(state.heading, 1),
            "change_deg": round(delta, 1),
        })
        state.last_change_ts = p.ts

    def _observe_zone(self, state: _State, zone_name: str | None,
                      frame_dt: float, frame_idx: int) -> None:
        previous = state.zone
        if frame_dt > 0 and zone_name:
            state.zone_seconds[zone_name] = (
                state.zone_seconds.get(zone_name, 0.0) + frame_dt)
        if zone_name == previous:
            return
        if zone_name is not None:
            state.zone_entries += 1
            if previous is not None:
                state.zone_transitions.append({
                    "from": previous, "to": zone_name,
                    "frame": int(frame_idx)})
            elif state.last_zone_exit is not None:
                state.zone_transitions.append({
                    "from": state.last_zone_exit, "to": zone_name,
                    "frame": int(frame_idx)})
        elif previous is not None:
            state.zone_exits += 1
            state.last_zone_exit = previous
        state.zone = zone_name

    def _observe_pairs(self, tracks: list, frame_dt: float) -> None:
        for i, a in enumerate(tracks):
            for b in tracks[i + 1:]:
                ax, ay = a.centroid
                bx, by = b.centroid
                distance = math.hypot(ax - bx, ay - by)
                key = self._pair_key(int(a.track_id), int(b.track_id))
                entry = self._pairs.setdefault(key, {
                    "a": key[0], "b": key[1],
                    "min_distance_px": distance, "measured_seconds": 0.0,
                    "below_seconds": 0.0,
                })
                entry["min_distance_px"] = min(entry["min_distance_px"], distance)
                entry["measured_seconds"] += frame_dt
                if distance <= self.cfg.proximity_px:
                    entry["below_seconds"] += frame_dt
                for track, other in ((a, b), (b, a)):
                    state = self._state_for(int(track.track_id))
                    if state.nearest_px is None or distance < state.nearest_px:
                        state.nearest_px = distance
                        state.nearest_track = int(other.track_id)
                    if distance <= self.cfg.proximity_px:
                        state.close_seconds += frame_dt

    def _observe_groups(self, tracks: list, frame_dt: float) -> None:
        """Accumulate co-movement of nearby tracks with similar motion.

        This is a measured cluster, not a claim that the objects know each
        other. A pair qualifies only while both are moving, close together and
        heading in a similar direction at a similar speed.
        """
        for i, a in enumerate(tracks):
            sa = self._state_for(int(a.track_id))
            for b in tracks[i + 1:]:
                sb = self._state_for(int(b.track_id))
                if sa.heading is None or sb.heading is None:
                    continue
                if (sa.speed or 0.0) < self.cfg.moving_speed_px_s \
                        or (sb.speed or 0.0) < self.cfg.moving_speed_px_s:
                    continue
                distance = math.hypot(a.centroid[0] - b.centroid[0],
                                      a.centroid[1] - b.centroid[1])
                if distance > self.cfg.group_radius_px:
                    continue
                if abs(_angle_delta(sa.heading, sb.heading)) > \
                        self.cfg.group_heading_tolerance_deg:
                    continue
                slower = min(sa.speed or 0.0, sb.speed or 0.0)
                faster = max(sa.speed or 0.0, sb.speed or 0.0)
                if faster <= 0 or slower / faster < self.cfg.group_speed_ratio:
                    continue
                key = self._pair_key(int(a.track_id), int(b.track_id))
                entry = self._co_pairs.setdefault(key, {
                    "a": key[0], "b": key[1], "seconds": 0.0,
                    "separation_sum_px": 0.0, "samples": 0,
                })
                entry["seconds"] += frame_dt
                entry["separation_sum_px"] += distance
                entry["samples"] += 1

    # ------------------------------------------------------------ per frame
    def frame_features(self, track_id: int) -> dict:
        state = self._state.get(int(track_id))
        if state is None:
            return {}
        current = state.points[-1] if state.points else None
        return {
            "track_id": int(track_id),
            "frame": current.frame if current else None,
            "ts_s": round(current.ts, 3) if current else None,
            "speed_px_s": _round(state.speed, 1),
            "direction_deg": _round(state.heading, 1),
            "acceleration_px_s2": _round(state.acceleration, 1),
            "stationary_s": _round(state.stationary_s, 2),
            "sudden_stop": bool(state.stops),
            "direction_change": bool(state.direction_changes),
            "nearest_px": _round(state.nearest_px, 1),
            "nearest_track_id": state.nearest_track,
            "zone": state.zone,
            "timestamp_source": state.ts_source,
            "speed_unit": SPEED_UNIT,
            "flags": {
                "sudden_stop": bool(state.stops),
                "direction_change": bool(state.direction_changes),
            },
        }

    # -------------------------------------------------------------- profile
    def note_end(self, track_id: int, *, end_reason: str | None = None,
                 last_frame: int | None = None, gap_frames: int = 0,
                 confidence: float | None = None) -> None:
        """Record the tracker's end state for the disappearance assessment."""
        self._end_info[int(track_id)] = {
            "end_reason": end_reason,
            "last_frame": last_frame,
            "gap_frames": int(gap_frames),
            "confidence": _finite(confidence),
        }

    def note_zone_events(self, events: list[dict]) -> None:
        self._zone_events = list(events or [])

    def profiles(self, frame_size: tuple[int, int] = (0, 0),
                 end_info: dict[int, dict] | None = None) -> list[dict]:
        """Build one measured movement profile per track."""
        if end_info:
            for track_id, info in end_info.items():
                merged = dict(self._end_info.get(int(track_id)) or {})
                merged.update({k: v for k, v in info.items() if v is not None})
                self._end_info[int(track_id)] = merged
        return [self._profile(track_id, state, frame_size)
                for track_id, state in sorted(self._state.items())]

    def _profile(self, track_id: int, state: _State,
                 frame_size: tuple[int, int]) -> dict:
        points = state.points
        cfg = self.cfg
        if not points:
            return {"track_id": track_id, "available": False}
        size = self._object_size(points)
        first, last = points[0], points[-1]
        travel = [(p.x, p.y) for p in points]
        path_length = sum(math.hypot(b[0] - a[0], b[1] - a[1])
                          for a, b in zip(travel, travel[1:]))
        net = math.hypot(last.x - first.x, last.y - first.y)
        extents = self._extents(travel)
        dt_values = [b.ts - a.ts for a, b in zip(points, points[1:])
                     if b.ts - a.ts > 1e-6]
        median_dt = self._median(dt_values) if dt_values else None
        irregular = bool(dt_values and median_dt
                         and max(dt_values) > 1.5 * median_dt)
        dropped = sum(1 for dt in dt_values
                      if median_dt and dt > 1.5 * median_dt)
        speeds = [v for _, v in state.speeds if v is not None]
        accelerations = []
        for (t1, v1), (t2, v2) in zip(state.speeds, state.speeds[1:]):
            gap = t2 - t1
            if gap > 1e-6:
                accelerations.append((v2 - v1) / gap)
        max_accel = max([a for a in accelerations if a > 0], default=None)
        max_decel = min([a for a in accelerations if a < 0], default=None)
        speed_by_ts = dict(state.speeds)
        moving_seconds = sum(
            b.ts - a.ts for a, b in zip(points, points[1:])
            if (speed_by_ts.get(b.ts) or 0.0) >= cfg.moving_speed_px_s)
        stationary_runs = self._stationary_runs(points, speeds_ts=state.speeds)
        longest_stationary = max(stationary_runs, default=0.0)
        repeated = self._repeated_path(points, size, state)
        back_forth = self._back_and_forth(points, size)
        circular = self._circular(points, size)
        erratic = self._erratic(points, size)
        loiter = self._loitering(points, size, state)
        proximity = self._proximity(track_id)
        group = self._group(track_id)
        zones = self._zones(track_id, state)
        disappearance = self._disappearance(
            track_id, points, size, frame_size)
        direction_changes = self._dedupe_changes(state.direction_changes)

        return {
            "track_id": int(track_id),
            "class_name": state.class_name,
            "available": True,
            "first_frame": int(first.frame),
            "last_frame": int(last.frame),
            "n_points": len(points),
            "duration_s": round(last.ts - first.ts, 2),
            "timestamp": {
                "source": state.ts_source,
                "mean_interval_s": _round(
                    sum(dt_values) / len(dt_values), 4) if dt_values else None,
                "min_interval_s": _round(min(dt_values), 4) if dt_values else None,
                "max_interval_s": _round(max(dt_values), 4) if dt_values else None,
                "irregular": irregular,
                "long_intervals": dropped,
                "note": ("Speeds use the measured interval between frames, not "
                         "an assumed constant frame step."),
            },
            "position": {
                "start": [round(first.x, 1), round(first.y, 1)],
                "end": [round(last.x, 1), round(last.y, 1)],
                "net_displacement": _round(net),
                "path_length": _round(path_length),
                "extent_x": _round(extents[0]),
                "extent_y": _round(extents[1]),
                "unit": DISTANCE_UNIT,
            },
            "kinematics": {
                "mean_speed": _round(self._mean(speeds)),
                "median_speed": _round(self._median(speeds)),
                "max_speed": _round(max(speeds) if speeds else None),
                "mean_acceleration": _round(self._mean(accelerations)),
                "max_acceleration": _round(max_accel),
                "max_deceleration": _round(max_decel),
                "moving_seconds": _round(moving_seconds),
                "stationary_seconds": _round(sum(stationary_runs)),
                "longest_stationary_seconds": _round(longest_stationary),
                "speed_unit": SPEED_UNIT,
                "acceleration_unit": "px/s^2",
                "note": "Pixels per second; no physical unit is claimed.",
            },
            "events": {
                "sudden_stops": state.stops[-20:],
                "direction_changes": direction_changes[-20:],
                "trajectory_segments": self._segments(direction_changes),
            },
            "flags": {
                "sudden_stop": bool(state.stops),
                "deceleration": (max_decel is not None
                                 and max_decel <= -200.0),
                "direction_change": bool(direction_changes),
                "erratic": erratic["detected"],
                "repeated_path": repeated["detected"],
                "back_and_forth": back_forth["detected"],
                "circular": circular["detected"],
                "loitering": loiter["detected"],
                "long_stationary": longest_stationary >= cfg.long_stationary_s,
                "proximity": bool(proximity["pairs"]),
                "group_movement": group["detected"],
            },
            "erratic": erratic,
            "repeated_path": repeated,
            "back_and_forth": back_forth,
            "circular": circular,
            "loitering": loiter,
            "long_stationary": {
                "detected": longest_stationary >= cfg.long_stationary_s,
                "seconds": _round(longest_stationary),
                "threshold_s": cfg.long_stationary_s,
            },
            "zones": zones,
            "proximity": proximity,
            "group": group,
            "disappearance": disappearance,
            "object_size": _round(size),
            "limits": list(_LIMITS),
            "created_ts": None,
        }

    # ----------------------------------------------------------- calculators
    @staticmethod
    def _mean(values: list[float]) -> float | None:
        values = [v for v in values if v is not None and math.isfinite(v)]
        return sum(values) / len(values) if values else None

    @staticmethod
    def _median(values: list[float]) -> float | None:
        values = sorted(v for v in values if v is not None and math.isfinite(v))
        if not values:
            return None
        mid = len(values) // 2
        return values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2

    @staticmethod
    def _object_size(points: list[_Point]) -> float:
        diagonals = [math.hypot(p.w, p.h) for p in points if p.w > 0 or p.h > 0]
        return TrackMovementAnalyzer._median(diagonals) or 1.0

    @staticmethod
    def _extents(points: list[tuple[float, float]]) -> tuple[float, float]:
        xs = [x for x, _ in points]
        ys = [y for _, y in points]
        return max(xs) - min(xs), max(ys) - min(ys)

    def _stationary_runs(self, points: list[_Point],
                         speeds_ts: list[tuple[float, float]] | None = None
                         ) -> list[float]:
        """Continuous stopped time using measured intervals between samples."""
        if len(points) < 2:
            return []
        speed_by_ts = dict(speeds_ts or [])
        runs: list[float] = []
        current = 0.0
        for a, b in zip(points, points[1:]):
            dt = b.ts - a.ts
            speed = speed_by_ts.get(b.ts)
            if speed is None or speed > self.cfg.stop_speed_px_s:
                if current > 0:
                    runs.append(current)
                current = 0.0
            else:
                current += dt
        if current > 0:
            runs.append(current)
        return runs

    def _repeated_path(self, points: list[_Point], size: float,
                       state: _State) -> dict:
        """Compare equal-duration path legs with a shape similarity measure."""
        cfg = self.cfg
        legs: list[list[_Point]] = []
        window = max(cfg.repeated_segment_s, 1e-3)
        current: list[_Point] = []
        start_ts = points[0].ts
        for point in points:
            current.append(point)
            if point.ts - start_ts >= window:
                legs.append(current)
                current = []
                start_ts = point.ts
        if current:
            legs.append(current)
        usable = [leg for leg in legs if len(leg) >= 3
                  and sum(math.hypot(b.x - a.x, b.y - a.y)
                          for a, b in zip(leg, leg[1:]))
                  >= max(cfg.repeated_min_leg_px, size)]
        threshold = max(cfg.repeated_similarity_px, size * 0.35)
        matches = []
        cycles = 0
        similar = 0
        for i, a in enumerate(usable):
            for b in usable[i + 1:]:
                if b[0].ts - a[-1].ts < cfg.repeated_min_gap_s:
                    continue
                distance = _path_distance([(p.x, p.y) for p in a],
                                          [(p.x, p.y) for p in b])
                if distance is None:
                    continue
                cycles += 1
                is_similar = distance <= threshold
                similar += int(is_similar)
                if len(matches) < 8:
                    matches.append({
                        "first_ts_s": round(a[0].ts, 2),
                        "second_ts_s": round(b[0].ts, 2),
                        "mean_distance_px": round(distance, 2),
                        "similar": is_similar,
                    })
        detected = (cycles >= cfg.repeated_min_cycles
                    and similar >= cfg.repeated_min_cycles)
        return {
            "detected": bool(detected),
            "legs": len(usable),
            "compared_pairs": cycles,
            "similar_pairs": similar,
            "threshold_px": round(threshold, 2),
            "leg_seconds": cfg.repeated_segment_s,
            "measure": "resampled path mean distance (shape and direction)",
            "matches": matches,
            "note": ("A return to the same place is not counted by itself. The "
                     "measured path legs must also have a similar shape and "
                     "travel direction."),
        }

    def _back_and_forth(self, points: list[_Point], size: float) -> dict:
        cfg = self.cfg
        if len(points) < 4:
            return {"detected": False, "reversals": 0, "axis_deg": None,
                    "amplitude_px": None, "note": "not enough samples"}
        # Dominant axis from the connected extents: the direction of travel.
        start, end = points[0], points[-1]
        best = (start.x, start.y, end.x, end.y)
        best_span = math.hypot(end.x - start.x, end.y - start.y)
        for i in range(0, max(1, len(points) - 3), 2):
            for j in range(i + 3, len(points), 3):
                span = math.hypot(points[j].x - points[i].x,
                                  points[j].y - points[i].y)
                if span > best_span:
                    best_span, best = span, (points[i].x, points[i].y,
                                              points[j].x, points[j].y)
        ux, uy = best[2] - best[0], best[3] - best[1]
        norm = math.hypot(ux, uy)
        if norm <= 1e-6:
            return {"detected": False, "reversals": 0, "axis_deg": None,
                    "amplitude_px": None, "note": "path has no clear axis"}
        ux, uy = ux / norm, uy / norm
        projected = [((p.x - points[0].x) * ux + (p.y - points[0].y) * uy,
                      p.ts) for p in points]
        amplitude = max(cfg.back_forth_amplitude_px, size * 0.75)
        reversals = 0
        direction = 0
        peak = projected[0][0]
        trough = projected[0][0]
        for value, _ in projected[1:]:
            if direction >= 0 and value > peak:
                peak = value
            elif direction <= 0 and value < trough:
                trough = value
            if direction >= 0 and peak - value >= amplitude:
                reversals += 1
                direction = -1
                trough = value
            elif direction <= 0 and value - trough >= amplitude:
                reversals += 1
                direction = 1
                peak = value
        return {
            "detected": reversals >= cfg.back_forth_min_reversals,
            "reversals": reversals,
            "axis_deg": round(_bear(ux, uy), 1),
            "amplitude_px": round(amplitude, 1),
            "travel_px": round(max(projected)[0] - min(projected)[0], 1),
            "note": ("Counts sign changes of travel along the dominant axis, "
                     "not returns to one pixel."),
        }

    def _circular(self, points: list[_Point], size: float) -> dict:
        cfg = self.cfg
        travel = [(p.x, p.y) for p in points]
        path_length = sum(math.hypot(b[0] - a[0], b[1] - a[1])
                          for a, b in zip(travel, travel[1:]))
        net = math.hypot(points[-1].x - points[0].x,
                         points[-1].y - points[0].y)
        cx = sum(x for x, _ in travel) / len(travel)
        cy = sum(y for _, y in travel) / len(travel)
        radius = (sum(math.hypot(x - cx, y - cy) for x, y in travel)
                  / len(travel))
        total_turn = 0.0
        for a, b, c in zip(points, points[1:], points[2:]):
            v1 = (b.x - a.x, b.y - a.y)
            v2 = (c.x - b.x, c.y - b.y)
            if math.hypot(*v1) < 0.2 or math.hypot(*v2) < 0.2:
                continue
            cross = v1[0] * v2[1] - v1[1] * v2[0]
            dot = v1[0] * v2[0] + v1[1] * v2[1]
            total_turn += math.degrees(math.atan2(cross, dot))
        total_turn = abs(total_turn)
        closure = net / path_length if path_length > 1e-6 else None
        measurable = (len(points) >= 12 and path_length >= max(4 * size, 40.0)
                      and radius >= cfg.circular_min_radius_px)
        detected = bool(measurable and closure is not None
                        and total_turn >= cfg.circular_min_turn_deg
                        and closure <= cfg.circular_max_closure)
        return {
            "measurable": bool(measurable),
            "detected": detected,
            "total_turn_deg": round(total_turn, 1),
            "closure_ratio": _round(closure, 3),
            "radius_px": round(radius, 1),
            "revolutions": round(total_turn / 360.0, 2),
            "min_radius_px": cfg.circular_min_radius_px,
            "note": ("Reported only when the path is long enough, the radius "
                     "is above detector noise and the path closes near its "
                     "start."),
        }

    def _erratic(self, points: list[_Point], size: float) -> dict:
        cfg = self.cfg
        duration = points[-1].ts - points[0].ts
        segment = [(b.x - a.x, b.y - a.y) for a, b in zip(points, points[1:])
                   if math.hypot(b.x - a.x, b.y - a.y) >= 0.2]
        turn = 0.0
        reversals = 0
        for (ax, ay), (bx, by) in zip(segment, segment[1:]):
            turn += abs(math.degrees(math.atan2(ax * by - ay * bx,
                                                ax * bx + ay * by)))
            dot = ax * bx + ay * by
            if dot < 0:
                reversals += 1
        path = sum(math.hypot(*s) for s in segment)
        turn_rate = turn / duration if duration > 1e-6 else 0.0
        detected = (duration >= cfg.erratic_min_seconds
                    and turn_rate >= cfg.erratic_turn_rate_deg_s
                    and path >= max(2.0 * size, 20.0))
        return {
            "detected": bool(detected),
            "turn_rate_deg_s": round(turn_rate, 1),
            "total_turn_deg": round(turn, 1),
            "reversals": reversals,
            "threshold_deg_s": cfg.erratic_turn_rate_deg_s,
            "note": ("Sustained high turn rate with a real path length; a "
                     "single noisy sample cannot trigger it."),
        }

    def _loitering(self, points: list[_Point], size: float,
                   state: _State) -> dict:
        cfg = self.cfg
        dwell = points[-1].ts - points[0].ts
        net = math.hypot(points[-1].x - points[0].x,
                         points[-1].y - points[0].y)
        allowed = max(cfg.loiter_stationary_factor * size,
                      cfg.back_forth_amplitude_px)
        detected = dwell >= cfg.loiter_seconds and net <= allowed
        return {
            "detected": bool(detected),
            "dwell_s": round(dwell, 2),
            "net_displacement_px": round(net, 1),
            "allowed_px": round(allowed, 1),
            "threshold_s": cfg.loiter_seconds,
            "note": "Presence for a long time without leaving its own extent.",
        }

    def _proximity(self, track_id: int) -> dict:
        cfg = self.cfg
        pairs = []
        for key, entry in sorted(self._pairs.items()):
            if track_id not in key:
                continue
            if entry["below_seconds"] <= 0:
                continue
            other = key[1] if key[0] == track_id else key[0]
            pairs.append({
                "track_id": int(other),
                "min_distance_px": round(entry["min_distance_px"], 1),
                "measured_seconds": round(entry["measured_seconds"], 2),
                "close_seconds": round(entry["below_seconds"], 2),
            })
        close = [p for p in pairs if p["close_seconds"]
                 >= cfg.proximity_min_seconds]
        state = self._state.get(track_id)
        return {
            "threshold_px": cfg.proximity_px,
            "nearest_px": _round(state.nearest_px if state else None),
            "nearest_track_id": state.nearest_track if state else None,
            "pairs": pairs[:12],
            "sustained": len(close) > 0,
            "unit": DISTANCE_UNIT,
            "note": ("A measured distance between visible objects. It does not "
                     "show a confrontation, theft, aggression or intent."),
        }

    def _group(self, track_id: int) -> dict:
        cfg = self.cfg
        edges = [(a, b, entry) for (a, b), entry in self._co_pairs.items()
                 if entry["seconds"] >= cfg.group_min_seconds]
        if not edges:
            return {"detected": False, "members": [], "duration_s": 0.0,
                    "note": ("No sustained co-movement with another visible "
                             "track was measured.")}
        adjacency: dict[int, set[int]] = defaultdict(set)
        for a, b, _ in edges:
            adjacency[a].add(b)
            adjacency[b].add(a)
        groups: list[set[int]] = []
        seen: set[int] = set()
        for node in adjacency:
            if node in seen:
                continue
            stack, members = [node], set()
            while stack:
                current = stack.pop()
                if current in members:
                    continue
                members.add(current)
                stack.extend(adjacency[current] - members)
            seen |= members
            groups.append(members)
        mine = next((g for g in groups if track_id in g), None)
        if mine is None or len(mine) < 2:
            return {"detected": False, "members": [], "duration_s": 0.0,
                    "note": ("No sustained co-movement with another visible "
                             "track was measured.")}
        member_edges = [(a, b, e) for a, b, e in edges
                        if a in mine and b in mine]
        seconds = max((e["seconds"] for _, _, e in member_edges), default=0.0)
        separation = [e["separation_sum_px"] / max(e["samples"], 1)
                      for _, _, e in member_edges]
        headings = [self._state[m].heading for m in mine
                    if m in self._state and self._state[m].heading is not None]
        return {
            "detected": True,
            "members": sorted(int(m) for m in mine),
            "duration_s": round(seconds, 2),
            "mean_separation_px": _round(self._mean(separation)),
            "shared_heading_deg": _round(_medium_heading(headings)),
            "radius_px": cfg.group_radius_px,
            "note": ("Co-movement of nearby tracks with similar heading and "
                     "speed. It does not show that the objects are together."),
        }

    def _zones(self, track_id: int, state: _State) -> dict:
        events = [e for e in self._zone_events
                  if int(e.get("track_id", -1)) == track_id]
        entries = sum(1 for e in events if e.get("type") == "zone_entry")
        exits = sum(1 for e in events if e.get("type") == "zone_exit")
        return {
            "entries": max(entries, state.zone_entries),
            "exits": max(exits, state.zone_exits),
            "current": state.zone,
            "dwell_s": {name: round(seconds, 2)
                        for name, seconds in state.zone_seconds.items()},
            "transitions": state.zone_transitions[-10:],
            "events": [
                {"type": e.get("type"), "zone_name": e.get("zone_name"),
                 "frame": e.get("frame_idx"), "dwell_s": e.get("dwell_s")}
                for e in events[-10:]
            ],
            "note": ("Entry, exit and dwell come from the zone lifecycle. A "
                     "transition is a measured move from one zone to another."),
        }

    def _segments(self, changes: list[dict]) -> list[dict]:
        if not changes:
            return []
        return [{"start_frame": c["frame"], "ts_s": c["ts_s"],
                 "heading_deg": c["to_deg"], "change_deg": c["change_deg"]}
                for c in changes[-10:]]

    @staticmethod
    def _dedupe_changes(changes: list[dict]) -> list[dict]:
        out: list[dict] = []
        for change in changes:
            if out and change["ts_s"] - out[-1]["ts_s"] < 0.3:
                if change["change_deg"] > out[-1]["change_deg"]:
                    out[-1] = change
                continue
            out.append(change)
        return out

    def _disappearance(self, track_id: int, points: list[_Point],
                       size: float, frame_size: tuple[int, int]) -> dict:
        """Classify why the track ended, from measured evidence only."""
        info = self._end_info.get(track_id, {})
        last = points[-1]
        width, height = frame_size
        gap = int(info.get("gap_frames") or 0)
        confidence = _finite(info.get("confidence"))
        if confidence is None:
            confidence = last.confidence
        heading = self._heading_before(self._state[track_id], last.ts)
        border = None
        outward = False
        if width > 0 and height > 0:
            margin = max(3.0, 0.02 * min(width, height))
            distances = {
                "left": last.x, "right": width - last.x,
                "top": last.y, "bottom": height - last.y,
            }
            side = min(distances, key=distances.get)
            border = distances[side] <= margin
            if border and heading is not None:
                hx = math.cos(math.radians(heading))
                hy = -math.sin(math.radians(heading))
                outward = ((side == "left" and hx < -0.2)
                           or (side == "right" and hx > 0.2)
                           or (side == "top" and hy < -0.2)
                           or (side == "bottom" and hy > 0.2))
        overlap = self._occlusion_evidence(track_id, last, size)
        reasons: list[str] = []
        cause = "uncertain_disappearance"
        strength = 0.35
        if border and outward:
            cause, strength = "left_view", 0.85
            reasons.append("last centroid is on the frame border and the "
                           "measured heading points out of the frame")
        elif border:
            cause, strength = "uncertain_disappearance", 0.5
            reasons.append("last centroid is on the frame border, but the "
                           "heading does not point out of the frame")
        elif overlap["detected"]:
            cause, strength = "occluded", 0.7
            reasons.append(overlap["reason"])
        elif gap <= 3 and (confidence is None or confidence >= 0.4):
            cause, strength = "detector_miss", 0.6
            reasons.append(f"track stopped at frame {last.frame} with a short "
                           f"gap of {gap} frame(s) and no border evidence")
        elif gap > 0 and confidence is not None and confidence < 0.25:
            cause, strength = "tracker_loss", 0.55
            reasons.append("detector confidence was low when the track ended "
                           f"and the gap is {gap} frame(s)")
        elif gap > 0 and gap > 12:
            cause, strength = "tracker_loss", 0.5
            reasons.append(f"the track was missing for {gap} frames before it "
                           "was removed")
        else:
            reasons.append("the available evidence does not separate a detector "
                           "miss from an occlusion or tracker loss")
        if confidence is not None:
            reasons.append(f"last detector confidence {confidence:.2f}")
        if info.get("end_reason"):
            reasons.append(f"tracker end state: {info['end_reason']}")
        return {
            "cause": cause,
            "evidence_strength": round(strength, 2),
            "reasons": reasons,
            "possible_causes": list(_CAUSES),
            "border": bool(border),
            "outward": bool(outward),
            "gap_frames": gap,
            "detector_confidence": _round(confidence, 3),
            "occlusion_evidence": overlap,
            "last_frame": int(last.frame),
            "note": ("The cause is an inference from measured evidence, not a "
                     "certainty. Every possible cause stays listed."),
        }

    def _occlusion_evidence(self, track_id: int, last: _Point, size: float
                            ) -> dict:
        """Was another visible track near the last position after it vanished?"""
        radius = max(1.5 * size, 30.0)
        for other_id, state in self._state.items():
            if other_id == track_id:
                continue
            for point in state.points:
                if point.ts < last.ts:
                    continue
                # The other track may be present briefly after this one ends.
                if point.ts - last.ts > 2.0:
                    break
                if math.hypot(point.x - last.x, point.y - last.y) <= radius:
                    return {
                        "detected": True,
                        "other_track_id": int(other_id),
                        "distance_px": round(math.hypot(point.x - last.x,
                                                        point.y - last.y), 1),
                        "radius_px": round(radius, 1),
                        "reason": (f"track {other_id} was within {radius:.0f} px "
                                   "of the last position after the track "
                                   "ended"),
                    }
        return {"detected": False, "radius_px": round(radius, 1)}
