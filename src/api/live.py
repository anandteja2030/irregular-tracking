"""Live camera tracking sessions.

The browser captures frames from ``getUserMedia`` and posts each one here. A
live session owns its own ``TrackingPipeline`` instance, so a webcam frame goes
through exactly the same detector -> tracker -> calibrator -> rules/Isolation
Forest/scene fusion path as a file or CLI run. Nothing is simulated: every
number in a frame response is read off the real pipeline output for that frame.

On ``stop`` the accumulated observations, track summaries, scene calibration
and retained annotated previews are assembled into an ordinary
`SessionResult` and persisted, so a live capture becomes a normal session that
every existing dashboard surface (overview, tracks, anomalies, scene,
evaluation, media, report) can read.

State is process-local, like the job registry: an API restart drops live
sessions, and a stopped capture survives because it is written to SQLite.
"""
from __future__ import annotations

import secrets
import threading
import time
from datetime import datetime, timezone

import cv2
import numpy as np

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
from src.observability.performance import performance
from src.pipeline import TrackingPipeline

# Stage 13: hard caps keep every camera from starting unbounded work.
MAX_LIVE_SESSIONS = int(api_settings.max_live_sessions)
MAX_LIVE_FRAMES = 18_000          # ~25 min at the default 12 fps
MAX_IDLE_S = 180.0                # an abandoned stream frees its slot
MAX_FRAME_BYTES = 4 * 1024 * 1024
DEFAULT_FPS = 12.0
MIN_FPS, MAX_FPS = 1.0, 60.0
FPS_SMOOTHING = 0.8

LIVE = "live"
STOPPING = "stopping"
STOPPED = "stopped"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _session_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return f"live_{stamp}_{secrets.token_hex(3)}"


class LiveError(Exception):
    """Base class for live-session problems the routes translate to HTTP."""


class LiveNotFound(LiveError):
    def __init__(self, live_id: str):
        super().__init__(f"unknown live session {live_id!r}")
        self.live_id = live_id


class LiveStateError(LiveError):
    def __init__(self, state: str, message: str):
        super().__init__(message)
        self.state = state


class LiveLimitError(LiveError):
    pass


class LiveFrameError(LiveError):
    pass


class LivePersistError(LiveError):
    pass


def decode_frame(data: bytes) -> np.ndarray:
    """Decode one JPEG/PNG frame; reject anything OpenCV cannot read."""
    if not data:
        raise LiveFrameError("The frame body is empty.")
    if len(data) > MAX_FRAME_BYTES:
        raise LiveFrameError(
            f"A frame may be at most {MAX_FRAME_BYTES // (1024 * 1024)} MiB.")
    try:
        buffer = np.frombuffer(data, dtype=np.uint8)
        bgr = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    except (cv2.error, ValueError) as exc:
        raise LiveFrameError(f"The frame could not be decoded: {exc}") from exc
    if bgr is None or bgr.size == 0:
        raise LiveFrameError("The frame could not be decoded as an image.")
    return bgr


def _track_payload(entry: dict) -> dict:
    cx, cy = entry["centroid"]
    width, height = entry["bbox_wh"]
    return {
        "track_id": int(entry["track_id"]),
        "box": [round(cx - width / 2, 1), round(cy - height / 2, 1),
                round(width, 1), round(height, 1)],
        "centroid": [round(cx, 1), round(cy, 1)],
        "color": entry.get("color"),
        "shape": entry.get("shape"),
        # Real detector class ("person", "car", "laptop", ...) when the COCO
        # detector is running; None for a colour/motion-only candidate.
        "class_name": entry.get("class_name"),
        "confidence": entry.get("confidence"),
        "level": entry["level"],
        # Stage 7: a camera whose calibration is insufficient caps the level;
        # the payload says so instead of presenting a weaker conclusion as if
        # it were the full result.
        "calibration_limited": bool(entry.get("calibration_limited", False)),
        "calibration_status": entry.get("calibration_status"),
        "calibration_version": entry.get("calibration_version"),
        "scores": {
            "fused": round(float(entry["fused_score"]), 3),
            "rule": round(float(entry["rule_score"]), 3),
            "ml": round(float(entry["ml_score"]), 3),
            "scene": round(float(entry["scene_score"]), 3),
        },
        # Track maturity: the engine's own confirmation (consecutive matched
        # frames >= tracking.min_hits) and how many frames this identity has
        # actually been observed in. The browser uses these to separate steady
        # objects from one-frame candidates instead of guessing from geometry.
        "confirmed": bool(entry.get("confirmed", False)),
        "misses": int(entry.get("misses", 0)),
        "frames_seen": len(entry.get("trajectory", [])),
        "speed_px_s": entry.get("speed_px_s"),
        "direction_deg": entry.get("direction_deg"),
        "zone": entry.get("in_zone"),
        "why": entry.get("why", ""),
        "rules": [r.get("rule") for r in entry.get("rules", [])],
        "evidence": entry.get("rules", []),
        # Recent measured centroids so the browser can draw a real trail even
        # for a track that started before the first response was painted.
        "trail": [[round(float(x), 1), round(float(y), 1)]
                  for _frame, x, y in list(entry.get("trajectory", []))[-48:]],
    }


