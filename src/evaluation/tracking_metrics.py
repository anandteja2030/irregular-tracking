"""Standard multi-object tracking metrics over ground-truth trajectories.

The input is two sets of centroid trajectories:

* ground truth: ``[{track_id, frame, x, y}, ...]``
* predictions:  ``[{track_id, frame, x, y}, ...]``

Matching is one-to-one per frame with the Hungarian algorithm on Euclidean
distance, accepting only pairs within ``distance_px``. The metrics use the
standard definitions:

* **IDF1** from global identity matching (maximise matched detections per
  ground-truth/predicted identity pair).
* **HOTA** at the supplied distance threshold: sqrt(DetA * AssA), where AssA
  is the mean association Jaccard score over matched detections.
* **ID switches**: a ground-truth identity matched to a different predicted
  identity between consecutive visible frames.
* **Fragmentation**: a matched ground-truth track whose matches are interrupted
  between its first and last matched frame.
* **Coverage**: the share of ground-truth tracks that are mostly tracked
  (>= 80% of their frames) and the mean per-track frame coverage.

Everything returns None (with a reason) when the inputs cannot support a
metric. No value is estimated from unrelated data. These metrics need a
labelled tracking dataset; without one the caller must report them as
unavailable.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment

MOSTLY_TRACKED_COVERAGE = 0.8
PARTLY_TRACKED_COVERAGE = 0.2


@dataclass(frozen=True)
class TrackPoint:
    track_id: str
    frame: int
    x: float
    y: float


@dataclass
class TrackingMetrics:
    available: bool
    reason: str = ""
    idf1: float | None = None
    hota: float | None = None
    detection_accuracy: float | None = None
    association_accuracy: float | None = None
    id_switches: int | None = None
    fragmented_tracks: int | None = None
    gt_tracks: int | None = None
    mostly_tracked_tracks: int | None = None
    partly_tracked_tracks: int | None = None
    mean_track_coverage: float | None = None
    matched_detections: int | None = None
    gt_detections: int | None = None
    predicted_detections: int | None = None
    distance_px: float | None = None
    counts: dict | None = None

    def as_dict(self) -> dict:
        return {key: value for key, value in self.__dict__.items()}


def _index(points: list[dict]) -> dict[int, list[TrackPoint]]:
    out: dict[int, list[TrackPoint]] = {}
    for row in points:
        frame = int(row["frame"])
        out.setdefault(frame, []).append(TrackPoint(
            track_id=str(row["track_id"]), frame=frame,
            x=float(row["x"]), y=float(row["y"])))
    return out


def _clean(points: list[dict]) -> list[dict]:
    clean = []
    for row in points:
        try:
            x, y = float(row["x"]), float(row["y"])
            frame = int(row["frame"])
        except (KeyError, TypeError, ValueError):
            continue
        if math.isfinite(x) and math.isfinite(y) and frame >= 0:
            clean.append({"track_id": str(row["track_id"]), "frame": frame,
                          "x": x, "y": y})
    return clean


def evaluate_tracking(ground_truth: list[dict], predictions: list[dict],
                      distance_px: float = 50.0) -> TrackingMetrics:
    """Compute IDF1, HOTA and identity quality for centroid trajectories."""
    if distance_px <= 0 or not math.isfinite(distance_px):
        return TrackingMetrics(available=False,
                               reason="distance_px must be a positive number.")
    gt = _clean(ground_truth)
    pred = _clean(predictions)
    if not gt:
        return TrackingMetrics(available=False, distance_px=distance_px,
                               reason=("No ground-truth tracking trajectories "
                                       "exist for this session."))
    if not pred:
        return TrackingMetrics(available=False, distance_px=distance_px,
                               reason=("Ground truth exists, but the session has "
                                       "no predicted trajectory points."))
    gt_frames = _index(gt)
    pred_frames = _index(pred)
    matched_by_gt: dict[str, dict[int, str]] = {}
    matched_by_pred: dict[str, dict[int, str]] = {}
    match_count = 0
    for frame in sorted(set(gt_frames) | set(pred_frames)):
        g_rows = gt_frames.get(frame, [])
        p_rows = pred_frames.get(frame, [])
        if not g_rows or not p_rows:
            continue
        cost = np.zeros((len(g_rows), len(p_rows)))
        for i, g in enumerate(g_rows):
            for j, p in enumerate(p_rows):
                cost[i, j] = math.hypot(g.x - p.x, g.y - p.y)
        rows, cols = linear_sum_assignment(cost)
        for i, j in zip(rows, cols):
            if cost[i, j] > distance_px:
                continue
            g, p = g_rows[i], p_rows[j]
            matched_by_gt.setdefault(g.track_id, {})[frame] = p.track_id
            matched_by_pred.setdefault(p.track_id, {})[frame] = g.track_id
            match_count += 1

    if match_count == 0:
        return TrackingMetrics(
            available=False, distance_px=distance_px,
            reason=(f"No ground-truth object was matched to a prediction "
                    f"within {distance_px:.0f} px."),
            gt_detections=len(gt), predicted_detections=len(pred))

    gt_ids = sorted(matched_by_gt)
    pred_ids = sorted(matched_by_pred)
    gt_index = {track_id: i for i, track_id in enumerate(gt_ids)}
    pred_index = {track_id: i for i, track_id in enumerate(pred_ids)}
    matrix = np.zeros((len(gt_ids), len(pred_ids)))
    for gt_id, frames in matched_by_gt.items():
        for pred_id in frames.values():
            if pred_id in pred_index:
                matrix[gt_index[gt_id], pred_index[pred_id]] += 1
    rows, cols = linear_sum_assignment(-matrix)
    idtp = int(matrix[rows, cols].sum()) if len(rows) else 0
    idfp = len(pred) - idtp
    idfn = len(gt) - idtp
    idf1 = (2 * idtp / (2 * idtp + idfp + idfn)) if (2 * idtp + idfp + idfn) else None

    # HOTA association accuracy: for each matched pair, how consistently the
    # same identities were matched over their joint lifetime.
    gt_matched_counts = {gid: len(frames) for gid, frames in matched_by_gt.items()}
    pred_matched_counts = {pid: len(frames)
                           for pid, frames in matched_by_pred.items()}
    pair_counts: dict[tuple[str, str], int] = {}
    for gid, frames in matched_by_gt.items():
        for pid in frames.values():
            pair_counts[(gid, pid)] = pair_counts.get((gid, pid), 0) + 1
    association_scores = []
    for (gid, pid), count in pair_counts.items():
        denom = gt_matched_counts[gid] + pred_matched_counts[pid] - count
        if denom > 0:
            association_scores.append(count / denom)
    ass_a = (sum(association_scores) / len(association_scores)
             if association_scores else 0.0)
    tp = match_count
    fp = len(pred) - tp
    fn = len(gt) - tp
    det_a = tp / (tp + fp + fn) if (tp + fp + fn) else 0.0
    hota = math.sqrt(det_a * ass_a)

    switched = 0
    fragmented = 0
    mostly = partly = 0
    coverage_sum = 0.0
    for gid, frames in matched_by_gt.items():
        ordered = sorted(frames)
        first, last = ordered[0], ordered[-1]
        visible = sorted(f for f in gt_frames
                         if any(g.track_id == gid for g in gt_frames[f]))
        coverage = len(ordered) / len(visible) if visible else 0.0
        coverage_sum += coverage
        if coverage >= MOSTLY_TRACKED_COVERAGE:
            mostly += 1
        elif coverage < PARTLY_TRACKED_COVERAGE:
            partly += 1
        if len(ordered) > 1 and any(frame not in frames
                                    for frame in visible
                                    if first < frame < last):
            fragmented += 1
        for previous, current in zip(visible, visible[1:]):
            if current != previous + 1:
                continue
            before, after = frames.get(previous), frames.get(current)
            if before is not None and after is not None and before != after:
                switched += 1
    return TrackingMetrics(
        available=True, idf1=round(idf1, 4) if idf1 is not None else None,
        hota=round(hota, 4), detection_accuracy=round(det_a, 4),
        association_accuracy=round(ass_a, 4),
        id_switches=switched, fragmented_tracks=fragmented,
        gt_tracks=len(gt_ids), mostly_tracked_tracks=mostly,
        partly_tracked_tracks=partly,
        mean_track_coverage=round(coverage_sum / len(gt_ids), 4),
        matched_detections=tp, gt_detections=len(gt),
        predicted_detections=len(pred), distance_px=distance_px,
        counts={"idtp": idtp, "idfp": idfp, "idfn": idfn})
