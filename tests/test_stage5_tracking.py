"""Stage 5 tests: confidence tiers, appearance re-ID and tracking metrics.

Synthetic detections are labelled by construction: every trajectory has a known
identity, so ID switches, fragmentation and coverage can be checked exactly.
No real tracking benchmark is used, and no accuracy claim is made.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT)

from config.config import TrackingConfig
from src.analysis.logger import ResultLogger
from src.evaluation.tracking_metrics import evaluate_tracking
from src.tracking.track_manager import TrackManager
from src.video.detection import ObjectDetection

APPEARANCE_A = (0.9, 0.05, 0.02, 0.01, 0.01, 0.01, 0.0, 0.0,
                0.7, 0.1, 0.1, 0.1)
APPEARANCE_B = (0.02, 0.02, 0.02, 0.8, 0.05, 0.05, 0.02, 0.02,
                0.2, 0.3, 0.3, 0.2)


def _det(frame, cx, cy, *, confidence=0.9, class_name="person",
         appearance=None, w=24, h=24, uncertain=False):
    return ObjectDetection(
        frame_idx=frame,
        bbox=(int(cx - w / 2), int(cy - h / 2), w, h),
        centroid=(float(cx), float(cy)), area=float(w * h),
        color=None, shape="rectangle", aspect=w / h,
        class_name=class_name, confidence=confidence,
        uncertain=uncertain, appearance=appearance)


def _manager(**kwargs):
    return TrackManager(TrackingConfig(min_hits=2, max_age=3,
                                       position_gate_px=120.0, **kwargs))


def test_low_confidence_detection_recovers_a_track_without_new_id():
    manager = _manager(high_confidence_threshold=0.45,
                       low_confidence_threshold=0.15)
    for frame in range(5):
        tracked = manager.update([_det(frame, 100.0 + 4 * frame, 100.0)], frame)
    track_id = tracked[0].track_id
    # A weak but real detection continues the same identity.
    tracked = manager.update([_det(5, 120.0, 100.0, confidence=0.25,
                                   class_name=None, uncertain=True)], 5)
    assert [t.track_id for t in tracked if t.misses == 0] == [track_id]
    assert len(manager.all_time_tracks()) == 1


def test_low_confidence_detection_never_starts_a_track():
    manager = _manager()
    for frame in range(3):
        manager.update([_det(frame, 100.0 + 4 * frame, 100.0, confidence=0.2,
                             class_name=None, uncertain=True)], frame)
    assert manager.all_time_tracks() == []
    assert manager.tracks == []


def test_appearance_reid_keeps_identity_after_a_short_loss():
    manager = _manager(reid_max_gap_frames=45, reid_appearance_max=0.35)
    for frame in range(5):
        manager.update([_det(frame, 100.0 + 8 * frame, 100.0,
                             appearance=APPEARANCE_A)], frame)
    track_id = manager.tracks[0].id
    # The object disappears long enough to be removed (max_age 3).
    for frame in range(5, 14):
        manager.update([], frame)
    assert any(t.id == track_id for t in manager.dead_tracks)
    tracked = manager.update(
        [_det(14, 180.0, 100.0, appearance=APPEARANCE_A)], 14)
    revived = [t for t in tracked if t.track_id == track_id]
    assert revived, "the same identity should be recovered"
    assert revived[0].reid_count == 1
    assert manager.dead_tracks == []


def test_reid_is_refused_when_the_appearance_is_different():
    manager = _manager()
    for frame in range(5):
        manager.update([_det(frame, 100.0 + 8 * frame, 100.0,
                             appearance=APPEARANCE_A)], frame)
    old_id = manager.tracks[0].id
    for frame in range(5, 12):
        manager.update([], frame)
    tracked = manager.update(
        [_det(12, 180.0, 100.0, appearance=APPEARANCE_B)], 12)
    ids = {t.track_id for t in tracked if t.misses == 0}
    assert old_id not in ids
    assert len(ids) == 1


def test_duplicate_detection_does_not_create_a_second_track():
    manager = _manager()
    for frame in range(4):
        dets = [_det(frame, 100.0 + 3 * frame, 100.0),
                _det(frame, 104.0 + 3 * frame, 102.0)]
        manager.update(dets, frame)
    assert len(manager.all_time_tracks()) == 1


def test_lifecycle_states_are_measured_not_assumed():
    manager = _manager()
    first = manager.update([_det(0, 100.0, 100.0)], 0)
    assert first[0].state == "tentative"
    confirmed = manager.update([_det(1, 104.0, 100.0)], 1)
    assert confirmed[0].state == "confirmed"
    coasting = manager.update([], 2)
    assert coasting[0].state == "coasting"
    assert coasting[0].misses == 1


# --------------------------------------------------------------- metrics
def _points(rows):
    return [{"track_id": str(track), "frame": frame, "x": x, "y": y}
            for track, frame, x, y in rows]


def _straight(track, frames, x0=100.0, y=100.0, step=5.0):
    return [(track, frame, x0 + step * frame, y) for frame in frames]


def test_perfect_tracking_scores_one():
    truth = _points(_straight("gt-1", range(10)))
    result = evaluate_tracking(truth, truth, distance_px=20)
    assert result.available
    assert result.idf1 == 1.0
    assert result.hota == 1.0
    assert result.id_switches == 0
    assert result.fragmented_tracks == 0
    assert result.mean_track_coverage == 1.0
    assert result.mostly_tracked_tracks == 1


def test_identity_switch_breaks_idf1_and_is_counted():
    truth = _points(_straight("gt-1", range(10)))
    predictions = _points(_straight("p1", range(5))
                          + _straight("p2", range(5, 10)))
    result = evaluate_tracking(truth, predictions, distance_px=20)
    assert result.available
    assert result.id_switches == 1
    assert result.idf1 < 1.0
    assert result.idf1 == pytest.approx(0.5, abs=0.01)
    assert result.counts["idtp"] == 5


def test_fragmentation_and_coverage_from_a_gap():
    truth = _points(_straight("gt-1", range(10)))
    predictions = _points(_straight("p1", list(range(0, 4)) + list(range(6, 10))))
    result = evaluate_tracking(truth, predictions, distance_px=20)
    assert result.available
    assert result.fragmented_tracks == 1
    assert result.id_switches == 0      # a gap is not a switch
    assert result.mean_track_coverage == pytest.approx(0.8)
    assert result.mostly_tracked_tracks == 1


def test_extra_predictions_reduce_hota_detection_accuracy():
    truth = _points(_straight("gt-1", range(6)))
    predictions = _points(_straight("p1", range(6))
                          + [("noise", frame, 500.0, 400.0) for frame in range(6)])
    result = evaluate_tracking(truth, predictions, distance_px=20)
    assert result.available
    assert result.detection_accuracy == pytest.approx(0.5)
    assert result.hota == pytest.approx(0.5 ** 0.5, abs=1e-4)
    assert result.predicted_detections == 12


def test_metrics_are_unavailable_without_ground_truth():
    result = evaluate_tracking([], _points(_straight("p1", range(4))))
    assert not result.available
    assert "No ground-truth tracking trajectories" in result.reason
    assert result.idf1 is None and result.hota is None


def test_metrics_are_unavailable_when_truth_and_predictions_do_not_match():
    truth = _points(_straight("gt-1", range(4), x0=0.0))
    predictions = _points(_straight("p1", range(4), x0=500.0))
    result = evaluate_tracking(truth, predictions, distance_px=20)
    assert not result.available
    assert "No ground-truth object was matched" in result.reason


def test_ground_truth_trajectories_round_trip_in_storage(tmp_path):
    log = ResultLogger(tmp_path / "tracking.db", session="clip")
    try:
        saved = log.replace_tracking_ground_truth(
            "clip", _points(_straight("gt-1", range(4))))
        assert saved == 4
        stored = log.tracking_ground_truth("clip")
        assert len(stored) == 4
        assert stored[0]["track_id"] == "gt-1"
        assert log.replace_tracking_ground_truth(
            "clip", _points(_straight("gt-2", range(2)))) == 2
        assert log.tracking_ground_truth("clip")[0]["track_id"] == "gt-2"
        assert log.clear_tracking_ground_truth("clip") == 2
        assert log.tracking_ground_truth("clip") == []
    finally:
        log.close()
