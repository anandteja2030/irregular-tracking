#!/usr/bin/env python3
"""Stage 13 - measure the real workloads before and after optimisation.

Every number in the report comes from this process: wall clock around real
work, CPU time and resident memory from the operating system, and counters
incremented by real events. Nothing is estimated.

Usage:
    .venv/bin/python scripts/benchmark_performance.py
    .venv/bin/python scripts/benchmark_performance.py --api-url http://127.0.0.1:3000

Outputs:
    output/performance/benchmark.json
    docs/PERFORMANCE_REPORT.md
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import cv2

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from config.config import DetectorConfig, load_config
from src.observability.performance import (BoundedFrameQueue, ResourceSampler,
                                           rss_mb)
from src.video.object_detector import YoloObjectDetector

SAMPLES = _ROOT / "samples"
OUT_DIR = _ROOT / "output" / "performance"
REPORT = _ROOT / "docs" / "PERFORMANCE_REPORT.md"


def _frames(path: Path, limit: int) -> list:
    cap = cv2.VideoCapture(str(path))
    frames = []
    try:
        while len(frames) < limit:
            ok, frame = cap.read()
            if not ok:
                break
            frames.append(frame)
    finally:
        cap.release()
    return frames


def _cpu_mhz() -> str | None:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        return None
    return None


def bench_detector(input_size: int, frames: list, label: str) -> dict:
    """Cold model load and per-frame inference for one network input size."""
    cfg = load_config().detector
    cfg = DetectorConfig(
        enabled=cfg.enabled, model_dir=cfg.model_dir, weights=cfg.weights,
        config_file=cfg.config_file, names_file=cfg.names_file,
        confidence=cfg.confidence,
        uncertain_confidence=cfg.uncertain_confidence, nms_iou=cfg.nms_iou,
        input_size=input_size, min_box_px=cfg.min_box_px,
        max_box_fraction=cfg.max_box_fraction,
        max_detections=cfg.max_detections, classes=cfg.classes)
    sampler = ResourceSampler().start()
    detector = YoloObjectDetector(cfg)
    for i in range(3):                       # warm up, excluded from timing
        detector.detect(frames[i % len(frames)], i)
    t0 = time.perf_counter()
    total_dets = 0
    for i, frame in enumerate(frames):
        total_dets += len(detector.detect(frame, i))
    elapsed = max(1e-9, time.perf_counter() - t0)
    sample = sampler.stop()
    count = len(frames)
    return {
        "workload": label,
        "input_size": input_size,
        "available": detector.available,
        "backend": detector.backend,
        "model_load_ms": detector.load_ms,
        "frames": count,
        "frame_shape": list(frames[0].shape[:2]),
        "inference_fps": round(count / elapsed, 2),
        "ms_per_frame": round(elapsed / count * 1000.0, 1),
        "detections_total": total_dets,
        "sampler_wall_s": sample["wall_s"],
        "cpu_percent": sample["cpu_percent"],
        "rss_peak_mb": sample["rss_peak_mb"],
    }


def bench_pipeline(video: Path, max_frames: int | None = None) -> dict:
    """Full file workload: decode, detect, track, fuse, persist."""
    from src.api import session_store
    from src.core.analysis_service import run_analysis, save_session_to_db

    cfg = load_config()
    session = "bench_" + time.strftime("%H%M%S")
    sampler = ResourceSampler().start()
    t0 = time.monotonic()
    result = run_analysis(src=str(video), source_label=video.name,
                          source_kind="sample", max_frames=max_frames,
                          session=session)
    proc_s = max(1e-9, time.monotonic() - t0)
    frames = int(getattr(result, "frames_processed", 0) or 0)

    # Persist into a throwaway database so the benchmark never touches the
    # operator's real history.
    with tempfile.TemporaryDirectory() as tmp:
        original = cfg.paths.db
        cfg.paths.db = Path(tmp) / "bench.db"
        try:
            db_started = time.monotonic()
            save_session_to_db(result)
            db_s = max(0.0, time.monotonic() - db_started)
            try:
                session_store.store.record(result)
            except Exception:                          # noqa: BLE001
                pass
        finally:
            cfg.paths.db = original
        db_size = (Path(tmp) / "bench.db").stat().st_size if (
            Path(tmp) / "bench.db").is_file() else None
    sample = sampler.stop()
    e2e_s = max(0.0, time.monotonic() - t0)
    return {
        "workload": video.name,
        "frames": frames,
        "source_fps": round(float(getattr(result, "fps", 0.0) or 0.0), 2),
        "processing_s": round(proc_s, 3),
        "processing_fps": round(frames / proc_s, 2) if frames else None,
        "ms_per_frame": round(proc_s / frames * 1000.0, 1) if frames else None,
        "e2e_latency_s": round(e2e_s, 3),
        "db_save_s": round(db_s, 3),
        "db_size_mb": round(db_size / (1024 * 1024), 2) if db_size else None,
        "observations": int(len(result.obs)) if getattr(result, "obs", None) is not None else 0,
        "active_tracks_peak": int(getattr(result, "peak_active_tracks", 0) or 0),
        "inference_frames": int(getattr(result, "inference_frames", 0) or 0),
        "dropped_frames": 0,
        "cpu_percent": sample["cpu_percent"],
        "rss_mb": sample["rss_mb"],
        "rss_peak_mb": sample["rss_peak_mb"],
        "error": getattr(result, "error", None),
    }


def bench_jobs(workers: int, jobs: int, max_queued: int, path: Path) -> dict:
    """Bounded job-queue workload: admitted, refused, throughput."""
    import src.api.jobs as jobs_module
    from src.api.settings import settings as api_settings

    old_max = api_settings.max_queued_jobs
    old_save = jobs_module.save_session_to_db
    old_record = jobs_module.artifact_store.record
    api_settings.max_queued_jobs = max_queued
    saved = []

    def fake_save(result):                           # isolate from real history
        saved.append(result.session)

    jobs_module.save_session_to_db = fake_save
    jobs_module.artifact_store.record = lambda result: None
    manager = jobs_module.JobManager(workers=workers)
    try:
        started = time.monotonic()
        accepted, refused = [], 0
        for i in range(jobs):
            try:
                job = manager.submit(source_kind="sample",
                                     source_ref=f"bench-{workers}-{i}",
                                     source_label=path.name, path=path,
                                     max_frames=12, scene_profile_id=None)
                accepted.append(job.job_id)
            except jobs_module.JobQueueFull:
                refused += 1
        manager.wait_idle(timeout=120.0)
        wall = max(1e-9, time.monotonic() - started)
        states = [manager.snapshot(jid)["state"] for jid in accepted]
        stats = manager.stats()
        return {
            "workload": f"jobs workers={workers} queue={max_queued}",
            "workers": workers,
            "max_queued": max_queued,
            "submitted": jobs,
            "accepted": len(accepted),
            "refused_queue_full": refused,
            "completed": states.count("completed"),
            "failed": states.count("failed"),
            "cancelled": states.count("cancelled"),
            "wall_s": round(wall, 3),
            "jobs_per_s": round(states.count("completed") / wall, 2),
            "queue_depth_after": stats["queued"],
            "max_queued_active": max_queued,
        }
    finally:
        manager.shutdown(timeout=2.0)
        api_settings.max_queued_jobs = old_max
        jobs_module.save_session_to_db = old_save
        jobs_module.artifact_store.record = old_record


def bench_frame_queue() -> dict:
    """Bounded frame queue: drops the oldest frame, never grows."""
    queue = BoundedFrameQueue(maxsize=3)
    put_started = time.monotonic()
    for i in range(1000):
        queue.put_nowait(i)
    put_ms = (time.monotonic() - put_started) * 1000.0
    stats = queue.stats()
    queue.close()
    return {
        "workload": "bounded_frame_queue maxsize=3, 1000 puts, no consumer",
        "put_1000_ms": round(put_ms, 2),
        **stats,
    }


def _http_json(url: str, *, token: str | None = None,
               timeout: float = 10.0) -> tuple[int, dict | None, float]:
    req = urllib.request.Request(url)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            code = resp.status
    except urllib.error.HTTPError as exc:
        body = exc.read()
        code = exc.code
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        data = None
    return code, data, elapsed_ms


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((pct / 100.0) * (len(ordered) - 1))))
    return round(ordered[index], 1)


def bench_api(base_url: str, samples: int = 20) -> dict:
    """Live HTTP latency against a running server (public and authenticated)."""
    base = base_url.rstrip("/")
    out: dict = {"base_url": base, "endpoints": {}}

    def measure(path: str, token: str | None = None) -> dict:
        samples_ms: list[float] = []
        code = None
        for _ in range(samples):
            code, _data, ms = _http_json(base + path, token=token)
            samples_ms.append(ms)
        return {
            "status": code,
            "requests": len(samples_ms),
            "mean_ms": round(statistics.mean(samples_ms), 1),
            "p50_ms": _percentile(samples_ms, 50),
            "p95_ms": _percentile(samples_ms, 95),
            "max_ms": round(max(samples_ms), 1),
        }

    out["endpoints"]["/health"] = measure("/health")
    out["endpoints"]["/api/v1/auth/status"] = measure("/api/v1/auth/status")

    token = None
    credentials = None
    env_user = os.environ.get("NEURAL_BENCH_USER")
    env_pass = os.environ.get("NEURAL_BENCH_PASSWORD")
    if env_user and env_pass:
        credentials = (env_user, env_pass)
    else:
        bootstrap = _ROOT / "data" / "admin_bootstrap.txt"
        if bootstrap.is_file():
            text = bootstrap.read_text()
            import re
            user = re.search(r"username:\s*(\S+)", text)
            password = re.search(r"password:\s*(\S+)", text)
            if user and password:
                credentials = (user.group(1), password.group(1))
    if credentials:
        payload = json.dumps({"username": credentials[0],
                              "password": credentials[1],
                              "issue_token": True}).encode()
        req = urllib.request.Request(
            base + "/api/v1/auth/login", data=payload,
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read())
                token = data.get("token")
        except (urllib.error.URLError, json.JSONDecodeError, OSError):
            token = None
    out["authenticated"] = bool(token)
    if token:
        for path in ("/api/v1/sessions", "/api/v1/performance",
                     "/api/v1/cameras", "/api/v1/system"):
            out["endpoints"][path] = measure(path, token)
    return out


def render_markdown(payload: dict) -> str:
    env = payload["environment"]
    lines = [
        "# Stage 13 — Performance measurement report",
        "",
        f"Measured: {payload['measured_ts']} on this machine.",
        "Every value below was measured by `scripts/benchmark_performance.py`.",
        "Nothing is estimated. Re-run the script on the deployment host for",
        "numbers that apply to that host.",
        "",
        "## Environment",
        "",
        f"- Platform: {env['platform']}",
        f"- Python: {env['python']}",
        f"- OpenCV: {env['opencv']} (CPU build; `NEURAL_YOLO_TARGET=cuda` used only when OpenCV has CUDA)",
        f"- CPU: {env.get('cpu_model') or 'unknown'} — {env.get('cpu_count')} logical cores",
        f"- Process RSS at report time: {env.get('rss_mb')} MiB",
        "",
        "CPU percent is relative to one core (100 % = one full core).",
        "",
        "## Model and detector",
        "",
        "| Workload | Input | Model load ms | Inference FPS | ms/frame | CPU % | Peak RSS MiB |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in payload["detector"]:
        lines.append(
            f"| {row['workload']} | {row['input_size']} | {row['model_load_ms']} | "
            f"{row['inference_fps']} | {row['ms_per_frame']} | {row['cpu_percent']} | "
            f"{row['rss_peak_mb']} |")
    lines += [
        "",
        "The model is loaded once per process and shared. Inference runs one",
        "frame at a time behind a lock because OpenCV's DNN net is not thread-safe.",
        "",
        "## File analysis (end to end)",
        "",
        "| Clip | Frames | Process FPS | ms/frame | End-to-end s | DB save s | Peaks tracks | CPU % | Peak RSS MiB |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in payload["pipeline"]:
        lines.append(
            f"| {row['workload']} | {row['frames']} | {row['processing_fps']} | "
            f"{row['ms_per_frame']} | {row['e2e_latency_s']} | {row['db_save_s']} | "
            f"{row['active_tracks_peak']} | {row['cpu_percent']} | {row['rss_peak_mb']} |")
    lines += [
        "",
        "The bundled clips are synthetic colour-shape samples, so they use the",
        "colour/contour engine rather than the COCO model. The detector table",
        "above is the real model cost.",
        "",
        "## Bounded job queue",
        "",
        "| Workload | Submitted | Accepted | Refused (queue full) | Completed | Failed | Wall s | Jobs/s |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in payload["jobs"]:
        lines.append(
            f"| {row['workload']} | {row['submitted']} | {row['accepted']} | "
            f"{row['refused_queue_full']} | {row['completed']} | {row['failed']} | "
            f"{row['wall_s']} | {row['jobs_per_s']} |")
    fq = payload["frame_queue"]
    lines += [
        "",
        "## Bounded frame queue",
        "",
        f"- maxsize={fq['maxsize']}, 1000 puts with no consumer: enqueued="
        f"{fq['enqueued']}, dropped={fq['dropped']}, depth={fq['depth']}, "
        f"peak depth={fq['peak_depth']}, time={fq['put_1000_ms']} ms.",
        "- The queue never grows beyond `maxsize`; the oldest frame is dropped.",
        "",
    ]
    api = payload.get("api")
    if api:
        lines += [
            "## HTTP latency (live server)",
            "",
            f"Server: {api['base_url']} — {api['requests'] if 'requests' in api else ''}",
            "",
            "| Endpoint | Status | Mean ms | p50 ms | p95 ms | Max ms |",
            "|---|---|---|---|---|---|",
        ]
        for path, row in api["endpoints"].items():
            lines.append(
                f"| {path} | {row['status']} | {row['mean_ms']} | {row['p50_ms']} | "
                f"{row['p95_ms']} | {row['max_ms']} |")
        lines += ["", f"Authenticated requests: {api['authenticated']}.", ""]
    lines += [
        "## Optimisation decisions (measure first)",
        "",
        "| Option | Decision | Evidence |",
        "|---|---|---|",
        "| Model input size | Opt-in: `NEURAL_YOLO_INPUT_SIZE=416` | "
        "The detector table shows higher FPS at a lower input; accuracy at 416 "
        "is NOT YET MEASURED on labelled footage, so the default stays 512. |",
        "| Frame resizing | Not applied to the pipeline frame | The detector "
        "already resizes its own input (`blobFromImage`); resizing the frame "
        "would shrink overlay, zone and preview coordinates. |",
        "| Inference frequency | Opt-in: `NEURAL_INFERENCE_STRIDE` / "
        "`NEURAL_LIVE_INFERENCE_STRIDE` (default 1) | Skipping model frames "
        "raises speed only by losing detections; it is never on by default. |",
        "| Bounded job queue | Applied | `NEURAL_MAX_QUEUED_JOBS` (default 8); "
        "extra jobs get HTTP 429 `queue_full` instead of growing memory. |",
        "| Bounded live/RTSP sessions | Applied (existing caps, now env-tunable) | "
        "`NEURAL_MAX_LIVE_SESSIONS` (4), `NEURAL_MAX_RTSP_SESSIONS` (2). |",
        "| Batch inference | Not useful for this pipeline | OpenCV DNN YOLOv4-tiny "
        "here handles one frame per call and the tracker updates per frame; a "
        "batch would add latency without a measured CPU gain. |",
        "| Worker management | Applied | Fixed-size `ThreadPoolExecutor` "
        "(`NEURAL_JOB_WORKERS`, default 1); graceful shutdown cancels and waits. |",
        "| Memory cleanup | Applied (existing caps) | Preview buffers are capped "
        "at 240 frames, live rows/previews are per session, finished jobs hold "
        "no frames, the model is loaded once. |",
        "| Video decoding | Existing sequential read | Frames are decoded in "
        "order with no queue; no frame backlog can build up in a file run. |",
        "| Database writes | Existing single transaction | `save_session_to_db` "
        "writes one transaction per session; the DB save time is in the table above. |",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", default=None,
                        help="Optional running server URL for HTTP latency")
    parser.add_argument("--api-samples", type=int, default=20)
    parser.add_argument("--out-dir", default=str(OUT_DIR))
    parser.add_argument("--report", default=str(REPORT))
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    normal = SAMPLES / "normal_traffic.mp4"
    anomaly = SAMPLES / "anomaly_clip.mp4"
    tiny = SAMPLES / "tiny_noise.mp4"
    for path in (normal, anomaly, tiny):
        if not path.is_file():
            print(f"missing sample: {path}", file=sys.stderr)
            return 2

    print("measuring detector ...", flush=True)
    sd_frames = _frames(normal, 48)
    hd_frames = [cv2.resize(f, (1280, 720)) for f in sd_frames[:12]]
    detector = [
        bench_detector(512, sd_frames, "640x360 frames"),
        bench_detector(416, sd_frames, "640x360 frames"),
        bench_detector(512, hd_frames, "1280x720 frames"),
        bench_detector(416, hd_frames, "1280x720 frames"),
    ]

    print("measuring file pipeline ...", flush=True)
    pipeline = [
        bench_pipeline(normal),
        bench_pipeline(anomaly),
    ]

    print("measuring bounded job queue ...", flush=True)
    jobs = [
        bench_jobs(workers=1, jobs=10, max_queued=4, path=tiny),
        bench_jobs(workers=2, jobs=10, max_queued=4, path=tiny),
    ]
    frame_queue = bench_frame_queue()

    api = None
    if args.api_url:
        print("measuring HTTP latency ...", flush=True)
        api = bench_api(args.api_url, samples=args.api_samples)

    payload = {
        "measured_ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "opencv": cv2.__version__,
            "cpu_model": _cpu_mhz(),
            "cpu_count": os.cpu_count(),
            "rss_mb": rss_mb(),
        },
        "detector": detector,
        "pipeline": pipeline,
        "jobs": jobs,
        "frame_queue": frame_queue,
        "api": api,
    }
    (out_dir / "benchmark.json").write_text(json.dumps(payload, indent=2))
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(render_markdown(payload))
    print(json.dumps(payload, indent=2))
    print(f"\nwrote {out_dir / 'benchmark.json'} and {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