class LiveSession:
    """One in-progress webcam capture with its own pipeline and buffers."""

    def __init__(self, live_id: str, session_id: str,
                 scene_profile_id: str | None = None,
                 scene_gate: dict | None = None):
        self.live_id = live_id
        self.session_id = session_id
        self.created_ts = _now_iso()
        self.started_ts: str | None = None
        self.ended_ts: str | None = None
        self.created_mono = time.monotonic()
        self.last_seen = self.created_mono
        self.state = LIVE
        self.lock = threading.RLock()
        # A webcam sees arbitrary, often unsaturated objects, so live sessions
        # run the pretrained COCO detector: every recognised object is tracked
        # by name, including objects that never move (a chair, a cup, a
        # monitor). Motion augmentation stays on as the fallback candidate
        # source for the first frames before the detector reports, and when the
        # model files are unavailable. The rest of the pipeline (tracker,
        # calibration, fusion, explanations) is the same engine a file run uses.
        self.pipeline = TrackingPipeline(session=session_id, motion_augment=True,
                                         use_object_detector=True,
                                         report_candidates=True,
                                         tracking_min_hits=2,
                                         render_every=PREVIEW_STRIDE,
                                         conclusion_gate=scene_gate,
                                         inference_stride=int(
                                             api_settings.inference_stride_live))
        # Stage 7 binding: a live capture can run under one camera profile, so
        # a camera that is not calibrated cannot produce strong conclusions.
        self.scene_profile_id = scene_profile_id
        self.scene_gate = scene_gate
        self.rows: list[dict] = []
        self.previews: list[PreviewFrame] = []
        self.frame_idx = 0
        self.width = 0
        self.height = 0
        self.fps = DEFAULT_FPS
        self.levels = {"Normal": 0, "Suspicious": 0, "Irregular": 0}
        self._last_frame_mono: float | None = None
        # Stage 8.2 transport accounting. Nothing is silently discarded: a
        # sequence gap is counted as dropped, and a late frame is processed
        # and counted as out of order rather than thrown away.
        self.received_frames = 0
        self.dropped_frames = 0
        self.out_of_order = 0
        self.expected_seq = 0
        self.latencies: list[float] = []
        self.max_latency_ms: float | None = None
        self.seq_gaps: list[dict] = []
        self.processing_total_ms = 0.0
        self.input_latency_total_ms = 0.0
        self.input_latency_count = 0

    # ------------------------------------------------------------- ingest
    def ingest(self, data: bytes, *, frame_seq: int | None = None,
               captured_ts_ms: float | None = None) -> dict:
        bgr = decode_frame(data)
        with self.lock:
            if self.state != LIVE:
                raise LiveStateError(self.state,
                                     "This live session is no longer accepting frames.")
            if self.frame_idx >= MAX_LIVE_FRAMES:
                raise LiveLimitError(
                    f"A live capture is capped at {MAX_LIVE_FRAMES} frames; "
                    "stop and analyse this one, then start a new capture.")

            now = time.monotonic()
            self.received_frames += 1
            # Frame sequencing: a gap means the browser or the network lost
            # frames. It is reported, never hidden.
            if frame_seq is None:
                seq = self.expected_seq
            else:
                seq = int(frame_seq)
                if seq > self.expected_seq:
                    self.dropped_frames += seq - self.expected_seq
                    self.seq_gaps.append({"expected": self.expected_seq,
                                          "received": seq,
                                          "missing": seq - self.expected_seq})
                    self.seq_gaps = self.seq_gaps[-20:]
                elif seq < self.expected_seq:
                    self.out_of_order += 1
                self.expected_seq = max(self.expected_seq, seq + 1)
            latency_ms = None
            if captured_ts_ms is not None:
                try:
                    # Client capture time is epoch milliseconds, so compare it
                    # with the wall clock, never with the monotonic clock.
                    measured = time.time() * 1000.0 - float(captured_ts_ms)
                except (TypeError, ValueError):
                    measured = None
                # Reject impossible clocks (skew between client and server) so
                # no invented latency is ever reported.
                if measured is not None and -1000.0 <= measured <= 120_000.0:
                    latency_ms = max(0.0, measured)
                    self.latencies.append(latency_ms)
                    self.latencies = self.latencies[-240:]
                    self.max_latency_ms = max(self.max_latency_ms or 0.0,
                                              latency_ms)
            if self._last_frame_mono is not None and self.frame_idx > 0:
                delta = now - self._last_frame_mono
                if delta > 0:
                    measured = min(MAX_FPS, max(MIN_FPS, 1.0 / delta))
                    self.fps = round(FPS_SMOOTHING * self.fps
                                     + (1.0 - FPS_SMOOTHING) * measured, 3)
            self._last_frame_mono = now
            if self.started_ts is None:
                self.started_ts = _now_iso()

            height, width = bgr.shape[:2]
            self.width, self.height = width, height
            # The monotonic arrival time is the real interval between captured
            # frames, so movement speed does not assume a fixed frame step.
            processing_started = time.monotonic()
            result = self.pipeline.process_frame(
                bgr, self.frame_idx, self.fps,
                ts_s=now - self.created_mono)
            processing_ms = (time.monotonic() - processing_started) * 1000.0
            self.processing_total_ms += processing_ms
            self.input_latency_total_ms += float(latency_ms or 0.0)
            self.input_latency_count += 1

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

            # Only objects actually measured in this frame are drawn and
            # listed; a coasting prediction from the Kalman filter is not a
            # visible object and would read as a phantom box on the stage.
            tracks = [_track_payload(entry) for entry in result.entries
                      if entry.get("misses", 0) == 0]
            confirmed = sum(1 for track in tracks if track["confirmed"])
            payload = {
                "live_id": self.live_id,
                "session_id": self.session_id,
                "frame_idx": self.frame_idx,
                "ts_s": round(self.frame_idx / max(self.fps, 1e-6), 2),
                "fps": self.fps,
                "width": width,
                "height": height,
                "calibrated": bool(result.calibrated),
                "detections": int(result.n_detections),
                "tracks": tracks,
                "counts": {
                    "objects_now": len(tracks),
                    "confirmed_now": confirmed,
                    "candidates_now": len(tracks) - confirmed,
                    "tracks_seen": len(self.pipeline.tracker.all_time_tracks()),
                    "observations": len(self.rows),
                    "frames": self.frame_idx + 1,
                    "levels": dict(self.levels),
                },
                "elapsed_s": round(now - self.created_mono, 2),
                "transport": self._transport_payload(seq, latency_ms,
                                                    processing_ms),
            }
            self.frame_idx += 1
            self.last_seen = time.monotonic()
            return payload

    def _transport_payload(self, seq: int, latency_ms: float | None,
                           processing_ms: float) -> dict:
        """Measured delivery state for this frame; missing values stay null."""
        frame_interval_ms = 1000.0 / max(self.fps, 1e-6)
        backlog = (max(0, round(latency_ms / frame_interval_ms))
                   if latency_ms is not None else None)
        average = (round(sum(self.latencies) / len(self.latencies), 1)
                   if self.latencies else None)
        return {
            "frame_seq": seq,
            "expected_seq": self.expected_seq,
            "next_frame_seq": self.expected_seq,
            "received": self.received_frames,
            "dropped": self.dropped_frames,
            "out_of_order": self.out_of_order,
            "latency_ms": round(latency_ms, 1) if latency_ms is not None else None,
            "avg_latency_ms": average,
            "max_latency_ms": (round(self.max_latency_ms, 1)
                               if self.max_latency_ms is not None else None),
            "processing_ms": round(processing_ms, 1),
            "backlog_frames": backlog,
            "gaps": list(self.seq_gaps[-5:]),
        }

    # -------------------------------------------------------------- stop
    def stop(self) -> dict:
        with self.lock:
            if self.state == STOPPED:
                raise LiveStateError(self.state, "This live session is already stopped.")
            if self.frame_idx == 0:
                raise LiveStateError(
                    self.state,
                    "No frames were received, so there is nothing to analyse.")
            self.state = STOPPING
            wall_s = round(time.monotonic() - self.created_mono, 2)
            summaries = self.pipeline.summarize_tracks(self.fps)
            zone_events = self.pipeline.finalize_zones(self.fps)
            movements = self.pipeline.movement_profiles()
            coverage = self.pipeline.coverage_payload(self.frame_idx)
            scene = self.pipeline.calibrator.stats()
            self.ended_ts = _now_iso()
            result = build_result_from_observations(
                session=self.session_id,
                source_label="live camera",
                source_kind="live",
                is_synthetic=False,
                started_ts=self.started_ts or self.created_ts,
                ended_ts=self.ended_ts,
                wall_s=wall_s,
                fps=self.fps,
                frame_width=self.width,
                frame_height=self.height,
                frames_processed=self.frame_idx,
                max_frames=None,
                previews=list(self.previews),
                rows=list(self.rows),
                summaries=summaries,
                scene=scene,
                zone_events=zone_events,
                evidence=list(self.pipeline.evidence),
                alerts=self.pipeline.finalize_alerts(),
                movements=movements, coverage=coverage,
                scene_profile_id=self.scene_profile_id,
                scene_gate=self.scene_gate)
            try:
                save_session_to_db(result)
            except Exception as exc:                    # noqa: BLE001
                self.state = LIVE                    # allow a retry
                raise LivePersistError(
                    f"The live capture could not be stored: {exc}") from exc

            self.state = STOPPED
            # Stage 13: record what this capture actually cost.
            frames = int(self.frame_idx)
            performance.record_run(
                kind="live", session_id=self.session_id, outcome="completed",
                frames=frames, processing_s=round(wall_s, 3),
                processing_fps=(round(frames / wall_s, 2) if wall_s > 0 else None),
                avg_processing_ms=round(
                    self.processing_total_ms / frames, 2) if frames else None,
                avg_input_latency_ms=(
                    round(self.input_latency_total_ms
                          / self.input_latency_count, 1)
                    if self.input_latency_count else None),
                e2e_latency_s=(round(sum(self.latencies) / len(self.latencies)
                                     / 1000.0, 3)
                               if self.latencies else None),
                active_tracks_peak=int(getattr(self.pipeline,
                                               "peak_active_tracks", 0)),
                inference_frames=int(getattr(self.pipeline,
                                             "inference_frames", 0)),
                dropped_frames=int(self.dropped_frames),
                cpu_percent=None, rss_peak_mb=None)
            # Rich artifacts are best effort; the SQLite rows are the record.
            try:
                artifact_store.record(result)
            except Exception:                           # noqa: BLE001
                pass
            return {
                "session_id": self.session_id,
                "live_id": self.live_id,
                "state": STOPPED,
                "frames_processed": self.frame_idx,
                "observations": len(result.obs),
                "tracks": len(result.tracks),
                "levels": result.level_counts,
                "fps": self.fps,
                "duration_s": round(self.frame_idx / max(self.fps, 1e-6), 2),
                "wall_s": wall_s,
                "previews": len(self.previews),
                "started_ts": result.started_ts,
                "ended_ts": result.ended_ts,
                "scene_profile_id": self.scene_profile_id,
                "frames_received": self.received_frames,
                "dropped_frames": self.dropped_frames,
                "out_of_order_frames": self.out_of_order,
                "avg_latency_ms": (round(sum(self.latencies) / len(self.latencies), 1)
                                   if self.latencies else None),
                "max_latency_ms": (round(self.max_latency_ms, 1)
                                   if self.max_latency_ms is not None else None),
            }

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "live_id": self.live_id,
                "session_id": self.session_id,
                "state": self.state,
                "created_ts": self.created_ts,
                "frames": self.frame_idx,
                "fps": self.fps,
                "width": self.width,
                "height": self.height,
                "observations": len(self.rows),
                "tracks_seen": len(self.pipeline.tracker.all_time_tracks()),
                "levels": dict(self.levels),
                "elapsed_s": round(time.monotonic() - self.created_mono, 2),
                "next_frame_seq": self.expected_seq,
                "scene_profile_id": self.scene_profile_id,
                "transport": {
                    "received": self.received_frames,
                    "dropped": self.dropped_frames,
                    "out_of_order": self.out_of_order,
                    "avg_latency_ms": (
                        round(sum(self.latencies) / len(self.latencies), 1)
                        if self.latencies else None),
                    "max_latency_ms": (
                        round(self.max_latency_ms, 1)
                        if self.max_latency_ms is not None else None),
                    "gaps": list(self.seq_gaps[-5:]),
                },
                "limits": {"max_frames": MAX_LIVE_FRAMES,
                           "max_frame_bytes": MAX_FRAME_BYTES,
                           "idle_timeout_s": MAX_IDLE_S},
            }


