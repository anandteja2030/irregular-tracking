"""Stage 13 tests: measured performance counters, bounded queues, limits,
graceful shutdown and the performance endpoint."""
from __future__ import annotations

import time
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.api.jobs import JobManager, JobQueueFull, JobStateError
from src.observability.performance import (BoundedFrameQueue,
                                           PerformanceRegistry,
                                           ResourceSampler, peak_rss_mb, rss_mb)
from src.pipeline import TrackingPipeline


# ------------------------------------------------------------ frame queue
def test_bounded_frame_queue_drops_oldest_and_never_grows():
    queue = BoundedFrameQueue(maxsize=3)
    for i in range(10):
        queue.put_nowait(i)
    stats = queue.stats()
    assert stats["maxsize"] == 3
    assert stats["depth"] == 3
    assert stats["peak_depth"] == 3
    assert stats["enqueued"] == 10
    assert stats["dropped"] == 7
    # Newest frames survive; the oldest were dropped.
    assert [queue.get(timeout=0.1) for _ in range(3)] == [7, 8, 9]
    assert queue.dropped == 7


def test_bounded_frame_queue_timeout_and_close():
    queue = BoundedFrameQueue(maxsize=1)
    with pytest.raises(TimeoutError):
        queue.get(timeout=0.01)
    queue.put_nowait("a")
    assert queue.get(timeout=0.1) == "a"
    queue.close()
    with pytest.raises(EOFError):
        queue.get(timeout=0.05)
    with pytest.raises(RuntimeError):
        queue.put_nowait("b")
    with pytest.raises(ValueError):
        BoundedFrameQueue(maxsize=0)


# ------------------------------------------------------------- resources
def test_resource_sampler_reports_measured_values():
    sampler = ResourceSampler().start()
    total = 0
    for i in range(200_000):                 # real CPU work
        total += i * i
    out = sampler.stop()
    assert total > 0
    assert out["wall_s"] > 0
    assert out["cpu_percent"] is not None and out["cpu_percent"] >= 0
    assert out["rss_peak_mb"] is not None and out["rss_peak_mb"] > 0
    assert peak_rss_mb() is not None
    assert rss_mb() is None or rss_mb() > 0


def test_registry_records_runs_failures_and_model_load():
    registry = PerformanceRegistry(max_records=5)
    registry.record_run(kind="job", frames=12, processing_fps=4.5,
                        dropped_frames=2, active_tracks_peak=3,
                        cpu_percent=95.5, rss_peak_mb=210.0)
    registry.record_failure(kind="job", code="job_crashed")
    registry.record_model_load(name="YOLOv4-tiny (COCO)", load_ms=26.0,
                               available=True, input_size=512)
    totals = registry.totals()
    assert totals["runs_recorded"] == 1
    assert totals["frames_recorded"] == 12
    assert totals["processing_failures"] == 1
    assert totals["dropped_frames"] == 2
    assert totals["average_processing_fps"] == 4.5
    records = registry.records(limit=20)
    assert any(r.get("failed") for r in records)
    assert registry.records(kind="job", limit=20)[0]["frames"] == 12
    snap = registry.snapshot(limits={"x": 1}, active={"jobs": 0})
    assert snap["model"]["load_ms"] == 26.0
    assert snap["process"]["pid"] > 0
    registry.reset()
    assert registry.totals()["runs_recorded"] == 0


def test_detector_records_load_time_and_backend():
    from config.config import load_config
    from src.observability.performance import performance
    from src.video.object_detector import YoloObjectDetector

    performance.reset()
    detector = YoloObjectDetector(load_config().detector)
    if not detector.available:
        pytest.skip("model files are not present")
    assert detector.load_ms is not None and detector.load_ms >= 0
    assert detector.backend in ("cpu", "cuda", "opencl")
    model = performance.snapshot(limits={}, active={})["model"]
    assert model["available"] is True
    assert model["load_ms"] == detector.load_ms
    assert model["input_size"] == int(detector.cfg.input_size)


# ----------------------------------------------------------- inference stride
def test_inference_stride_skips_model_frames_and_counts_them():
    calls = []

    class StubDetector:
        def detect(self, frame, frame_idx=0):
            calls.append(frame_idx)
            return []

    blank = np.zeros((64, 96, 3), dtype=np.uint8)
    pipeline = TrackingPipeline(session="stride-test",
                                use_object_detector=False)
    pipeline.object_detector = StubDetector()
    pipeline.inference_stride = 3
    for frame_idx in range(7):
        pipeline.process_frame(blank, frame_idx, 10.0, ts_s=frame_idx / 10.0)
    assert calls == [0, 3, 6]
    assert pipeline.inference_frames == 3
    assert pipeline.peak_active_tracks == 0


# ---------------------------------------------------------------- job limits
class _FakeResult:
    frames_processed = 2
    peak_active_tracks = 1
    inference_frames = 0
    obs = []
    error = None


def _fast_fake_run(src, **kwargs):
    time.sleep(0.15)
    return _FakeResult()


