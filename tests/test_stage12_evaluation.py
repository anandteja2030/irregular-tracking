"""STAGE 12: dataset readiness, advanced metrics and stored benchmark runs.

The metric tests use a small hand-written fixture that is clearly test data.
It is not a CCTV dataset and no real-world accuracy is claimed from it.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from config.config import PROJECT_ROOT, load_config
from src.api.main import app
from src.evaluation import datasets
from src.evaluation.evaluation import evaluate
from src.evaluation.report import render_report

REPO = Path(__file__).resolve().parents[1]
SAMPLE = REPO / "samples" / "anomaly_clip.mp4"


def _fixture_documents() -> tuple[dict, dict]:
    ground_truth = {
        "schema_version": 1,
        "videos": [
            {
                "video_id": "fixture_day",
                "category": "banking",
                "conditions": ["day", "indoor"],
                "objects": [
                    {
                        "object_id": "person-1",
                        "label": "Anomaly",
                        "category": "loitering",
                        "object_class": "person",
                        "frames": [
                            {"frame_idx": 0, "bbox": [0, 0, 10, 10]},
                            {"frame_idx": 1, "bbox": [1, 0, 10, 10]},
                            {"frame_idx": 2, "bbox": [2, 0, 10, 10]},
                        ],
                    },
                    {
                        "object_id": "car-1",
                        "label": "Normal",
                        "object_class": "car",
                        "frames": [
                            {"frame_idx": 0, "bbox": [100, 100, 20, 20]},
                            {"frame_idx": 1, "bbox": [102, 100, 20, 20]},
                        ],
                    },
                ],
            },
            {
                "video_id": "fixture_night",
                "category": "restricted",
                "conditions": ["night", "outdoor", "occlusion"],
                "objects": [
                    {
                        "object_id": "person-2",
                        "label": "Anomaly",
                        "object_class": "person",
                        "frames": [
                            {"frame_idx": 0, "bbox": [50, 50, 10, 10]},
                            {"frame_idx": 1, "bbox": [51, 50, 10, 10]},
                        ],
                    }
                ],
            },
        ],
    }
    predictions = {
        "schema_version": 1,
        "videos": [
            {
                "video_id": "fixture_day",
                "frames": [
                    {"frame_idx": 0, "objects": [
                        {"track_id": 1, "bbox": [0, 0, 10, 10],
                         "level": "Suspicious", "object_class": "person",
                         "confidence": 0.9, "anomaly_score": 0.8},
                        {"track_id": 2, "bbox": [100, 100, 20, 20],
                         "level": "Normal", "object_class": "car",
                         "confidence": 0.7, "anomaly_score": 0.1},
                    ]},
                    {"frame_idx": 1, "objects": [
                        {"track_id": 1, "bbox": [1, 0, 10, 10],
                         "level": "Irregular", "object_class": "person",
                         "confidence": 0.85, "anomaly_score": 0.9},
                        {"track_id": 2, "bbox": [102, 100, 20, 20],
                         "level": "Normal", "object_class": "car",
                         "confidence": 0.6, "anomaly_score": 0.2},
                    ]},
                    {"frame_idx": 2, "objects": [
                        {"track_id": 1, "bbox": [2, 0, 10, 10],
                         "level": "Suspicious", "object_class": "person",
                         "confidence": 0.8, "anomaly_score": 0.7},
                        {"track_id": 9, "bbox": [300, 300, 10, 10],
                         "level": "Suspicious", "object_class": "person",
                         "confidence": 0.4, "anomaly_score": 0.6},
                    ]},
                ],
            },
            {
                "video_id": "fixture_night",
                "frames": [
                    {"frame_idx": 0, "objects": [
                        {"track_id": 3, "bbox": [50, 50, 10, 10],
                         "level": "Normal", "object_class": "person",
                         "confidence": 0.5, "anomaly_score": 0.2},
                    ]},
                    {"frame_idx": 1, "objects": [
                        {"track_id": 3, "bbox": [51, 50, 10, 10],
                         "level": "Normal", "object_class": "person",
                         "confidence": 0.5, "anomaly_score": 0.25},
                    ]},
                ],
            },
        ],
    }
    return ground_truth, predictions


def test_advanced_metrics_and_error_analysis():
    ground_truth, predictions = _fixture_documents()
    result = evaluate(ground_truth, predictions, runtime={
        "frames": 5, "wall_s": 1.5, "fps": 3.333})
    overall = result["overall"]
    detection = overall["detection"]
    anomaly = overall["anomaly"]

    assert detection["per_class"]["person"]["tp"] == 5
    assert detection["per_class"]["car"]["tp"] == 2
    assert detection["per_class"]["person"]["fp"] == 1
    assert detection["class_accuracy"] == 1.0
    assert detection["mean_average_precision"] is not None
    assert detection["mean_average_precision_reason"] is None
    assert anomaly["roc_auc"] is not None
    assert 0.0 <= anomaly["roc_auc"] <= 1.0
    assert anomaly["event_level"]["tp"] == 1
    assert anomaly["event_level"]["fn"] == 1
    assert anomaly["event_level"]["fp"] == 1
    assert anomaly["event_level"]["duplicate_alerts"] == 0
    assert anomaly["detection_delay"]["available"] is True

    errors = result["errors"]
    assert errors["counts"]["false_positives"] == 1
    assert errors["counts"]["missed_anomalies"] >= 1
    assert errors["false_positives"][0]["track_id"] == "9"
    assert result["conditions"]["night"]["videos"] == 1
    assert result["conditions"]["night"]["missed_anomalies"] >= 1
    assert result["processing"]["available"] is True
    assert result["processing"]["fps"] == 3.333

    report = render_report(result)
    assert "Detection by class" in report
    assert "Mean average precision" in report
    assert "Event-level anomaly metrics" in report
    assert "ROC-AUC" in report
    assert "Error analysis" in report
    assert "Conditions" in report


def test_unavailable_metrics_say_why():
    ground_truth, predictions = _fixture_documents()
    for video in ground_truth["videos"]:
        for obj in video["objects"]:
            obj.pop("object_class", None)
    for video in predictions["videos"]:
        for frame in video["frames"]:
            for obj in frame["objects"]:
                obj.pop("confidence", None)
                obj.pop("anomaly_score", None)
    result = evaluate(ground_truth, predictions)
    detection = result["overall"]["detection"]
    anomaly = result["overall"]["anomaly"]
    assert detection["mean_average_precision"] is None
    assert "object_class" in detection["mean_average_precision_reason"]
    assert anomaly["roc_auc"] is None
    assert anomaly["roc_auc_reason"]
    assert result["processing"]["available"] is False


def test_dataset_template_reports_not_yet_measured():
    status = datasets.manifest_status()
    assert status["accuracy_status"] == "NOT YET MEASURED"
    assert status["configured"] is False
    assert status["videos"] == 0
    assert status["template_path"].endswith("dataset_manifest.template.json")
    assert status["instructions_path"].endswith("annotation_instructions.md")
    assert set(status["by_category"]) == set(datasets.CATEGORIES)


def test_manifest_validation_rejects_bad_entries(tmp_path):
    manifest = {
        "schema_version": 1,
        "dataset_id": "bad",
        "videos": [{
            "video_id": "v1", "path": "missing.mp4",
            "annotation_path": "missing.json", "category": "unknown",
            "conditions": ["day"], "split": "test",
        }],
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(datasets.DatasetError) as error:
        datasets.load_manifest(path)
    assert error.value.code == "manifest_invalid"

    manifest["videos"][0]["category"] = "banking"
    manifest["videos"][0]["split"] = "tuning"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(datasets.DatasetError):
        datasets.load_manifest(path)


def test_run_refuses_without_test_split(tmp_path):
    manifest = {
        "schema_version": 1,
        "dataset_id": "train-only",
        "videos": [{
            "video_id": "v1", "path": str(SAMPLE),
            "annotation_path": str(tmp_path / "a.json"),
            "category": "banking", "conditions": ["day"], "split": "train",
        }],
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(datasets.DatasetError) as error:
        datasets.run_benchmark(path)
    assert error.value.code == "no_test_videos"


def test_benchmark_run_is_stored_with_artifacts(tmp_path, monkeypatch):
    cfg = load_config()
    original = cfg.paths.db
    cfg.paths.db = tmp_path / "eval.db"
    try:
        annotation = {
            "schema_version": 1,
            "videos": [{
                "video_id": "sample_fixture",
                "category": "banking",
                "conditions": ["day", "indoor"],
                "objects": [{
                    "object_id": "person-1", "label": "Normal",
                    "object_class": "person",
                    "frames": [{"frame_idx": 0, "bbox": [0, 0, 10, 10]}],
                }],
            }],
        }
        annotation_path = tmp_path / "annotation.json"
        annotation_path.write_text(json.dumps(annotation), encoding="utf-8")
        manifest = {
            "schema_version": 1,
            "dataset_id": "fixture-dataset",
            "name": "Test fixture (not real CCTV)",
            "videos": [{
                "video_id": "sample_fixture", "path": str(SAMPLE),
                "annotation_path": str(annotation_path),
                "category": "banking", "conditions": ["day", "indoor"],
                "split": "test",
            }],
        }
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        record = datasets.run_benchmark(
            manifest_path, max_frames=3, output_root=tmp_path / "runs")
        assert record["status"] == "completed"
        assert record["independent_validation"] is True
        assert record["videos"] == 1
        assert record["frames"] == 3
        assert Path(record["report_path"]).is_file()
        assert Path(record["evaluation_path"]).is_file()
        assert Path(record["predictions_path"]).is_file()
        assert "Detection by class" in Path(record["report_path"]).read_text()
        stored = datasets.get_run(record["run_id"])
        assert stored is not None
        assert stored["dataset_id"] == "fixture-dataset"
        assert stored["metrics"]["detection"]["tp"] >= 0
        assert datasets.list_runs(dataset_id="fixture-dataset")
    finally:
        cfg.paths.db = original


def test_api_exposes_dataset_status_and_runs(tmp_path, monkeypatch):
    cfg = load_config()
    original = cfg.paths.db
    cfg.paths.db = tmp_path / "api-eval.db"
    try:
        with TestClient(app) as client:
            status = client.get("/api/v1/evaluation/datasets")
            assert status.status_code == 200
            assert status.json()["accuracy_status"] == "NOT YET MEASURED"
            template = client.get("/api/v1/evaluation/datasets/template")
            assert template.status_code == 200
            assert template.json()["schema_version"] == 1
            instructions = client.get(
                "/api/v1/evaluation/annotation-instructions")
            assert instructions.status_code == 200
            assert "NOT YET MEASURED" in instructions.text
            runs = client.get("/api/v1/evaluation/runs")
            assert runs.status_code == 200
            assert runs.json()["count"] == 0
            missing = client.get("/api/v1/evaluation/runs/does-not-exist")
            assert missing.status_code == 404
    finally:
        cfg.paths.db = original
