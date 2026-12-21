"""Stage 4 movement intelligence tests with synthetic, labelled trajectories.

The trajectories are generated from known motions, so each expected behaviour
is labelled by construction. No claim is made about accuracy on real CCTV
footage: no labelled real footage is available in this repository.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT)

from config.config import MovementConfig, TrackingConfig
from src.analysis.logger import ResultLogger
from src.analysis.movement import TrackMovementAnalyzer
from src.tracking.track_manager import TrackManager
from src.video.detection import ObjectDetection

FPS = 30.0


class _Track:
    """Minimal duck-typed tracked object for the movement analyzer."""

    def __init__(self, track_id, frame, x, y, w=24.0, h=24.0,
                 confidence=0.8, class_name="person"):
        self.track_id = int(track_id)
        self.frame_idx = int(frame)
        self.centroid = (float(x), float(y))
        self.box_wh = (float(w), float(h))
        self.confidence = confidence
        self.class_name = class_name


def _frame(ts: float) -> int:
    return int(round(ts * FPS))


def _feed(analyzer: TrackMovementAnalyzer, points, track_id=1,
          size=(24.0, 24.0), fps=FPS, zones=None):
    """Feed (ts, x, y) samples for one track."""
    for ts, x, y in points:
        frame = _frame(ts)
        track = _Track(track_id, frame, x, y, size[0], size[1])
        analyzer.observe_frame([track], frame, fps, ts_s=ts,
                               zones=zones or {})


def _line(count, ts0, ts1, x0, y0, x1, y1):
    return [(ts0 + (ts1 - ts0) * i / (count - 1),
             x0 + (x1 - x0) * i / (count - 1),
             y0 + (y1 - y0) * i / (count - 1)) for i in range(count)]


def _profile(analyzer, track_id=1, frame_size=(640, 360), end_info=None):
    rows = analyzer.profiles(frame_size=frame_size, end_info=end_info)
    return next(row for row in rows if row["track_id"] == track_id)


# --------------------------------------------------------------- kinematics
def test_stationary_object_is_long_stationary_and_loitering():
    analyzer = TrackMovementAnalyzer()
    _feed(analyzer, [(i / FPS, 200.0, 150.0) for i in range(181)])  # 6 s
    profile = _profile(analyzer)
    assert profile["kinematics"]["max_speed"] == pytest.approx(0.0, abs=0.5)
    assert profile["long_stationary"]["detected"] is True
    assert profile["loitering"]["detected"] is True
    assert profile["flags"]["sudden_stop"] is False
    assert profile["flags"]["repeated_path"] is False


def test_straight_movement_reports_expected_pixel_speed():
    analyzer = TrackMovementAnalyzer()
    points = _line(121, 0.0, 4.0, 50.0, 100.0, 450.0, 100.0)  # 100 px/s
    _feed(analyzer, points)
    profile = _profile(analyzer)
    assert profile["kinematics"]["mean_speed"] == pytest.approx(100.0, rel=0.05)
    assert profile["kinematics"]["max_speed"] == pytest.approx(100.0, rel=0.08)
    assert profile["position"]["net_displacement"] == pytest.approx(400.0, abs=1.0)
    assert profile["flags"]["repeated_path"] is False
    assert profile["flags"]["back_and_forth"] is False
    assert profile["repeated_path"]["legs"] >= 2
    headings = [profile["events"]["direction_changes"]]
    assert headings == [[]]


def test_variable_frame_intervals_change_speed_correctly():
    analyzer = TrackMovementAnalyzer()
    # Same 5 px step, but the second interval is twice as long, so the object is
    # slower there. A frame-count speed would report one constant value.
    points = []
    t, x = 0.0, 100.0
    for i in range(60):
        points.append((t, x, 100.0))
        t += 1 / FPS if i % 2 == 0 else 2 / FPS
        x += 5.0
    _feed(analyzer, points)
    profile = _profile(analyzer)
    expected = 5.0 / ((1 / FPS + 2 / FPS) / 2)
    assert profile["kinematics"]["mean_speed"] == pytest.approx(expected, rel=0.1)
    assert profile["timestamp"]["irregular"] is True
    assert profile["timestamp"]["long_intervals"] > 0
    assert "measured interval" in profile["timestamp"]["note"]


def test_missing_frame_timestamp_falls_back_and_says_so():
    analyzer = TrackMovementAnalyzer()
    for i in range(40):
        track = _Track(1, i, 100.0 + 3.0 * i, 100.0)
        analyzer.observe_frame([track], i, FPS)
    profile = _profile(analyzer)
    assert profile["timestamp"]["source"] == "frame_index/fps"


# ------------------------------------------------------------ stop and turn
def test_sudden_stop_requires_motion_then_persistence():
    analyzer = TrackMovementAnalyzer()
    moving = _line(61, 0.0, 2.0, 50.0, 100.0, 450.0, 100.0)  # 200 px/s
    stopped = [(2.0 + i / FPS, 450.0, 100.0) for i in range(1, 40)]
    _feed(analyzer, moving + stopped)
    profile = _profile(analyzer)
    assert profile["flags"]["sudden_stop"] is True
    stop = profile["events"]["sudden_stops"][0]
    assert stop["from_speed_px_s"] >= 100.0
    assert stop["to_speed_px_s"] <= 10.0
    assert stop["stationary_s"] >= 0.5
    assert stop["deceleration_px_s2"] < 0
    assert stop["unit"] == "px/s"


def test_a_short_dropout_does_not_become_a_sudden_stop():
    analyzer = TrackMovementAnalyzer(
        MovementConfig(sudden_stop_persist_s=1.0))
    moving = _line(61, 0.0, 2.0, 50.0, 100.0, 450.0, 100.0)
    brief = [(2.0 + i / FPS, 450.0, 100.0) for i in range(1, 8)]  # 0.23 s
    _feed(analyzer, moving + brief)
    profile = _profile(analyzer)
    assert profile["flags"]["sudden_stop"] is False


def test_direction_change_is_measured_from_smoothed_heading():
    analyzer = TrackMovementAnalyzer()
    east = _line(45, 0.0, 1.5, 100.0, 200.0, 400.0, 200.0)
    north = _line(45, 1.5, 3.0, 400.0, 200.0, 400.0, 20.0)
    _feed(analyzer, east + north)
    profile = _profile(analyzer)
    assert profile["flags"]["direction_change"] is True
    change = profile["events"]["direction_changes"][0]
    assert change["change_deg"] >= 45.0
    assert abs(change["from_deg"] - 0.0) < 25.0
    # The event is recorded when the smoothed turn crosses the threshold, so
    # the reported "to" heading is the measured heading at that moment, not
    # the final north heading.
    assert 30.0 <= change["to_deg"] <= 100.0
    assert profile["flags"]["direction_change"] is True


def test_erratic_movement_is_flagged_but_a_diagonal_is_not():
    analyzer = TrackMovementAnalyzer()
    zigzag = []
    for i in range(90):
        ts = i / FPS
        zigzag.append((ts, 100.0 + 30.0 * math.sin(i * 1.4),
                       100.0 + 30.0 * math.cos(i * 1.4)))
    _feed(analyzer, zigzag)
    profile = _profile(analyzer)
    assert profile["flags"]["erratic"] is True
    assert profile["erratic"]["turn_rate_deg_s"] > 150.0

    straight = TrackMovementAnalyzer()
    _feed(straight, _line(90, 0.0, 3.0, 50.0, 50.0, 300.0, 200.0))
    assert _profile(straight)["flags"]["erratic"] is False


# ------------------------------------------------------- repeated / circular
def test_repeated_path_uses_shape_similarity_and_counts_cycles():
    analyzer = TrackMovementAnalyzer()
    out_and_back = []
    for i in range(3):
        start = 100.0 if i % 2 == 0 else 400.0
        end = 400.0 if i % 2 == 0 else 100.0
        out_and_back += _line(61, 1.5 * i, 1.5 * (i + 1),
                              start, 200.0, end, 200.0)
    _feed(analyzer, out_and_back)
    profile = _profile(analyzer)
    assert profile["repeated_path"]["similar_pairs"] >= 1
    assert profile["flags"]["repeated_path"] is True
    assert profile["flags"]["back_and_forth"] is True
    assert profile["back_and_forth"]["reversals"] >= 2
    assert "not counted by itself" in profile["repeated_path"]["note"]


def test_a_single_return_to_a_place_is_not_a_repeated_path():
    analyzer = TrackMovementAnalyzer()
    # One loop that returns once: one similar pair at most, below the minimum.
    one_loop = (_line(40, 0.0, 1.5, 100.0, 100.0, 400.0, 100.0)
                + _line(40, 1.5, 3.0, 400.0, 100.0, 100.0, 100.0))
    _feed(analyzer, one_loop)
    profile = _profile(analyzer)
    assert profile["flags"]["repeated_path"] is False
    assert profile["repeated_path"]["similar_pairs"] == 0


def test_circular_movement_is_measurable_and_detected():
    analyzer = TrackMovementAnalyzer()
    points = []
    for i in range(150):
        ts = 5.0 * i / 149
        angle = 2 * math.pi * i / 149
        points.append((ts, 320.0 + 60.0 * math.cos(angle),
                       180.0 + 60.0 * math.sin(angle)))
    _feed(analyzer, points)
    profile = _profile(analyzer)
    assert profile["circular"]["measurable"] is True
    assert profile["circular"]["detected"] is True
    assert profile["circular"]["total_turn_deg"] >= 300.0
    assert profile["circular"]["closure_ratio"] <= 0.6
    assert profile["circular"]["radius_px"] == pytest.approx(60.0, rel=0.15)


# ------------------------------------------------- proximity / group movement
def test_proximity_is_measured_without_inferring_intent():
    analyzer = TrackMovementAnalyzer()
    for i in range(90):
        ts = i / FPS
        a = _Track(1, _frame(ts), 100.0 + 60.0 * ts, 100.0)
        b = _Track(2, _frame(ts), 130.0 + 60.0 * ts, 100.0)
        analyzer.observe_frame([a, b], _frame(ts), FPS, ts_s=ts)
    profile = _profile(analyzer, 1)
    assert profile["flags"]["proximity"] is True
    assert profile["proximity"]["nearest_track_id"] == 2
    assert profile["proximity"]["nearest_px"] == pytest.approx(30.0, abs=1.0)
    assert "does not show a confrontation" in profile["proximity"]["note"]
    assert "theft" not in profile["flags"]


def test_group_movement_needs_similar_heading_and_speed():
    analyzer = TrackMovementAnalyzer()
    for i in range(120):
        ts = i / FPS
        a = _Track(1, _frame(ts), 100.0 + 100.0 * ts, 100.0)
        b = _Track(2, _frame(ts), 100.0 + 100.0 * ts, 140.0)
        c = _Track(3, _frame(ts), 500.0 - 100.0 * ts, 300.0)  # opposite way
        analyzer.observe_frame([a, b, c], _frame(ts), FPS, ts_s=ts)
    profile = _profile(analyzer, 1)
    assert profile["group"]["detected"] is True
    assert 2 in profile["group"]["members"]
    assert 3 not in profile["group"]["members"]
    assert profile["group"]["shared_heading_deg"] == pytest.approx(0.0, abs=10.0)


# --------------------------------------------------------- disappearance cause
def _walking_track(analyzer, end_x=300.0, end_y=180.0, seconds=2.0, tid=1):
    points = _line(int(seconds * FPS) + 1, 0.0, seconds,
                   100.0, end_y, end_x, end_y)
    _feed(analyzer, points, track_id=tid)


def test_disappearance_left_view_from_border_and_outward_heading():
    analyzer = TrackMovementAnalyzer()
    _feed(analyzer, _line(61, 0.0, 2.0, 300.0, 180.0, 2.0, 180.0))
    profile = _profile(analyzer, end_info={1: {"gap_frames": 3,
                                               "confidence": 0.8}})
    assert profile["disappearance"]["cause"] == "left_view"
    assert profile["disappearance"]["outward"] is True
    assert "left view" not in profile["disappearance"]["possible_causes"]


def test_disappearance_detector_miss_for_short_gap_inside_frame():
    analyzer = TrackMovementAnalyzer()
    _walking_track(analyzer)
    profile = _profile(analyzer, end_info={1: {"gap_frames": 2,
                                               "confidence": 0.7}})
    assert profile["disappearance"]["cause"] == "detector_miss"


def test_disappearance_occluded_when_another_track_covers_last_point():
    analyzer = TrackMovementAnalyzer()
    _walking_track(analyzer, end_x=300.0, end_y=180.0, seconds=2.0, tid=1)
    # Track 2 stays over the last position of track 1 afterwards.
    for i in range(40):
        ts = 2.05 + i / FPS
        analyzer.observe_frame([_Track(2, _frame(ts), 302.0, 182.0)],
                               _frame(ts), FPS, ts_s=ts)
    profile = _profile(analyzer, 1, end_info={1: {"gap_frames": 4,
                                                  "confidence": 0.7}})
    assert profile["disappearance"]["cause"] == "occluded"
    assert profile["disappearance"]["occlusion_evidence"]["detected"] is True


def test_disappearance_tracker_loss_for_long_gap_and_uncertain_otherwise():
    analyzer = TrackMovementAnalyzer()
    _walking_track(analyzer)
    long_gap = _profile(analyzer, end_info={1: {"gap_frames": 20,
                                                "confidence": 0.8}})
    assert long_gap["disappearance"]["cause"] == "tracker_loss"
    assert long_gap["disappearance"]["evidence_strength"] <= 0.85
    assert long_gap["disappearance"]["possible_causes"] == [
        "left_view", "occluded", "detector_miss", "tracker_loss",
        "uncertain_disappearance"]

    other = TrackMovementAnalyzer()
    _walking_track(other)
    unclear = _profile(other, end_info={1: {"gap_frames": 5,
                                            "confidence": 0.5}})
    assert unclear["disappearance"]["cause"] == "uncertain_disappearance"
    assert "not a certainty" in unclear["disappearance"]["note"]


# ----------------------------------------------- crossing tracks and storage
def _det(frame_idx, cx, cy, w=24, h=24):
    return ObjectDetection(
        frame_idx=frame_idx, bbox=(int(cx - w / 2), int(cy - h / 2), w, h),
        centroid=(float(cx), float(cy)), area=float(w * h * 0.7),
        color="red", shape="circle", aspect=1.0,
        contour=None)


def test_crossing_tracks_keep_two_identities_and_opposite_headings():
    manager = TrackManager(TrackingConfig(min_hits=2, max_age=10,
                                          position_gate_px=120.0))
    analyzer = TrackMovementAnalyzer()
    start_ids = None
    for frame in range(40):
        dets = [_det(frame, 100.0 + 5.0 * frame, 200.0),
                _det(frame, 340.0 - 5.0 * frame, 230.0)]
        tracked = manager.update(dets, frame)
        analyzer.observe_frame(tracked, frame, FPS, ts_s=frame / FPS)
        if start_ids is None and len(tracked) == 2:
            start_ids = {track.track_id for track in tracked}
    assert start_ids is not None
    assert len(manager.all_time_tracks()) == 2
    profiles = analyzer.profiles(frame_size=(640, 360))
    assert len(profiles) == 2
    headings = sorted(_mean_heading(p) for p in profiles)
    # One track moves right (0 deg), the other left (180 deg).
    assert headings[0] == pytest.approx(0.0, abs=15.0)
    assert headings[1] == pytest.approx(180.0, abs=15.0)


def _mean_heading(profile):
    start = profile["position"]["start"]
    end = profile["position"]["end"]
    return (math.degrees(math.atan2(-(end[1] - start[1]),
                                    end[0] - start[0])) + 360) % 360


def test_movement_profile_is_stored_and_cleared_with_the_session(tmp_path):
    analyzer = TrackMovementAnalyzer()
    _feed(analyzer, _line(40, 0.0, 1.5, 50.0, 100.0, 200.0, 100.0))
    profile = _profile(analyzer)
    db = tmp_path / "movement.db"
    log = ResultLogger(db, session="clip")
    try:
        assert log.log_track_movement("clip", [profile]) == 1
        stored = log.movement_for("clip", 1)
        assert stored is not None
        assert stored["kinematics"]["mean_speed"] == pytest.approx(
            profile["kinematics"]["mean_speed"])
        assert stored["limits"] == profile["limits"]
        assert log.clear_session_movement("clip") == 1
        assert log.movement_for("clip", 1) is None
    finally:
        log.close()
