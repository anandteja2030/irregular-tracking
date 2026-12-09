"""Health and runtime/system status."""
from __future__ import annotations

import platform
import sys
import time
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from fastapi import APIRouter, Request

from config.config import load_config
from src.api import API_VERSION
from src.api.probe import VIDEO_EXTENSIONS
from src.api.settings import settings as api_settings
from src.api.uploads import ALLOWED_EXTENSIONS, ALLOWED_MIME_TYPES
from src.video.object_detector import get_object_detector

router = APIRouter(tags=["system"])


def _pkg(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def _detector_status(cfg) -> dict:
    """Measured detector capability: what it is, and what it will not name."""
    detector = get_object_detector()
    allowed = sorted({str(n).lower() for n in cfg.detector.classes})
    return {
        "model": "YOLOv4-tiny (COCO, 80 classes)",
        "available": detector.available,
        "unavailable_reason": detector.error,
        "classes": allowed,
        "classes_all": not allowed,
        "classes_note": (
            "Empty allow-list: every COCO class the model knows can become a "
            "track." if not allowed else
            "Detections outside this allow-list are not tracked. Only classes "
            "the model names are reported; the colour/contour engine used for "
            "synthetic clips reports no class at all."),
        "confidence": cfg.detector.confidence,
        "nms_iou": cfg.detector.nms_iou,
        "input_size": cfg.detector.input_size,
    }


@router.get("/health", summary="Liveness probe")
def health(request: Request) -> dict:
    """Always cheap: no disk I/O, no config reads beyond the app start time."""
    started = getattr(request.app.state, "started_monotonic", time.monotonic())
    return {
        "status": "ok",
        "version": API_VERSION,
        "uptime_s": round(time.monotonic() - started, 1),
    }


@router.get("/system", summary="Runtime, dependency and storage status")
def system_status() -> dict:
    """Measured environment facts only - no invented capability flags."""
    cfg = load_config()
    db_path = Path(cfg.paths.db)
    samples_dir = Path(cfg.paths.samples)
    output_dir = Path(cfg.paths.output)

    db_bytes = db_path.stat().st_size if db_path.is_file() else 0
    try:
        samples = sorted(p for p in samples_dir.iterdir()
                         if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS)
    except OSError:
        samples = []
    try:
        output_files = [p for p in output_dir.iterdir() if p.is_file()]
    except OSError:
        output_files = []

    return {
        "version": API_VERSION,
        "python": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "packages": {
            "fastapi": _pkg("fastapi"),
            "pydantic": _pkg("pydantic"),
            "numpy": _pkg("numpy"),
            "opencv-python": _pkg("opencv-python")
            or _pkg("opencv-python-headless"),
            "scikit-learn": _pkg("scikit-learn"),
            "pandas": _pkg("pandas"),
            "scipy": _pkg("scipy"),
        },
        "storage": {
            "db": {"path": str(db_path), "exists": db_path.is_file(),
                   "bytes": db_bytes},
            "samples": {"path": str(samples_dir), "exists": samples_dir.is_dir(),
                        "videos": len(samples),
                        "bytes": sum(p.stat().st_size for p in samples)},
            "output": {"path": str(output_dir), "exists": output_dir.is_dir(),
                       "files": len(output_files),
                       "bytes": sum(p.stat().st_size for p in output_files)},
        },
        "runtime": {"executable": sys.executable, "pid": __import__("os").getpid()},
        # Display-safe runtime limits. These are the same values enforced by
        # the upload stream and job admission checks, not illustrative defaults.
        "limits": {
            "max_upload_bytes": api_settings.max_upload_bytes,
            "upload_ttl_s": api_settings.upload_ttl_s,
            "max_workers": api_settings.max_workers,
            "max_frames_cap": api_settings.max_frames_cap,
        },
        "formats": {
            "extensions": sorted(ALLOWED_EXTENSIONS),
            "mime_types": sorted(ALLOWED_MIME_TYPES),
        },
        # What the detector can name, stated instead of assumed. `available`
        # is a real load result (the shared detector instance), not a flag.
        "detector": _detector_status(cfg),
        "configuration": {
            "writable": True,
            "persistence": "process_local",
            "resets_on_restart": True,
            "paths_read_only": True,
        },
    }