class LiveSessionManager:
    """Thread-safe registry of in-progress webcam captures."""

    def __init__(self, max_sessions: int = MAX_LIVE_SESSIONS,
                 max_idle_s: float = MAX_IDLE_S):
        self.max_sessions = max(1, int(max_sessions))
        self.max_idle_s = max(1.0, float(max_idle_s))
        self._lock = threading.RLock()
        self._sessions: dict[str, LiveSession] = {}

    # ------------------------------------------------------------ lifecycle
    def create(self, scene_profile_id: str | None = None,
               scene_gate: dict | None = None) -> dict:
        with self._lock:
            self._prune_locked()
            if len(self._sessions) >= self.max_sessions:
                raise LiveLimitError(
                    f"At most {self.max_sessions} live captures can run at once. "
                    "Stop one in another tab, or wait for an idle capture to expire.")
            session = LiveSession("live_" + secrets.token_hex(8), _session_id(),
                                  scene_profile_id=scene_profile_id,
                                  scene_gate=scene_gate)
            self._sessions[session.live_id] = session
            return session.snapshot()

    def ingest(self, live_id: str, data: bytes, *,
               frame_seq: int | None = None,
               captured_ts_ms: float | None = None) -> dict:
        return self._get(live_id).ingest(data, frame_seq=frame_seq,
                                         captured_ts_ms=captured_ts_ms)

    def stop(self, live_id: str) -> dict:
        session = self._get(live_id)
        summary = session.stop()
        with self._lock:
            self._sessions.pop(live_id, None)
        return summary

    def cancel(self, live_id: str) -> dict:
        with self._lock:
            session = self._sessions.pop(live_id, None)
        if session is None:
            raise LiveNotFound(live_id)
        with session.lock:
            session.state = "cancelled"
        return {"live_id": live_id, "state": "cancelled"}

    def snapshot(self, live_id: str) -> dict:
        return self._get(live_id).snapshot()

    def active(self) -> list[dict]:
        with self._lock:
            self._prune_locked()
            return [s.snapshot() for s in self._sessions.values()]

    def cancel_all(self) -> None:
        with self._lock:
            sessions = list(self._sessions.values())
            self._sessions.clear()
        for session in sessions:
            with session.lock:
                session.state = "cancelled"

    # -------------------------------------------------------------- helpers
    def _get(self, live_id: str) -> LiveSession:
        with self._lock:
            session = self._sessions.get(live_id)
        if session is None:
            raise LiveNotFound(live_id)
        return session

    def _prune_locked(self) -> None:
        """Drop abandoned captures so a closed tab cannot hold a slot."""
        now = time.monotonic()
        expired = [sid for sid, session in self._sessions.items()
                   if now - session.last_seen > self.max_idle_s]
        for sid in expired:
            session = self._sessions.pop(sid)
            with session.lock:
                session.state = "cancelled"


manager = LiveSessionManager()
