"""Live capture detection contract.

A webcam is not a curated clip: objects are unsorted, some are unsaturated and
the pretrained model misses classes it was never trained on. These tests pin the
three behaviours that make a live frame show every object that is really there:

* candidates are reported from their first measured frame (and still marked
  unconfirmed), so nothing is invisible while the tracker debounces;
* the detector's boxes are unioned with colour/motion candidates, with the
  detector winning wherever both agree, so one object never gets two boxes;
* live captures confirm an identity after two hits without changing the
  file-run default.
"""
from __future__ import annotations

import cv2
import numpy as np

from src.pipeline import TrackingPipeline
from src.video.detection import ObjectDetection


def _detection(x: int, y: int, w: int, h: int, frame: int = 0) -> ObjectDetection:
    return ObjectDetection(
        frame_idx=frame, bbox=(x, y, w, h),
        centroid=(x + w / 2.0, y + h / 2.0), area=float(w * h),
        color=None, shape="rectangle", aspect=w / max(h, 1),
        class_name="person", confidence=0.9)


def _moving_frame(offset: int) -> np.ndarray:
    """Dark scene with one unsaturated grey square moving right."""
    frame = np.full((240, 320, 3), 30, np.uint8)
    cv2.rectangle(frame, (offset, 100), (offset + 50, 160), (120, 120, 120), -1)
    return frame


def test_candidates_are_reported_from_the_first_measured_frame() -> None:
    live = TrackingPipeline(session="cand", motion_augment=True,
                            report_candidates=True, tracking_min_hits=5)
    # Frame 0 only seeds the background model; frame 1 measures the square.
    live.process_frame(_moving_frame(40), 0, 12.0)
    result = live.process_frame(_moving_frame(62), 1, 12.0)
    assert result.entries, "a measured object must be reported immediately"
    assert all(entry["confirmed"] is False for entry in result.entries)
    assert all(entry["misses"] == 0 for entry in result.entries)

    hidden = TrackingPipeline(session="cand-hidden", motion_augment=True,
                              tracking_min_hits=5)
    hidden.process_frame(_moving_frame(40), 0, 12.0)
    assert hidden.process_frame(_moving_frame(62), 1, 12.0).entries == []


def test_detector_boxes_win_and_unrecognised_objects_are_added() -> None:
    pipeline = TrackingPipeline(session="merge")
    detected = [_detection(10, 10, 100, 120)]
    extras = [
        _detection(14, 14, 96, 116),    # same object, detected box wins
        _detection(200, 60, 60, 60),    # a real second object
    ]
    merged = pipeline._merge_detections(detected, extras, 240 * 320)
    assert len(merged) == 2
    assert merged[0].class_name == "person"
    assert merged[1].bbox == (200, 60, 60, 60)


def test_merge_drops_specks_and_slivers() -> None:
    pipeline = TrackingPipeline(session="merge-filter")
    extras = [
        _detection(0, 0, 5, 5),          # 25 px: below the area floor
        _detection(100, 0, 200, 6),      # a long thin sliver
    ]
    merged = pipeline._merge_detections([], extras, 240 * 320)
    assert merged == []


def test_a_patch_inside_a_detected_object_is_not_a_second_box() -> None:
    pipeline = TrackingPipeline(session="merge-inside")
    detected = [_detection(0, 0, 200, 200)]
    extras = [_detection(80, 80, 30, 30)]     # saturated patch on the object
    assert len(pipeline._merge_detections(detected, extras, 240 * 320)) == 1


def test_live_min_hits_confirms_after_two_observations() -> None:
    pipeline = TrackingPipeline(session="confirm", motion_augment=True,
                                report_candidates=True, tracking_min_hits=2)
    pipeline.process_frame(_moving_frame(40), 0, 12.0)
    first = pipeline.process_frame(_moving_frame(62), 1, 12.0)
    second = pipeline.process_frame(_moving_frame(84), 2, 12.0)
    assert first.entries and not any(e["confirmed"] for e in first.entries)
    assert second.entries and any(e["confirmed"] for e in second.entries)
