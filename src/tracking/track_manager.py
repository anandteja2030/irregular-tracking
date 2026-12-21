"""Phase 3 - track manager: Hungarian assignment + unique IDs + trajectories.

Per frame:
  1. Every live track predicts its next centroid via Kalman.
  2. A cost matrix (position distance blended with IoU) is built between
     predicted tracks and incoming detections.
  3. scipy's linear_sum_assignment (Hungarian algorithm) picks the minimum
     cost assignment; assignments above a distance gate are rejected.
  4. Unmatched detections start tentative tracks; unmatched tracks coast and
     are deleted after `max_age` frames without an update.

A track is reported by the pipeline only after `min_hits` consecutive updates
(debouncing), but its window starts at the first detection so trajectories
include it.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment

from config.config import TrackingConfig, load_config
from src.tracking.kalman import KalmanBox
from src.video.detection import ObjectDetection


def _hist_distance(a: tuple, b: tuple) -> float:
    """L1 distance between two normalised histograms, in 0..1."""
    if len(a) != len(b) or not a:
        return 1.0
    return min(1.0, sum(abs(float(x) - float(y)) for x, y in zip(a, b)) / 2.0)


@dataclass
class Track:
    """Stateful object hypothesis with identity, motion and trajectory history."""
    id: int
    kf: KalmanBox
    color: str | None = None
    shape: str = "unknown"
    class_name: str | None = None      # detected object class ("car", "truck", ...)
    confidence: float = 0.0            # decayed peak detector confidence
    class_votes: dict = field(default_factory=dict)
    appearance: tuple | None = None    # mean HSV histogram of the box interior
    end_reason: str | None = None      # left_view / occluded / detector_miss
    hits: int = 0                      # consecutive matched frames (debounce)
    misses: int = 0                    # consecutive unmatched (coasting) frames
    reid_count: int = 0                # times this identity was recovered
    class_confidence: float = 0.0      # confidence of the class vote
    uncertain_class: bool = False      # weak detector score, no named class
    positions: deque = field(default_factory=lambda: deque(maxlen=400))  # (frame_idx, cx, cy)
    first_frame: int = 0
    last_frame: int = 0

    # ------------------------------------------------------------ info
    @property
    def centroid(self) -> tuple[float, float]:
        return self.kf.centroid

    @property
    def velocity(self) -> tuple[float, float]:
        return self.kf.velocity

    @property
    def box_wh(self) -> tuple[float, float]:
        return self.kf.box_wh

    @property
    def confirmed(self) -> bool:
        return self.hits >= load_config().tracking.min_hits

    @property
    def state(self) -> str:
        """Lifecycle label from measured counters, not a stored guess."""
        if not self.confirmed:
            return "tentative"
        return "coasting" if self.misses else "confirmed"

    def age_frames(self) -> int:
        return self.last_frame - self.first_frame + 1


@dataclass
class TrackedObject:
    """Snapshot of one Track handed downstream (features/viz) each frame."""
    frame_idx: int
    track_id: int
    centroid: tuple[float, float]
    velocity: tuple[float, float]
    box_wh: tuple[float, float]
    color: str | None
    shape: str
    class_name: str | None
    trajectory: list[tuple[int, float, float]]
    confirmed: bool
    misses: int
    confidence: float = 0.0
    class_confidence: float = 0.0
    appearance: tuple | None = None
    state: str = "confirmed"
    reid_count: int = 0
    uncertain_class: bool = False


class TrackManager:
    """Multi-object tracker with a position gate and Hungarian matching."""

    def __init__(self, config: TrackingConfig | None = None,
                 min_hits: int | None = None):
        self.cfg = config or load_config().tracking
        # Live captures confirm faster than the file-run default; the value is
        # explicit so a settings change mid-capture cannot move the threshold.
        self.min_hits = (int(min_hits) if min_hits is not None
                         else int(self.cfg.min_hits))
        self._next_id = 0
        self.tracks: list[Track] = []
        self.dead_tracks: list[Track] = []     # archived for post-run analysis
        self.frame_size: tuple[int, int] = (0, 0)

    # ------------------------------------------------------------- helpers
    def _new_track(self, det: ObjectDetection, frame_idx: int) -> Track:
        x, y, w, h = det.bbox
        kf = KalmanBox(det.centroid[0], det.centroid[1], float(w), float(h),
                       process_noise=self.cfg.kalman_process_noise,
                       measurement_noise=self.cfg.kalman_measurement_noise)
        t = Track(id=self._next_id, kf=kf, color=det.color, shape=det.shape,
                  class_name=det.class_name,
                  confidence=float(det.confidence),
                  class_confidence=float(det.confidence),
                  appearance=getattr(det, "appearance", None),
                  hits=1, misses=0, first_frame=frame_idx, last_frame=frame_idx)
        if det.class_name:
            t.class_votes[det.class_name] = 1
        t.positions.append((frame_idx, *det.centroid))
        self._next_id += 1
        return t

    @staticmethod
    def _iou(x1, w1, y1, h1, x2, w2, y2, h2) -> float:
        """IoU of two axis-aligned boxes given centred (cx, w) representation."""
        ax1, ay1, ax2, ay2 = x1 - w1 / 2, y1 - h1 / 2, x1 + w1 / 2, y1 + h1 / 2
        bx1, by1, bx2, by2 = x2 - w2 / 2, y2 - h2 / 2, x2 + w2 / 2, y2 + h2 / 2
        ix1, iy1 = max(ax1, bx1), max(ay1, by1)
        ix2, iy2 = min(ax2, bx2), min(ay2, by2)
        iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
        inter = iw * ih
        union = w1 * h1 + w2 * h2 - inter
        return inter / max(union, 1e-6)

    def _cost_matrix(self, tracks: list[Track], dets: list[ObjectDetection]) -> np.ndarray:
        n, m = len(tracks), len(dets)
        if n == 0 or m == 0:
            return np.zeros((0, 0))
        C = np.zeros((n, m))
        for i, t in enumerate(tracks):
            px, py = t.centroid
            pw, ph = t.box_wh
            for j, d in enumerate(dets):
                dx, dy = d.centroid
                iou = self._iou(px, pw, py, ph, dx, d.bbox[2], dy, d.bbox[3])
                dist = float(np.hypot(px - dx, py - dy))
                cost = dist - 20.0 * iou     # reward overlap, punish distance
                # Appearance is a tie-breaker, never the primary gate: it can
                # only separate candidates whose positions are already close.
                appearance = getattr(d, "appearance", None)
                if t.appearance is not None and appearance is not None:
                    cost += self.cfg.appearance_weight * _hist_distance(
                        t.appearance, appearance)
                C[i, j] = cost
        return C

    # -------------------------------------------------------------- facade
    def update(self, detections: list[ObjectDetection], frame_idx: int) -> list[TrackedObject]:
        """Match detections to tracks; returns snapshots of *this frame's* tracks."""
        # 1) predict
        for t in self.tracks:
            t.kf.predict()

        # 2) ByteTrack-style two-stage association. Confident detections are
        # matched first; weak detections then recover tracks still unmatched.
        # A weak detection can never start a new identity on its own.
        high = [j for j, d in enumerate(detections) if self._tier(d) == "high"]
        low = [j for j, d in enumerate(detections) if self._tier(d) == "low"]
        matched_t: set[int] = set()
        matched_d: set[int] = set()
        self._associate(list(range(len(self.tracks))), high, detections,
                        matched_t, matched_d, self.cfg.position_gate_px,
                        frame_idx)
        remaining_t = [i for i in range(len(self.tracks))
                       if i not in matched_t]
        if low and remaining_t:
            self._associate(remaining_t, low, detections, matched_t,
                            matched_d,
                            max(20.0, self.cfg.position_gate_px * 0.75),
                            frame_idx)

        # 3) aging / culling. New identities are created after this step, so
        # only tracks that existed at the start of the frame can go missing.
        existing = len(self.tracks)
        for i, t in enumerate(self.tracks):
            if i < existing and i not in matched_t:
                t.misses += 1
        alive: list[Track] = []
        for t in self.tracks:
            if t.misses > self.cfg.max_age:
                t.end_reason = self._end_reason(t)
                self.dead_tracks.append(t)
            else:
                alive.append(t)
        self.tracks = alive

        # 4) appearance re-identification of a recently lost identity before
        # a new id is created. It needs a real appearance descriptor, a
        # compatible class, a plausible position and a short gap. Without all
        # four the detection becomes a new track instead.
        remaining_high = [j for j in high if j not in matched_d]
        if remaining_high and self.cfg.reid_max_gap_frames > 0:
            matched_d |= self._reidentify(remaining_high, detections,
                                          frame_idx)

        # 5) new tentative tracks for unmatched confident detections
        created: set[int] = set()
        for j in high:
            if j in matched_d:
                continue
            d = detections[j]
            # A detection that heavily overlaps one already assigned to a track
            # is the same object seen twice (fragmented mask, colour + motion
            # paths agreeing). The same applies to another new detection in
            # this frame, so one object can never start two identities.
            duplicate = False
            for k in list(matched_d) + list(created):
                o = detections[k]
                iou = self._iou(d.centroid[0], d.bbox[2], d.centroid[1], d.bbox[3],
                                o.centroid[0], o.bbox[2], o.centroid[1], o.bbox[3])
                if iou > 0.35:
                    duplicate = True
                    break
            if duplicate:
                continue
            created.add(j)
            self.tracks.append(self._new_track(d, frame_idx))

        # 6) snapshot
        out = [self._snapshot(t, frame_idx) for t in self.tracks]
        return out

    # ------------------------------------------------------- association
    def _tier(self, detection) -> str:
        """High, low or ignored detector confidence for association."""
        confidence = float(getattr(detection, "confidence", 0.0) or 0.0)
        if confidence <= 0:
            return "high"        # colour/shape candidate has no class score
        if confidence >= self.cfg.high_confidence_threshold:
            return "high"
        if confidence >= self.cfg.low_confidence_threshold:
            return "low"
        return "ignore"

    def _associate(self, track_indices: list[int], det_indices: list[int],
                   detections: list[ObjectDetection], matched_t: set[int],
                   matched_d: set[int], gate: float, frame_idx: int) -> None:
        """One Hungarian association step over a subset of tracks and dets."""
        if not track_indices or not det_indices:
            return
        cost = np.zeros((len(track_indices), len(det_indices)))
        for r, ti in enumerate(track_indices):
            t = self.tracks[ti]
            px, py = t.centroid
            pw, ph = t.box_wh
            for c, dj in enumerate(det_indices):
                d = detections[dj]
                dx, dy = d.centroid
                iou = self._iou(px, pw, py, ph, dx, d.bbox[2], dy, d.bbox[3])
                distance = float(np.hypot(px - dx, py - dy))
                value = distance - 20.0 * iou
                appearance = getattr(d, "appearance", None)
                if t.appearance is not None and appearance is not None:
                    value += self.cfg.appearance_weight * _hist_distance(
                        t.appearance, appearance)
                cost[r, c] = value
        rows, cols = linear_sum_assignment(cost)
        for r, c in zip(rows, cols):
            ti, dj = track_indices[r], det_indices[c]
            if ti in matched_t or dj in matched_d:
                continue
            track, detection = self.tracks[ti], detections[dj]
            distance = float(np.hypot(track.centroid[0] - detection.centroid[0],
                                      track.centroid[1] - detection.centroid[1]))
            if distance > gate:
                continue
            self._apply_detection(track, detection, frame_idx)
            matched_t.add(ti)
            matched_d.add(dj)

    def _apply_detection(self, t: Track, d: ObjectDetection,
                         frame_idx: int) -> None:
        """Apply one matched observation to a track's state and history."""
        t.kf.update(d.centroid[0], d.centroid[1], float(d.bbox[2]), float(d.bbox[3]))
        if d.color is not None:                      # stable colour of blob
            t.color = d.color
        if d.class_name:
            # Majority vote keeps one occasional mis-read frame from renaming
            # a whole track.
            t.class_votes[d.class_name] = t.class_votes.get(d.class_name, 0) + 1
            t.class_name = max(t.class_votes.items(), key=lambda kv: kv[1])[0]
            # Confidence decays slowly so one weak frame cannot make a
            # well-seen object look uncertain.
            t.confidence = round(max(t.confidence * 0.85, float(d.confidence)), 3)
            t.class_confidence = round(float(d.confidence), 3)
            t.uncertain_class = False
        elif getattr(d, "uncertain", False):
            t.uncertain_class = True
        t.shape = d.shape
        if getattr(d, "appearance", None) is not None:
            t.appearance = d.appearance
        t.hits += 1
        t.misses = 0
        t.last_frame = frame_idx
        t.positions.append((frame_idx, *d.centroid))

    def _reidentify(self, det_indices: list[int], detections: list[ObjectDetection],
                    frame_idx: int) -> set[int]:
        """Recover recently lost identities with appearance + position.

        Returns the detection indices that were assigned. A candidate must
        have a real appearance descriptor on both sides, a compatible class, a
        gap no longer than `reid_max_gap_frames`, a distance within
        `reid_position_factor` times the normal gate, and an appearance
        distance within `reid_appearance_max`.
        """
        matched: set[int] = set()
        candidates = [
            t for t in self.dead_tracks
            if t.appearance is not None
            and 0 < frame_idx - t.last_frame <= self.cfg.reid_max_gap_frames
        ]
        if not candidates:
            return matched
        used: set[int] = set()
        for dj in det_indices:
            d = detections[dj]
            if d.appearance is None:
                continue
            best = None
            best_score = None
            for t in candidates:
                if id(t) in used:
                    continue
                if (t.class_name and d.class_name
                        and t.class_name != d.class_name):
                    continue
                distance = float(np.hypot(t.centroid[0] - d.centroid[0],
                                          t.centroid[1] - d.centroid[1]))
                if distance > self.cfg.position_gate_px * self.cfg.reid_position_factor:
                    continue
                similarity = _hist_distance(t.appearance, d.appearance)
                if similarity > self.cfg.reid_appearance_max:
                    continue
                score = similarity + distance / max(self.cfg.position_gate_px, 1.0)
                if best_score is None or score < best_score:
                    best, best_score = t, score
            if best is None:
                continue
            used.add(id(best))
            matched.add(dj)
            if best in self.dead_tracks:
                self.dead_tracks.remove(best)
            best.reid_count += 1
            best.end_reason = None
            self._apply_detection(best, d, frame_idx)
            self.tracks.append(best)
        return matched

    def _snapshot(self, t: Track, frame_idx: int) -> TrackedObject:
        return TrackedObject(
            frame_idx=frame_idx,
            track_id=t.id,
            centroid=t.centroid,
            velocity=t.velocity,
            box_wh=t.box_wh,
            color=t.color,
            shape=t.shape,
            class_name=t.class_name,
            trajectory=list(t.positions),
            confirmed=t.hits >= self.min_hits,
            misses=t.misses,
            confidence=t.confidence,
            class_confidence=t.class_confidence,
            appearance=t.appearance,
            state=("tentative" if t.hits < self.min_hits else
                   ("coasting" if t.misses else "confirmed")),
            reid_count=t.reid_count,
            uncertain_class=t.uncertain_class,
        )

    def _end_reason(self, track: Track) -> str:
        """Why a track ended, from measured state only.

        A last centroid on the frame border is `left_view`; a short run of
        missed detections is `detector_miss`; a longer mid-frame gap is
        `occluded`.
        """
        width, height = self.frame_size
        if width > 0 and height > 0:
            x, y = track.centroid
            margin_x, margin_y = width * 0.02, height * 0.02
            if (x <= margin_x or x >= width - margin_x
                    or y <= margin_y or y >= height - margin_y):
                return "left_view"
        return "detector_miss" if track.misses <= 3 else "occluded"

    def is_id_taken(self, tid: int) -> bool:
        return any(t.id == tid for t in self.tracks) or \
               any(t.id == tid for t in self.dead_tracks)

    def all_time_tracks(self) -> list[Track]:
        return self.dead_tracks + self.tracks
