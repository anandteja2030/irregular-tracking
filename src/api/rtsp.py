"""Optional RTSP capture sessions (server-side only).

An RTSP session runs in a background thread on the analysis host, reads frames
from one configured camera, and feeds them through exactly the same
``TrackingPipeline`` a file or webcam run uses. On stop it persists a normal
session, so every existing surface can read it.

This is optional and deployment-dependent. The API never accepts or returns a
stream URL or a password: it accepts a camera alias that the server resolves
from its own secrets. Vercel cannot ingest RTSP; a long-lived worker is
required, and this module is that worker's ingestion layer.
"""
from __future__ import annotations

import secrets
import threading
import time
from datetime import datetime, timezone

from src.api.session_store import store as artifact_store
from src.api.settings import settings as api_settings
from src.core.analysis_service import (
    MAX_PREVIEW_FRAMES,
    PREVIEW_STRIDE,
    PreviewFrame,
    build_result_from_observations,
    observation_row,
    preview_thumb,
    save_session_to_db,
)
from src.ingest.rtsp import (RtspCamera, RtspConfigError, RtspConnectionError,
                             has_rtsp_backend, load_camera, redact_url)
from src.observability.performance import performance
from src.pipeline import TrackingPipeline

# Stage 13: every capture is a thread and a decoder; the cap is env-tunable.
MAX_RTSP_SESSIONS = int(api_settings.max_rtsp_sessions)
MAX_RTSP_FRAMES = 90_000
MAX_RTSP_SECONDS = 4 * 3600
DEFAULT_FPS_HINT = 12.0
FPS_SMOOTHING = 0.8

QUEUED = "queued"
CONNECTING = "connecting"
RUNNING = "running"
STOPPING = "stopping"
COMPLETED = "completed"
FAILED = "failed"
CANCELLED = "cancelled"
ACTIVE = (QUEUED, CONNECTING, RUNNING, STOPPING)


class RtspSessionError(Exception):
    """Base class for RTSP session problems the routes translate."""


class RtspUnavailable(RtspSessionError):
    """This runtime cannot run RTSP ingestion."""


class RtspNotFound(RtspSessionError):
    def __init__(self, rtsp_id: str):
        super().__init__(f"unknown RTSP session {rtsp_id!r}")
        self.rtsp_id = rtsp_id


class RtspLimit(RtspSessionError):
    pass


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _session_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return f"rtsp_{stamp}_{secrets.token_hex(3)}"


