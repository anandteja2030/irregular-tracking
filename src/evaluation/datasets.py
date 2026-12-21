"""Dataset registry and reproducible benchmark runs (Stage 12).

A dataset manifest lists real, lawfully obtained CCTV clips with verified
annotations. The repository ships a template and instructions only: no
footage and no evaluation numbers are invented. When no test-split clip
exists, the status is ``NOT YET MEASURED`` and a run is refused.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import platform
import secrets
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config.config import PROJECT_ROOT, load_config
from src.evaluation.adapter import frames_to_predictions
from src.evaluation.annotations import (
    DEFAULT_IOU_THRESHOLD,
    AnnotationError,
    GroundTruthVideo,
    load_ground_truth,
)
from src.evaluation.evaluation import evaluate
from src.evaluation.report import render_report

MANIFEST_VERSION = 1
CATEGORIES: tuple[str, ...] = ("banking", "college", "restricted", "general")
CATEGORY_LABELS = {
    "banking": "Banking CCTV",
    "college": "College campus CCTV",
    "restricted": "Restricted-area CCTV",
    "general": "General security CCTV",
}
CONDITIONS: tuple[str, ...] = (
    "day", "night", "indoor", "outdoor", "crowded", "sparse", "occlusion",
    "low_resolution", "high_angle", "low_angle", "variable_lighting",
)
SPLITS: tuple[str, ...] = ("train", "validation", "test")
ACCURACY_NOT_MEASURED = "NOT YET MEASURED"
DEFAULT_MANIFEST = PROJECT_ROOT / "datasets" / "dataset_manifest.json"
TEMPLATE_MANIFEST = PROJECT_ROOT / "datasets" / "dataset_manifest.template.json"
INSTRUCTIONS = PROJECT_ROOT / "datasets" / "annotation_instructions.md"
OUTPUT_ROOT = PROJECT_ROOT / "output" / "evaluation"
_PREDICTION_FIELDS = ("track_id", "centroid", "bbox_wh", "level",
                      "class_name", "confidence", "fused_score")


class DatasetError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha256(path: Path) -> str | None:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


def _git(*args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(PROJECT_ROOT), *args],
            capture_output=True, text=True, check=False, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def model_version() -> dict:
    config = load_config()
    weights = Path(config.detector.model_dir) / config.detector.weights
    return {
        "detector": "YOLOv4-tiny (OpenCV DNN)",
        "weights": config.detector.weights,
        "weights_sha256": _sha256(weights),
        "config_sha256": _sha256(PROJECT_ROOT / "config" / "config.py"),
        "git_commit": _git("rev-parse", "HEAD"),
        "git_dirty": bool(_git("status", "--porcelain")),
        "python": platform.python_version(),
    }


def default_manifest_path() -> Path:
    return DEFAULT_MANIFEST if DEFAULT_MANIFEST.is_file() else TEMPLATE_MANIFEST


def _resolve(base: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else (base / path)


def load_manifest(path: Path | str | None = None) -> dict:
    manifest_path = Path(path or default_manifest_path())
    if not manifest_path.is_file():
        raise DatasetError(
            "manifest_missing",
            f"No dataset manifest at {manifest_path}. Copy "
            "datasets/dataset_manifest.template.json and add real clips.")
    try:
        document = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError) as exc:
        raise DatasetError("manifest_unreadable", str(exc)) from exc
    except json.JSONDecodeError as exc:
        raise DatasetError("manifest_invalid", f"Invalid JSON: {exc}") from exc
    if not isinstance(document, dict):
        raise DatasetError("manifest_invalid", "Manifest must be a JSON object.")
    if document.get("schema_version") != MANIFEST_VERSION:
        raise DatasetError(
            "manifest_invalid",
            f"schema_version must be {MANIFEST_VERSION}.")
    dataset_id = str(document.get("dataset_id") or "").strip()
    if not dataset_id:
        raise DatasetError("manifest_invalid", "dataset_id is required.")
    videos = document.get("videos")
    if not isinstance(videos, list):
        raise DatasetError("manifest_invalid", "videos must be a list.")
    base = manifest_path.parent
    seen: set[str] = set()
    normalized: list[dict] = []
    for index, raw in enumerate(videos):
        if not isinstance(raw, dict):
            raise DatasetError("manifest_invalid",
                               f"videos[{index}] must be an object.")
        video_id = str(raw.get("video_id") or "").strip()
        if not video_id:
            raise DatasetError("manifest_invalid",
                               f"videos[{index}].video_id is required.")
        if video_id in seen:
            raise DatasetError("manifest_invalid",
                               f"duplicate video_id {video_id!r}.")
        seen.add(video_id)
        category = str(raw.get("category") or "").strip().lower()
        if category not in CATEGORIES:
            raise DatasetError(
                "manifest_invalid",
                f"videos[{index}].category must be one of {CATEGORIES}.")
        split = str(raw.get("split") or "").strip().lower()
        if split not in SPLITS:
            raise DatasetError(
                "manifest_invalid",
                f"videos[{index}].split must be one of {SPLITS}.")
        conditions = raw.get("conditions") or []
        if not isinstance(conditions, list) or any(
                str(item).strip().lower() not in CONDITIONS
                for item in conditions):
            raise DatasetError(
                "manifest_invalid",
                f"videos[{index}].conditions must use {CONDITIONS}.")
        video_path = str(raw.get("path") or "").strip()
        annotation_path = str(raw.get("annotation_path") or "").strip()
        if not video_path or not annotation_path:
            raise DatasetError(
                "manifest_invalid",
                f"videos[{index}] needs path and annotation_path.")
        normalized.append({
            "video_id": video_id,
            "category": category,
            "split": split,
            "conditions": [str(item).strip().lower() for item in conditions],
            "path": str(_resolve(base, video_path)),
            "annotation_path": str(_resolve(base, annotation_path)),
            "source": raw.get("source"),
            "license": raw.get("license"),
            "consent": raw.get("consent"),
            "notes": raw.get("notes"),
        })
    return {
        "schema_version": MANIFEST_VERSION,
        "dataset_id": dataset_id,
        "name": str(document.get("name") or dataset_id),
        "description": document.get("description"),
        "license": document.get("license"),
        "consent": document.get("consent"),
        "path": str(manifest_path),
        "videos": normalized,
    }


def manifest_status(path: Path | str | None = None) -> dict:
    manifest_path = Path(path or default_manifest_path())
    configured = manifest_path.is_file() and manifest_path != TEMPLATE_MANIFEST
    base = {
        "configured": configured,
        "manifest_path": str(manifest_path),
        "template_path": str(TEMPLATE_MANIFEST),
        "instructions_path": str(INSTRUCTIONS),
        "categories": [{"id": key, "label": CATEGORY_LABELS[key]}
                       for key in CATEGORIES],
        "conditions": list(CONDITIONS),
        "splits": list(SPLITS),
        "accuracy_status": ACCURACY_NOT_MEASURED,
        "accuracy_reason": (
            "No verified, lawfully obtained test-split CCTV dataset is "
            "present in this repository. Real-world accuracy is NOT YET "
            "MEASURED; the framework and annotation workflow are ready."),
    }
    if not configured:
        return {**base, "dataset": None, "videos": 0,
                "by_category": {key: 0 for key in CATEGORIES},
                "by_split": {key: 0 for key in SPLITS},
                "missing_files": [], "runs": []}
    try:
        manifest = load_manifest(manifest_path)
    except DatasetError as exc:
        return {**base, "dataset": None, "error": exc.message,
                "videos": 0, "by_category": {}, "by_split": {},
                "missing_files": [], "runs": []}
    by_category = {key: 0 for key in CATEGORIES}
    by_split = {key: 0 for key in SPLITS}
    missing: list[str] = []
    for video in manifest["videos"]:
        by_category[video["category"]] += 1
        by_split[video["split"]] += 1
        for key in ("path", "annotation_path"):
            if not Path(video[key]).is_file():
                missing.append(f"{video['video_id']}:{key}")
    runs = list_runs(dataset_id=manifest["dataset_id"], limit=20)
    measured = [run for run in runs
                if run["status"] == "completed"
                and run["independent_validation"]]
    accuracy_status = "MEASURED" if measured else ACCURACY_NOT_MEASURED
    reason = base["accuracy_reason"]
    if measured:
        reason = ("A completed run on test-split data exists. Read its "
                  "metrics, conditions and error analysis; do not reuse the "
                  "test split for tuning.")
    elif by_split.get("test", 0) == 0:
        reason = ("The manifest has no test-split videos, so no independent "
                  "validation can be reported. Real-world accuracy is NOT YET "
                  "MEASURED.")
    return {
        **base,
        "accuracy_status": accuracy_status,
        "accuracy_reason": reason,
        "dataset": {key: manifest[key] for key in
                    ("dataset_id", "name", "description", "license",
                     "consent", "path")},
        "videos": len(manifest["videos"]),
        "by_category": by_category,
        "by_split": by_split,
        "missing_files": missing,
        "runs": runs,
    }


def _compact_frame(result):
    entries = [{key: entry[key] for key in _PREDICTION_FIELDS if key in entry}
               for entry in result.entries]
    return dataclasses.replace(
        result, annotated_bgr=None, entries=entries)


def _run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"eval_{stamp}_{secrets.token_hex(3)}"


def _ensure_runs_table(conn: sqlite3.Connection) -> None:
    from src.analysis.migrations import apply_migrations
    apply_migrations(conn)


def store_run(record: dict, db_path: Path | str | None = None) -> None:
    path = Path(db_path or load_config().paths.db)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10.0)
    try:
        _ensure_runs_table(conn)
        conn.execute(
            "INSERT OR REPLACE INTO evaluation_runs (run_id, dataset_id,"
            " dataset_name, status, created_utc, model_version, config_json,"
            " metrics_json, confusion_json, errors_json, report_path,"
            " evaluation_path, predictions_path, iou_threshold, videos,"
            " frames, split, independent_validation, notes)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (record["run_id"], record["dataset_id"], record.get("dataset_name"),
             record["status"], record["created_utc"],
             json.dumps(record.get("model_version")),
             json.dumps(record.get("config")),
             json.dumps(record.get("metrics")),
             json.dumps(record.get("confusion_matrix")),
             json.dumps(record.get("errors")),
             record.get("report_path"), record.get("evaluation_path"),
             record.get("predictions_path"), record.get("iou_threshold"),
             record.get("videos"), record.get("frames"), record.get("split"),
             int(bool(record.get("independent_validation"))),
             record.get("notes")))
        conn.commit()
    finally:
        conn.close()


def _run_from_row(row: sqlite3.Row) -> dict:
    def load(value):
        try:
            return json.loads(value) if value else None
        except (TypeError, ValueError):
            return None

    return {
        "run_id": row["run_id"],
        "dataset_id": row["dataset_id"],
        "dataset_name": row["dataset_name"],
        "status": row["status"],
        "created_utc": row["created_utc"],
        "model_version": load(row["model_version"]),
        "config": load(row["config_json"]),
        "metrics": load(row["metrics_json"]),
        "confusion_matrix": load(row["confusion_json"]),
        "errors": load(row["errors_json"]),
        "report_path": row["report_path"],
        "evaluation_path": row["evaluation_path"],
        "predictions_path": row["predictions_path"],
        "iou_threshold": row["iou_threshold"],
        "videos": row["videos"],
        "frames": row["frames"],
        "split": row["split"],
        "independent_validation": bool(row["independent_validation"]),
        "notes": row["notes"],
    }


def list_runs(dataset_id: str | None = None, limit: int = 50,
              db_path: Path | str | None = None) -> list[dict]:
    path = Path(db_path or load_config().paths.db)
    if not path.is_file():
        return []
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table'"
            " AND name='evaluation_runs'").fetchone()
        if not exists:
            return []
        if dataset_id:
            rows = conn.execute(
                "SELECT * FROM evaluation_runs WHERE dataset_id = ?"
                " ORDER BY created_utc DESC LIMIT ?",
                (dataset_id, max(1, min(200, limit)))).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM evaluation_runs ORDER BY created_utc DESC"
                " LIMIT ?", (max(1, min(200, limit)),)).fetchall()
        return [_run_from_row(row) for row in rows]
    finally:
        conn.close()


def get_run(run_id: str, db_path: Path | str | None = None) -> dict | None:
    path = Path(db_path or load_config().paths.db)
    if not path.is_file():
        return None
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table'"
            " AND name='evaluation_runs'").fetchone()
        if not exists:
            return None
        row = conn.execute(
            "SELECT * FROM evaluation_runs WHERE run_id = ?",
            (run_id,)).fetchone()
        return _run_from_row(row) if row else None
    finally:
        conn.close()


def _load_ground_truth_videos(manifest: dict,
                              wanted: set[str]) -> tuple[GroundTruthVideo, ...]:
    cache: dict[str, tuple[GroundTruthVideo, ...]] = {}
    selected: list[GroundTruthVideo] = []
    for video in manifest["videos"]:
        if video["video_id"] not in wanted:
            continue
        annotation = video["annotation_path"]
        if annotation not in cache:
            try:
                cache[annotation] = load_ground_truth(annotation)
            except AnnotationError as exc:
                raise DatasetError(
                    "annotation_invalid",
                    f"{video['video_id']}: {exc}") from exc
        match = next((item for item in cache[annotation]
                      if item.video_id == video["video_id"]), None)
        if match is None:
            raise DatasetError(
                "annotation_missing_video",
                f"{video['video_id']} is not present in {annotation}.")
        selected.append(dataclasses.replace(
            match,
            category=video["category"],
            conditions=tuple(video["conditions"]),
            source=video.get("source")))
    return tuple(selected)


def run_benchmark(manifest_path: Path | str | None = None, *,
                  allow_non_test: bool = False,
                  max_frames: int | None = None,
                  iou_threshold: float = DEFAULT_IOU_THRESHOLD,
                  output_root: Path | str | None = None,
                  db_path: Path | str | None = None) -> dict:
    """Run the real pipeline over test-split clips and store one run record."""
    manifest = load_manifest(manifest_path)
    test_videos = [video for video in manifest["videos"]
                   if video["split"] == "test"]
    if not test_videos and not allow_non_test:
        raise DatasetError(
            "no_test_videos",
            "The manifest has no test-split videos. Real-world accuracy is "
            "NOT YET MEASURED. Add verified test clips, or pass "
            "allow_non_test=true to run a non-independent diagnostic.")
    selected = test_videos or manifest["videos"]
    if not selected:
        raise DatasetError("no_videos", "The manifest contains no videos.")
    for video in selected:
        for key in ("path", "annotation_path"):
            if not Path(video[key]).is_file():
                raise DatasetError(
                    "file_missing",
                    f"{video['video_id']}: {key} does not exist "
                    f"({video[key]}).")
    if max_frames is not None and max_frames <= 0:
        raise DatasetError("invalid_max_frames",
                           "max_frames must be greater than zero.")
    if not math.isfinite(iou_threshold) or not 0 <= iou_threshold <= 1:
        raise DatasetError("invalid_iou",
                           "iou_threshold must be between 0 and 1.")

    from src.core.analysis_service import run_analysis

    run_id = _run_id()
    output_dir = Path(output_root or OUTPUT_ROOT) / run_id
    output_dir.mkdir(parents=True, exist_ok=True)
    predictions: dict = {"schema_version": 1, "videos": []}
    frames_total = 0
    wall_total = 0.0
    per_video: list[dict] = []
    for video in selected:
        collected: list = []

        def collect(result, _fps, bucket=collected):
            bucket.append(_compact_frame(result))

        try:
            session = run_analysis(
                video["path"], Path(video["path"]).name, "file", max_frames,
                session=f"benchmark:{video['video_id']}", on_frame=collect)
        except (OSError, TypeError, ValueError) as exc:
            raise DatasetError(
                "pipeline_failed",
                f"{video['video_id']}: {exc}") from exc
        if session.error:
            raise DatasetError(
                "pipeline_failed", f"{video['video_id']}: {session.error}")
        if not collected:
            raise DatasetError(
                "pipeline_empty",
                f"{video['video_id']}: the pipeline produced no frames.")
        document = frames_to_predictions(video["video_id"], collected)
        predictions["videos"].extend(document["videos"])
        frames_total += session.frames_processed
        wall_total += float(session.wall_s or 0.0)
        per_video.append({
            "video_id": video["video_id"],
            "category": video["category"],
            "conditions": video["conditions"],
            "split": video["split"],
            "frames": session.frames_processed,
            "wall_s": session.wall_s,
            "fps": session.fps,
        })

    ground_truth = _load_ground_truth_videos(
        manifest, {video["video_id"] for video in selected})
    runtime = {
        "frames": frames_total,
        "wall_s": round(wall_total, 3),
        "fps": round(frames_total / wall_total, 3) if wall_total > 0 else None,
        "videos": per_video,
    }
    evaluation = evaluate(ground_truth, predictions,
                          iou_threshold=iou_threshold, runtime=runtime)
    evaluation_path = output_dir / "evaluation.json"
    report_path = output_dir / "report.md"
    predictions_path = output_dir / "predictions.json"
    evaluation_path.write_text(
        json.dumps(evaluation, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    report_path.write_text(render_report(evaluation), encoding="utf-8")
    predictions_path.write_text(
        json.dumps(predictions, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")

    independent = all(video["split"] == "test" for video in selected)
    record = {
        "run_id": run_id,
        "dataset_id": manifest["dataset_id"],
        "dataset_name": manifest["name"],
        "status": "completed",
        "created_utc": _now(),
        "model_version": model_version(),
        "config": {
            "iou_threshold": iou_threshold,
            "max_frames": max_frames,
            "allow_non_test": allow_non_test,
            "matching": evaluation["matching"],
            "videos": per_video,
        },
        "metrics": evaluation["overall"],
        "confusion_matrix": evaluation["overall"]["anomaly"][
            "confusion_matrix"],
        "errors": evaluation["errors"],
        "report_path": str(report_path),
        "evaluation_path": str(evaluation_path),
        "predictions_path": str(predictions_path),
        "iou_threshold": iou_threshold,
        "videos": len(selected),
        "frames": frames_total,
        "split": "test" if independent else "mixed",
        "independent_validation": independent,
        "notes": (
            "Independent test-split run." if independent else
            "Diagnostic run on non-test data. These numbers are not "
            "independent validation and must not be presented as such."),
    }
    store_run(record, db_path=db_path)
    (output_dir / "run.json").write_text(
        json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record


def report_text(run: dict) -> str:
    path = run.get("report_path")
    if not path or not Path(path).is_file():
        raise DatasetError("report_missing",
                           "The stored report file is not available.")
    return Path(path).read_text(encoding="utf-8")