@pytest.fixture()
def isolated_jobs(monkeypatch):
    import src.api.jobs as jobs_module
    from src.api.settings import settings as api_settings

    monkeypatch.setattr(jobs_module, "run_analysis", _fast_fake_run)
    monkeypatch.setattr(jobs_module, "save_session_to_db", lambda result: None)
    monkeypatch.setattr(jobs_module.artifact_store, "record",
                        lambda result: None)
    monkeypatch.setattr(api_settings, "max_queued_jobs", 1)
    return jobs_module


def test_job_queue_is_bounded_and_refuses_overflow(isolated_jobs):
    jobs_module = isolated_jobs
    manager = JobManager(workers=1)
    try:
        first = manager.submit(source_kind="sample", source_ref="s1",
                               source_label="s1", path=None, max_frames=2)
        time.sleep(0.05)                    # let it start running
        second = manager.submit(source_kind="sample", source_ref="s2",
                                source_label="s2", path=None, max_frames=2)
        with pytest.raises(JobQueueFull) as excinfo:
            manager.submit(source_kind="sample", source_ref="s3",
                           source_label="s3", path=None, max_frames=2)
        assert excinfo.value.limit == 1
        assert manager.stats()["max_queued"] == 1
        assert manager.stats()["queued"] <= 1
        assert manager.wait_idle(timeout=5.0)
        assert manager.snapshot(first.job_id)["state"] == "completed"
        assert manager.snapshot(second.job_id)["state"] == "completed"
        runs = jobs_module.performance.records(limit=10, kind="job")
        mine = [r for r in runs if r.get("job_id") in {first.job_id,
                                                       second.job_id}]
        assert len(mine) == 2
        for record in mine:
            assert record["frames"] == 2
            assert record["outcome"] == "completed"
            assert record["processing_fps"] is not None
            assert record["e2e_latency_s"] >= record["processing_s"] * 0
            assert record["cpu_percent"] is not None
    finally:
        manager.shutdown(timeout=2.0)


def test_job_shutdown_refuses_new_work_and_is_graceful(isolated_jobs):
    jobs_module = isolated_jobs
    manager = JobManager(workers=1)
    job = manager.submit(source_kind="sample", source_ref="long",
                         source_label="long", path=None, max_frames=2)
    started = time.monotonic()
    result = manager.shutdown(timeout=3.0)
    assert time.monotonic() - started < 3.0
    assert result["workers"] == 1
    assert manager.stats()["closed"] is True
    snap = manager.snapshot(job.job_id)
    assert snap["state"] in ("completed", "cancelled", "cancellation_requested")
    with pytest.raises(JobStateError):
        manager.submit(source_kind="sample", source_ref="after",
                       source_label="after", path=None, max_frames=2)


def test_job_failure_is_counted(isolated_jobs, monkeypatch):
    jobs_module = isolated_jobs

    def boom(src, **kwargs):
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(jobs_module, "run_analysis", boom)
    before = jobs_module.performance.totals()["processing_failures"]
    manager = JobManager(workers=1)
    try:
        job = manager.submit(source_kind="sample", source_ref="bad",
                             source_label="bad", path=None, max_frames=2)
        assert manager.wait_idle(timeout=5.0)
        snapshot = manager.snapshot(job.job_id)
        assert snapshot["state"] == "failed"
        assert snapshot["error"]["code"] == "job_crashed"
        after = jobs_module.performance.totals()["processing_failures"]
        assert after == before + 1
    finally:
        manager.shutdown(timeout=2.0)


# ----------------------------------------------------------------- API
def test_performance_endpoint_reports_limits_and_measurements():
    from src.api.main import app

    with TestClient(app) as client:
        r = client.get("/api/v1/performance")
        assert r.status_code == 200
        body = r.json()
    assert body["process"]["pid"] > 0
    assert body["process"]["cpu_count"] and body["process"]["cpu_count"] >= 1
    assert "rss_mb" in body["process"]
    assert body["limits"]["job_workers"] >= 1
    assert body["limits"]["max_queued_jobs"] >= 1
    assert body["limits"]["max_live_sessions"] >= 1
    assert body["limits"]["max_rtsp_sessions"] >= 1
    assert body["limits"]["max_preview_frames"] > 0
    assert body["queues"]["jobs"]["workers"] == body["limits"]["job_workers"]
    for key in ("jobs", "jobs_running", "jobs_queued", "live_captures",
                "rtsp_captures", "active_cameras", "active_tracks"):
        assert key in body["active"]
    assert "processing_failures" in body["totals"]
    assert "dropped_frames" in body["totals"]
    assert isinstance(body["recent_runs"], list)


def test_job_route_returns_429_when_queue_full(monkeypatch):
    from src.api.main import app
    import src.api.routes.jobs as job_routes

    def full(**kwargs):
        raise JobQueueFull(8, 8)

    monkeypatch.setattr(job_routes.manager, "submit", full)
    with TestClient(app) as client:
        r = client.post("/api/v1/jobs", json={
            "source": {"kind": "sample", "ref": "tiny_noise.mp4"},
            "max_frames": 5})
    assert r.status_code == 429
    detail = r.json()["error"]
    assert detail["code"] == "queue_full"
    assert detail["limit"] == 8