class RtspSession:
    """One background RTSP capture with real frame and connection counters."""

    def __init__(self, *, camera_id: str, source, profile_id: str | None,
                 gate: dict | None, max_frames: int | None,
                 max_seconds: float | None, fps_hint: float | None):
        self.rtsp_id = "rtsp_" + secrets.token_hex(8)
        self.session_id = _session_id()
        self.camera_id = camera_id
        self.url_redacted = redact_url(source.url)
        self.source = source
        self.scene_profile_id = profile_id
        self.scene_gate = gate
        self.max_frames = min(int(max_frames or MAX_RTSP_FRAMES),
                              MAX_RTSP_FRAMES)
        self.max_seconds = min(float(max_seconds or MAX_RTSP_SECONDS),
                               MAX_RTSP_SECONDS)
        self.fps_hint = float(fps_hint or DEFAULT_FPS_HINT)
        self.camera = RtspCamera(source)
        self.pipeline = TrackingPipeline(
            session=self.session_id, motion_augment=True,
            use_object_detector=True, report_candidates=True,
            tracking_min_hits=2, render_every=PREVIEW_STRIDE,
            conclusion_gate=gate,
            inference_stride=int(api_settings.inference_stride_live))
        self.state = QUEUED
        self.stage = QUEUED
        self.created_ts = _now_iso()
        self.started_ts: str | None = None
        self.ended_ts: str | None = None
        self.created_mono = time.monotonic()
        self.frame_idx = 0
        self.width = 0
        self.height = 0
        self.fps = self.fps_hint
        self.rows: list[dict] = []
        self.previews: list[PreviewFrame] = []
        self.levels = {"Normal": 0, "Suspicious": 0, "Irregular": 0}
        self.error: dict | None = None
        self.lock = threading.RLock()
        self._stop = threading.Event()
        self._cancel = False
        self._thread: threading.Thread | None = None
        self._last_frame_mono: float | None = None
        self.latencies: list[float] = []
        self.max_latency_ms: float | None = None

    # ------------------------------------------------------------- lifecycle
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run,
                                        name=f"rtsp-{self.camera_id}",
                                        daemon=True)
        self._thread.start()

    def _run(self) -> None:
        with self.lock:
            self.state = CONNECTING
            self.stage = "connecting"
        started = time.monotonic()
        self.started_ts = _now_iso()
        try:
            self.camera.open()
        except RtspConnectionError as exc:
            self._fail("rtsp_connect_failed", str(exc))
            return
        with self.lock:
            self.state = RUNNING
            self.stage = "streaming"
        try:
            while (not self._stop.is_set()
                   and self.frame_idx < self.max_frames
                   and time.monotonic() - started < self.max_seconds):
                bgr, read_latency_ms = self.camera.read()
                if bgr is None:
                    if self.camera.reconnect_budget_exhausted:
                        self._fail("rtsp_stream_lost",
                                   self.camera.last_error
                                   or "The stream could not be reconnected.")
                        return
                    continue
                now = time.monotonic()
                if self._last_frame_mono is not None:
                    delta = now - self._last_frame_mono
                    if delta > 0:
                        measured = min(60.0, max(0.5, 1.0 / delta))
                        self.fps = round(FPS_SMOOTHING * self.fps
                                         + (1 - FPS_SMOOTHING) * measured, 3)
                self._last_frame_mono = now
                if read_latency_ms:
                    self.latencies.append(read_latency_ms)
                    self.latencies = self.latencies[-240:]
                    self.max_latency_ms = max(self.max_latency_ms or 0.0,
                                              read_latency_ms)
                height, width = bgr.shape[:2]
                self.width, self.height = width, height
                result = self.pipeline.process_frame(
                    bgr, self.frame_idx, self.fps,
                    ts_s=now - self.created_mono)
                for entry in result.entries:
                    self.rows.append(observation_row(entry, self.fps))
                    level = entry["level"]
                    self.levels[level] = self.levels.get(level, 0) + 1
                if (self.frame_idx % PREVIEW_STRIDE == 0
                        and len(self.previews) < MAX_PREVIEW_FRAMES):
                    self.previews.append(PreviewFrame(
                        frame_idx=self.frame_idx,
                        ts_s=round(self.frame_idx / max(self.fps, 1e-6), 2),
                        annotated=preview_thumb(result.annotated_bgr),
                        original=preview_thumb(bgr)))
                with self.lock:
                    self.frame_idx += 1
            self._finish()
        except Exception as exc:                           # noqa: BLE001
            self._fail("rtsp_capture_failed", str(exc))
        finally:
            self.camera.close()

    def _fail(self, code: str, message: str) -> None:
        with self.lock:
            self.error = {"code": code, "message": message}
            self.state = FAILED
            self.stage = FAILED
            self.ended_ts = _now_iso()
            frames = int(self.frame_idx)
        performance.record_failure(kind="rtsp", code=code)
        performance.record_run(
            kind="rtsp", session_id=self.session_id, camera_id=self.camera_id,
            outcome="failed", frames=frames,
            wall_s=round(time.monotonic() - self.created_mono, 3),
            active_tracks_peak=int(getattr(self.pipeline,
                                           "peak_active_tracks", 0)),
            dropped_frames=0)

    def _finish(self) -> None:
        wall_s = round(time.monotonic() - self.created_mono, 2)
        summaries = self.pipeline.summarize_tracks(self.fps)
        zone_events = self.pipeline.finalize_zones(self.fps)
        movements = self.pipeline.movement_profiles()
        coverage = self.pipeline.coverage_payload(self.frame_idx)
        scene = self.pipeline.calibrator.stats()
        self.ended_ts = _now_iso()
        if self._cancel:
            with self.lock:
                self.state = CANCELLED
                self.stage = CANCELLED
            return
        if self.frame_idx == 0:
            self._fail("no_frames", "No frame could be read from the stream.")
            return
        result = build_result_from_observations(
            session=self.session_id, source_label=f"rtsp: {self.camera_id}",
            source_kind="rtsp", is_synthetic=False,
            started_ts=self.started_ts or self.created_ts,
            ended_ts=self.ended_ts, wall_s=wall_s, fps=self.fps,
            frame_width=self.width, frame_height=self.height,
            frames_processed=self.frame_idx, max_frames=self.max_frames,
            previews=list(self.previews), rows=list(self.rows),
            summaries=summaries, scene=scene, zone_events=zone_events,
            evidence=list(self.pipeline.evidence),
            alerts=self.pipeline.finalize_alerts(), movements=movements,
            coverage=coverage, scene_profile_id=self.scene_profile_id,
            scene_gate=self.scene_gate)
        try:
            save_session_to_db(result)
        except Exception as exc:                           # noqa: BLE001
            self._fail("rtsp_persist_failed",
                       f"The capture could not be stored: {exc}")
            return
        try:
            artifact_store.record(result)
        except Exception:                                  # noqa: BLE001
            pass
        with self.lock:
            self.state = COMPLETED
            self.stage = COMPLETED
            self.ended_ts = result.ended_ts
            frames = int(self.frame_idx)
        processing_fps = (frames / wall_s) if wall_s > 0 else None
        performance.record_run(
            kind="rtsp", session_id=self.session_id, camera_id=self.camera_id,
            outcome="completed", frames=frames, processing_s=round(wall_s, 3),
            processing_fps=(round(processing_fps, 2)
                            if processing_fps is not None else None),
            avg_read_latency_ms=(round(sum(self.latencies) / len(self.latencies), 1)
                                 if self.latencies else None),
            max_read_latency_ms=(round(self.max_latency_ms, 1)
                                 if self.max_latency_ms is not None else None),
            active_tracks_peak=int(getattr(self.pipeline,
                                           "peak_active_tracks", 0)),
            inference_frames=int(getattr(self.pipeline,
                                         "inference_frames", 0)),
            dropped_frames=0, cpu_percent=None, rss_peak_mb=None)

    # --------------------------------------------------------------- control
    def stop(self, timeout: float = 20.0) -> dict:
        """Stop reading, persist what was measured, and return the snapshot."""
        with self.lock:
            if self.state in (COMPLETED, FAILED, CANCELLED):
                return self.snapshot()
            self.state = STOPPING
            self.stage = "stopping"
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
        with self.lock:
            return self.snapshot()

    def cancel(self, timeout: float = 20.0) -> dict:
        with self.lock:
            if self.state in (COMPLETED, FAILED, CANCELLED):
                raise RtspSessionError("This capture already finished.")
            self._cancel = True
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
        return self.snapshot()

    # --------------------------------------------------------------- queries
    def snapshot(self) -> dict:
        with self.lock:
            health = self.camera.health()
            elapsed = round(time.monotonic() - self.created_mono, 2)
            return {
                "rtsp_id": self.rtsp_id,
                "session_id": self.session_id,
                "camera_id": self.camera_id,
                "url": self.url_redacted,
                "state": self.state,
                "stage": self.stage,
                "created_ts": self.created_ts,
                "started_ts": self.started_ts,
                "ended_ts": self.ended_ts,
                "frames": self.frame_idx,
                "fps": self.fps,
                "width": self.width,
                "height": self.height,
                "observations": len(self.rows),
                "tracks_seen": len(self.pipeline.tracker.all_time_tracks()),
                "levels": dict(self.levels),
                "elapsed_s": elapsed,
                "profile_id": self.scene_profile_id,
                "gate": self.scene_gate,
                "stream_health": health,
                "read_latency_ms": (round(sum(self.latencies)
                                          / len(self.latencies), 1)
                                    if self.latencies else None),
                "max_read_latency_ms": (round(self.max_latency_ms, 1)
                                        if self.max_latency_ms is not None
                                        else None),
                "error": self.error,
                "limits": {"max_frames": self.max_frames,
                           "max_seconds": self.max_seconds},
                "persistence_note": ("Frames are persisted as a normal "
                                     "session when the capture stops."),
            }


