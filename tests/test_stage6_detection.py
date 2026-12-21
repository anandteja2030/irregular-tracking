"""Stage 6 tests: detector facts, uncertain classes and coverage accounting."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, ROOT)

from config.config import DetectorConfig
from src.analysis.coverage import CoverageTracker
from src.api.main import create_app
from src.pipeline import TrackingPipeline
from src.video.object_detector import YoloObjectDetector

# The model's own name for a motorcycle is "motorbike"; the allow-list must
# use the real class name or that class can never be detected.
REQUIRED_CLASSES = {"person", "backpack", "handbag", "suitcase", "car",
                    "truck", "bus", "motorbike", "bicycle"}


def test_model_reports_its_real_coco_class_list():
    names = [line.strip() for line in
             (Path(ROOT) / "models" / "coco.names").read_text().splitlines()
             if line.strip()]
    assert len(names) == 80
    assert REQUIRED_CLASSES <= {name.lower() for name in names}
    detector = YoloObjectDetector()
    assert detector.supported_classes == names
    assert detector.allowed_classes == sorted(
        {name.lower() for name in DetectorConfig().classes})


def test_system_endpoint_reports_supported_and_allowed_classes():
    client = TestClient(create_app())
    body = client.get("/api/v1/system").json()
    detector = body["detector"]
    assert detector["supported_class_count"] == len(detector["supported_classes"])
    assert detector["supported_class_count"] == 80
    assert REQUIRED_CLASSES <= set(detector["supported_classes"])
    assert REQUIRED_CLASSES <= set(detector["allowed_classes"])
    assert "unknown class" in detector["uncertain_note"]
    assert detector["uncertain_confidence"] < detector["confidence"]


def test_coverage_is_complete_only_for_contiguous_frames():
    tracker = CoverageTracker()
    for frame in range(5):
        tracker.record(frame, frame / 10.0, detections=2)
    payload = tracker.payload(expected_frames=5)
    assert payload["frames_processed"] == 5
    assert payload["frames_skipped"] == 0
    assert payload["coverage_complete"] is True
    assert payload["timestamps"]["source"] == "capture_timestamp"
    assert payload["detections"] == 10


def test_coverage_never_claims_complete_when_a_frame_is_skipped():
    tracker = CoverageTracker()
    for frame in (0, 1, 3):
        tracker.record(frame, frame / 10.0, detections=1, uncertain=1)
    payload = tracker.payload(expected_frames=4)
    assert payload["frames_processed"] == 3
    assert payload["frames_skipped"] == 1
    assert payload["frames_missing"] == 0
    assert payload["coverage_complete"] is False
    assert "skipped frame" in payload["statement"]
    assert payload["uncertain_detections"] == 3


def test_coverage_reports_missing_frames_and_failures():
    tracker = CoverageTracker()
    for frame in range(3):
        tracker.record(frame, None, detections=0)
    tracker.record_failure(3, "decode error")
    payload = tracker.payload(expected_frames=6)
    assert payload["frames_missing"] == 3
    assert payload["processing_failures"] == 1
    assert payload["coverage_complete"] is False
    assert "never arrived" in payload["statement"]
    assert "decode error" in payload["failure_notes"][0]
    assert payload["timestamps"]["source"] == "none"


def test_pipeline_records_skipped_frames_without_complete_coverage():
    pipeline = TrackingPipeline(session="coverage")
    frame = np.zeros((120, 160, 3), dtype=np.uint8)
    pipeline.process_frame(frame, 0, 10.0)
    pipeline.process_frame(frame, 2, 10.0)
    payload = pipeline.coverage_payload(expected_frames=3)
    assert payload["frames_processed"] == 2
    assert payload["frames_skipped"] == 1
    assert payload["coverage_complete"] is False


def test_detector_uncertainty_floor_is_below_the_named_class_threshold():
    cfg = DetectorConfig()
    assert 0 < cfg.uncertain_confidence < cfg.confidence