class RtspManager:
    """Thread-safe registry of optional RTSP captures."""

    def __init__(self, max_sessions: int = MAX_RTSP_SESSIONS):
        self.max_sessions = max(1, int(max_sessions))
        self._lock = threading.RLock()
        self._sessions: dict[str, RtspSession] = {}

    def create(self, *, camera_id: str, profile_id: str | None,
               gate: dict | None, max_frames: int | None,
               max_seconds: float | None,
               fps_hint: float | None = None) -> dict:
        if not has_rtsp_backend():
            raise RtspUnavailable(
                "This server's OpenCV build has no FFmpeg/GStreamer video "
                "backend, so RTSP cannot be read here. Run the analysis "
                "worker on a host whose OpenCV supports RTSP.")
        source = load_camera(camera_id)
        with self._lock:
            if len(self._sessions) >= self.max_sessions:
                raise RtspLimit(
                    f"At most {self.max_sessions} RTSP captures can run at "
                    "once. Stop one before starting another.")
            session = RtspSession(camera_id=camera_id, source=source,
                                  profile_id=profile_id, gate=gate,
                                  max_frames=max_frames,
                                  max_seconds=max_seconds,
                                  fps_hint=fps_hint)
            self._sessions[session.rtsp_id] = session
        session.start()
        return session.snapshot()

    def get(self, rtsp_id: str) -> RtspSession:
        with self._lock:
            session = self._sessions.get(rtsp_id)
        if session is None:
            raise RtspNotFound(rtsp_id)
        return session

    def snapshot(self, rtsp_id: str) -> dict:
        return self.get(rtsp_id).snapshot()

    def stop(self, rtsp_id: str) -> dict:
        snapshot = self.get(rtsp_id).stop()
        with self._lock:
            self._sessions.pop(rtsp_id, None)
        return snapshot

    def cancel(self, rtsp_id: str) -> dict:
        snapshot = self.get(rtsp_id).cancel()
        with self._lock:
            self._sessions.pop(rtsp_id, None)
        return snapshot

    def list(self) -> list[dict]:
        with self._lock:
            sessions = list(self._sessions.values())
        return [session.snapshot() for session in sessions]

    def cancel_all(self, timeout: float = 4.0) -> None:
        """Stop every capture; each camera is released in the thread's finally."""
        with self._lock:
            sessions = list(self._sessions.values())
            self._sessions.clear()
        for session in sessions:
            try:
                session.cancel(timeout=timeout)
            except RtspSessionError:
                continue


manager = RtspManager()
