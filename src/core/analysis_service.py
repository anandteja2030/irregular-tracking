"""Analysis service shared by the API, console and CLI.

Runs the existing TrackingPipeline over a video source once, with real
progress reporting, and packages everything a consumer needs:

  * annotated + original preview frames (downscaled, strided) with frame ids
  * a flat per-observation DataFrame including structured evidence
    (triggered rules with severity/description, Isolation-Forest note,
    scene-relative note, zone dwell)
  * per-track summaries and trajectory point maps
  * scene calibration stats and processing telemetry

Nothing here is fabricated: every row comes from a real pipeline entry, and
`save_session_to_db` keeps each session's rows isolated from history.

This module is deliberately framework-neutral: it used to live in
`src/ui/session.py`, which now re-exports it for backward compatibility.
"""
from __future__ import annotations

import dataclasses
import json
import math
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import cv2
import numpy as np
import pandas as pd

from config.config import SAMPLES_DIR, load_config
from src.analysis.logger import (
    CALIBRATION_SNAPSHOT_VERSION,
    ResultLogger,
)
from src.analysis.verdicts import track_verdict
from src.pipeline import FrameResult, TrackingPipeline
from src.video.video_input import VideoSource

# Preview frames are every PREVIEW_STRIDE-th frame, downscaled to this width
# so a full session (annotated + original) stays comfortably in memory.
PREVIEW_MAX_W = 640
PREVIEW_STRIDE = 6
MAX_PREVIEW_FRAMES = 240
UPLOAD_MAX_AGE_S = 24 * 3600

# Flat per-observation schema shared by tables, CSV export and the DB row
# mapper. `rules_json` holds the structured rule evidence for one row.
OBS_COLS = ["frame", "ts_s", "track_id", "color", "shape", "class_name", "level",
            "fused_score", "rule_score", "ml_score", "scene_score",
            "speed_px_s", "direction_deg", "cx", "cy", "zone",
            "zone_dwell_s", "rules_json", "ml_note", "scene_note", "why",
            "alert_id", "class_confidence", "class_uncertain",
            "track_state", "reid_count", "box_w", "box_h"]

TRACK_COLS = ["track_id", "color", "shape", "class_name",
              "first_frame", "last_frame",
              "duration_s", "n_obs", "mean_speed_px_s", "max_speed_px_s",
              "path_length_px", "straightness", "start_x", "start_y",
              "end_x", "end_y", "directions", "n_events", "worst_level"]


class AnalysisCancelled(Exception):
    """A caller-supplied `should_stop` hook requested cancellation mid-run.

    Raised by `run_analysis` only when the optional hook is provided; the CLI
    and every other caller leave it unset, so their behaviour is unchanged.
    """

    def __init__(self, session: str):
        super().__init__(f"analysis cancelled for session {session}")
        self.session = session


@dataclass
class PreviewFrame:
    frame_idx: int
    ts_s: float
    annotated: np.ndarray
    original: np.ndarray


@dataclass
class SessionResult:
    """Everything one analysis run produced (all values are measured)."""
    session: str
    source_label: str                 # display name, e.g. "sample: x.mp4"
    source_path: str
    source_kind: str                  # "sample" | "upload" | "file"
    is_synthetic: bool
    started_ts: str
    ended_ts: str
    wall_s: float
    fps: float
    frame_width: int
    frame_height: int
    frames_available: int | None      # container metadata (None if unknown)
    frames_processed: int
    max_frames: int | None
    previews: list[PreviewFrame] = field(default_factory=list)
    obs: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=OBS_COLS))
    tracks: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=TRACK_COLS))
    track_points: dict = field(default_factory=dict)   # track_id -> [(f, x, y)]
    scene: object = None                            # SceneStats
    summaries: list = field(default_factory=list)    # pipeline track summaries
    zone_events: list = field(default_factory=list)  # zone lifecycle events
    evidence: list = field(default_factory=list)     # structured evidence rows
    alerts: list = field(default_factory=list)       # grouped alert episodes
    movements: list = field(default_factory=list)    # Stage 4 movement profiles
    coverage: dict = field(default_factory=dict)      # Stage 6 detection coverage
    # Stage 7: the camera scene profile this run was bound to, and the real
    # calibration gate that decided whether strong conclusions were allowed.
    scene_profile_id: str | None = None
    scene_gate: dict | None = None
    # Stage 13 measured pipeline counters (0 when not reported by a source).
    peak_active_tracks: int = 0
    inference_frames: int = 0
    error: str | None = None

    @property
    def events(self) -> pd.DataFrame:
        """Non-Normal observations (the anomaly event list)."""
        if self.obs.empty:
            return self.obs
        return self.obs[self.obs["level"] != "Normal"].reset_index(drop=True)

    @property
    def level_counts(self) -> dict:
        if self.obs.empty:
            return {"Normal": 0, "Suspicious": 0, "Irregular": 0}
        counts = self.obs["level"].value_counts().to_dict()
        return {k: int(counts.get(k, 0)) for k in ("Normal", "Suspicious", "Irregular")}

    @property
    def duration_s(self) -> float:
        return self.frames_processed / max(self.fps, 1e-6)

    @property
    def proc_fps(self) -> float:
        return self.frames_processed / max(self.wall_s, 1e-6)


# --------------------------------------------------------------------- files
def upload_path(output_dir: Path, name: str) -> Path:
    """Sanitized destination for an uploaded video (browser-controlled name)."""
    safe = Path(name).name
    safe = "".join(c for c in safe if c.isalnum() or c in "._-")
    return output_dir / (f"upload_{safe}" if safe else "upload_video.mp4")


def cleanup_stale_uploads(output_dir: Path) -> int:
    removed, now = 0, time.time()
    try:
        candidates = list(output_dir.glob("upload_*"))
    except OSError:
        return 0
    for p in candidates:
        try:
            if now - p.stat().st_mtime > UPLOAD_MAX_AGE_S:
                p.unlink()
                removed += 1
        except OSError:
            continue
    return removed


def is_synthetic_source(path: Path | str) -> bool:
    """Bundled sample videos are synthetic - disclosed wherever shown.

    Webcam indexes are integers and are never synthetic.
    """
    try:
        return Path(path).resolve().parent == Path(SAMPLES_DIR).resolve()
    except (OSError, TypeError, ValueError):
        return False


def friendly_open_error(src_name: str, exc: Exception) -> str:
    return (f"Could not open **{src_name}** - {exc}. Supported formats: "
            "mp4 / avi / mov / mkv (anything OpenCV can decode). Pick another "
            "file or regenerate the samples with "
            "`python scripts/generate_samples.py`.")


# ------------------------------------------------------------------- analysis
def _thumb(bgr: np.ndarray) -> np.ndarray:
    h, w = bgr.shape[:2]
    if w <= PREVIEW_MAX_W:
        return bgr
    return cv2.resize(bgr, (PREVIEW_MAX_W, max(1, round(h * PREVIEW_MAX_W / w))),
                      interpolation=cv2.INTER_AREA)


def preview_thumb(bgr: np.ndarray) -> np.ndarray:
    """Public alias for the downscale used by retained preview frames."""
    return _thumb(bgr)


def observation_row(entry: dict, fps: float) -> dict:
    """Map one pipeline entry onto the flat OBS_COLS row contract.

    Shared by the file/CLI loop and the live-camera path so both persist
    byte-identical observation rows for the same pipeline output.
    """
    frame_idx = int(entry["frame_idx"])
    return {
        "frame": frame_idx,
        "ts_s": round(frame_idx / max(fps, 1e-6), 2),
        "track_id": entry["track_id"],
        "color": entry.get("color"),
        "shape": entry.get("shape"),
        "class_name": entry.get("class_name"),
        "level": entry["level"],
        "fused_score": entry["fused_score"],
        "rule_score": entry["rule_score"],
        "ml_score": entry["ml_score"],
        "scene_score": entry["scene_score"],
        "speed_px_s": entry["speed_px_s"],
        "direction_deg": entry["direction_deg"],
        "cx": round(entry["centroid"][0], 1),
        "cy": round(entry["centroid"][1], 1),
        "zone": entry.get("in_zone"),
        "zone_dwell_s": entry.get("zone_dwell_s", 0.0),
        "rules_json": json.dumps(entry.get("rules", [])),
        "ml_note": entry.get("ml_note", ""),
        "scene_note": entry.get("scene_note", ""),
        "why": entry.get("why", ""),
        "alert_id": entry.get("alert_id"),
        "class_confidence": entry.get("class_confidence"),
        "class_uncertain": bool(entry.get("class_uncertain", False)),
        "track_state": entry.get("track_state"),
        "reid_count": int(entry.get("reid_count") or 0),
        # Box size is persisted so a reviewed event keeps its real bounding
        # box after restart; the centroid is already stored as cx/cy.
        "box_w": _finite((entry.get("bbox_wh") or (None, None))[0]),
        "box_h": _finite((entry.get("bbox_wh") or (None, None))[1]),
    }


def source_has_real_objects(src: str, probe_frames: int = 12) -> bool:
    """Does this source contain objects the pretrained detector recognises?

    The engine has two candidate sources: the pretrained COCO detector for
    real footage, and the original colour/contour engine that the bundled
    synthetic samples are generated for. The source path cannot tell them
    apart (an upload can contain either), so the first frames are probed with
    the real detector: a synthetic clip of coloured shapes yields no car,
    truck or person, while camera footage yields them immediately.
    """
    from src.video.object_detector import get_object_detector

    detector = get_object_detector()
    if not detector.available:
        return False
    try:
        with VideoSource(src=src) as vs:
            for i, vf in enumerate(vs):
                if i >= probe_frames:
                    break
                if detector.detect(vf.bgr, vf.index):
                    return True
    except (OSError, TypeError, ValueError, cv2.error):
        return False
    return False


def run_analysis(src: str, source_label: str, source_kind: str,
                 max_frames: int | None, session: str,
                 progress: Callable[[int, int], None] | None = None,
                 stage: Callable[[str], None] | None = None,
                 should_stop: Callable[[], bool] | None = None,
                 on_frame: Callable[[FrameResult, float], None] | None = None,
                 loop: bool = False,
                 scene_profile_id: str | None = None) -> SessionResult:
    """Process a video through the tracking pipeline.

    `progress(done, total)` is invoked every few frames with real counts;
    total is 0 when the container does not report a frame count.
    Optional hooks (all default None, so existing callers are unaffected):
      * `stage(name)` reports the real phase: opening / processing / summarising.
      * `should_stop()` is polled once per frame; returning True raises
        `AnalysisCancelled` so a background job can stop cooperatively.
      * `on_frame(result, fps)` receives each real frame result; the CLI uses
        it for the annotated video and console feed without duplicating the
        analysis loop.
      * `loop` forwards to VideoSource for the CLI's `--loop` mode.
    Returns a SessionResult whose `error` is a friendly message on failure.
    """
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    t0 = time.monotonic()
    cfg = load_config()
    synthetic = is_synthetic_source(src)
    # Stage 7: the gate comes from this camera's own stored calibration. A run
    # without a profile keeps the original behaviour exactly.
    scene_gate = None
    if scene_profile_id:
        from src.scenes import gate as scene_gate_for
        scene_gate = scene_gate_for(scene_profile_id)
    if stage is not None:
        stage("opening")
    try:
        with VideoSource(src=src, loop=loop) as vs:
            fps = float(vs.fps)
            total = vs.frame_count() or 0
            if max_frames:
                total = min(total, max_frames) if total else max_frames
            # Real footage gets the pretrained class detector; synthetic
            # colour-shape clips keep the colour/contour engine they are built
            # for. The content, not the path, decides.
            pipeline = TrackingPipeline(
                session=session,
                use_object_detector=(not synthetic
                                     and source_has_real_objects(src)),
                conclusion_gate=scene_gate)
            rows: list[dict] = []
            previews: list[PreviewFrame] = []
            processed = 0
            width = height = 0
            if stage is not None:
                stage("processing")
            for vf in vs:
                if should_stop is not None and should_stop():
                    raise AnalysisCancelled(session)
                res = pipeline.process_frame(vf.bgr, vf.index, vf.fps,
                                             ts_s=getattr(vf, "ts_s", None))
                if not width:
                    height, width = vf.bgr.shape[:2]
                if (processed % PREVIEW_STRIDE == 0
                        and len(previews) < MAX_PREVIEW_FRAMES):
                    previews.append(PreviewFrame(
                        frame_idx=vf.index,
                        ts_s=round(vf.index / max(fps, 1e-6), 2),
                        annotated=_thumb(res.annotated_bgr),
                        original=_thumb(vf.bgr)))
                for e in res.entries:
                    rows.append(observation_row(e, fps))
                processed += 1
                if on_frame is not None:
                    on_frame(res, fps)
                if progress and (processed % 10 == 0 or processed == 1):
                    progress(processed, total)
                if max_frames and processed >= max_frames:
                    break
            if stage is not None:
                stage("summarising")
            summaries = pipeline.summarize_tracks(fps)
            zone_events = pipeline.finalize_zones(fps)
            evidence = list(pipeline.evidence)
            alerts = pipeline.finalize_alerts()
            movements = pipeline.movement_profiles()
            scene = pipeline.calibrator.stats()
            n_available = vs.frame_count() or processed
            expected = (min(n_available, max_frames) if max_frames
                        else n_available)
            coverage = pipeline.coverage_payload(expected)

        obs = pd.DataFrame(rows, columns=OBS_COLS)
        tracks, track_points = _track_tables(obs, summaries, fps)
        if progress:
            progress(processed, total or processed)
        return SessionResult(
            session=session, source_label=source_label, source_path=str(src),
            source_kind=source_kind, is_synthetic=synthetic,
            started_ts=started,
            ended_ts=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            wall_s=round(time.monotonic() - t0, 2), fps=fps,
            frame_width=width, frame_height=height,
            frames_available=n_available, frames_processed=processed,
            max_frames=max_frames, previews=previews, obs=obs, tracks=tracks,
            track_points=track_points, scene=scene, summaries=summaries,
            zone_events=zone_events, evidence=evidence, alerts=alerts,
            movements=movements, coverage=coverage,
            scene_profile_id=scene_profile_id, scene_gate=scene_gate,
            peak_active_tracks=int(getattr(pipeline, "peak_active_tracks", 0)),
            inference_frames=int(getattr(pipeline, "inference_frames", 0)))
    except (OSError, TypeError, ValueError, cv2.error) as exc:
        return SessionResult(
            session=session, source_label=source_label, source_path=str(src),
            source_kind=source_kind, is_synthetic=synthetic,
            started_ts=started,
            ended_ts=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            wall_s=round(time.monotonic() - t0, 2),
            fps=load_config().features.fps_default,
            frame_width=0, frame_height=0, frames_available=None,
            frames_processed=0, max_frames=max_frames,
            scene_profile_id=scene_profile_id, scene_gate=scene_gate,
            error=friendly_open_error(Path(str(src)).name, exc))


def build_result_from_observations(
        *, session: str, source_label: str, source_kind: str,
        is_synthetic: bool, started_ts: str, ended_ts: str, wall_s: float,
        fps: float, frame_width: int, frame_height: int,
        frames_processed: int, max_frames: int | None,
        previews: list[PreviewFrame], rows: list[dict], summaries: list,
        scene, zone_events: list | None = None,
        evidence: list | None = None,
        alerts: list | None = None,
        movements: list | None = None,
        coverage: dict | None = None,
        scene_profile_id: str | None = None,
        scene_gate: dict | None = None) -> SessionResult:
    """Assemble a `SessionResult` from already-processed pipeline output.

    Used by live-camera sessions, whose frames are scored one at a time by
    the same ``TrackingPipeline`` the file loop uses. Nothing is recomputed or
    synthesised here: the caller supplies the measured frames, rows and scene.
    """
    obs = pd.DataFrame(rows, columns=OBS_COLS)
    tracks, track_points = _track_tables(obs, summaries, fps)
    return SessionResult(
        session=session, source_label=source_label,
        source_path="live:camera", source_kind=source_kind,
        is_synthetic=is_synthetic, started_ts=started_ts, ended_ts=ended_ts,
        wall_s=wall_s, fps=fps, frame_width=frame_width,
        frame_height=frame_height, frames_available=frames_processed,
        frames_processed=frames_processed, max_frames=max_frames,
        previews=previews, obs=obs, tracks=tracks, track_points=track_points,
        scene=scene, summaries=summaries,
        zone_events=list(zone_events or []), evidence=list(evidence or []),
        alerts=list(alerts or []), movements=list(movements or []),
        coverage=dict(coverage or {}),
        scene_profile_id=scene_profile_id, scene_gate=scene_gate)


def _track_tables(obs: pd.DataFrame, summaries: list, fps: float
                  ) -> tuple[pd.DataFrame, dict]:
    """Per-track table + trajectory maps, all derived from real observations."""
    points: dict[int, list] = {}
    if not obs.empty:
        for tid, grp in obs.groupby("track_id"):
            points[int(tid)] = [(int(r.frame), float(r.cx), float(r.cy))
                                for r in grp.itertuples()]
    stats_by_id = {s["track_id"]: s for s in summaries}
    rows = []
    for tid, grp in (obs.groupby("track_id") if not obs.empty else []):
        s = stats_by_id.get(int(tid))
        st = s["stats"] if s else None
        levels = grp["level"].value_counts().to_dict()
        # The object's verdict needs sustained evidence; the per-observation
        # levels above are kept untouched for the event ledger.
        worst = track_verdict(len(grp), int((grp["level"] != "Normal").sum()),
                              int(levels.get("Irregular", 0)))
        classes = grp["class_name"].dropna()
        rows.append({
            "track_id": int(tid),
            "color": grp["color"].iloc[-1],
            "shape": grp["shape"].iloc[-1],
            "class_name": (classes.mode().iloc[0] if not classes.empty else None),
            "first_frame": int(grp["frame"].min()),
            "last_frame": int(grp["frame"].max()),
            "duration_s": round((grp["frame"].max() - grp["frame"].min())
                                / max(fps, 1e-6), 2),
            "n_obs": int(len(grp)),
            "mean_speed_px_s": round(float(st.mean_speed_px_s), 1) if st else 0.0,
            "max_speed_px_s": round(float(st.max_speed_px_s), 1) if st else 0.0,
            "path_length_px": round(float(st.path_length_px), 1) if st else 0.0,
            "straightness": round(float(st.straightness), 3) if st else 0.0,
            "start_x": round(float(grp["cx"].iloc[0]), 1),
            "start_y": round(float(grp["cy"].iloc[0]), 1),
            "end_x": round(float(grp["cx"].iloc[-1]), 1),
            "end_y": round(float(grp["cy"].iloc[-1]), 1),
            "directions": ",".join(st.direction_hist.keys()) if st else "",
            "n_events": int((grp["level"] != "Normal").sum()),
            "worst_level": worst,
        })
    tracks = pd.DataFrame(rows, columns=TRACK_COLS)
    return tracks, points


# ------------------------------------------------------------------ database
def _finite(value: float | None) -> float | None:
    """A real finite float, or None (never NaN/Infinity in SQLite or JSON)."""
    if value is None:
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _clean_json(value):
    """Recursively replace non-finite numbers with None for a valid JSON doc."""
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(k): _clean_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean_json(v) for v in value]
    try:
        return _clean_json(float(value))       # numpy scalar
    except (TypeError, ValueError):
        return None


def trajectory_points(result: SessionResult) -> list[dict]:
    """Every real observation centroid, in frame order - nothing interpolated."""
    if result.obs is None or result.obs.empty:
        return []
    points: list[dict] = []
    for rec in result.obs.to_dict("records"):
        x, y = _finite(rec.get("cx")), _finite(rec.get("cy"))
        if x is None or y is None:
            continue
        points.append({
            "track_id": int(rec["track_id"]),
            "frame": int(rec["frame"]),
            "ts_s": float(rec.get("ts_s") or 0.0),
            "x": x, "y": y,
            "level": rec.get("level"),
            "speed_px_s": _finite(rec.get("speed_px_s")),
            "direction_deg": _finite(rec.get("direction_deg")),
            "box_w": _finite(rec.get("box_w")),
            "box_h": _finite(rec.get("box_h")),
        })
    return points


def calibration_snapshot(scene, captured_ts: str | None) -> dict | None:
    """Versioned, JSON-safe snapshot of the run's real calibration state."""
    if scene is None:
        return None
    if dataclasses.is_dataclass(scene):
        data = dataclasses.asdict(scene)
    else:
        data = dict(vars(scene))
    cfg = load_config().calibration
    parameters = {
        "warmup_tracks": cfg.warmup_tracks,
        "tracks_seconds": cfg.tracks_seconds,
        "min_samples": cfg.min_samples,
        "direction_bin_deg": cfg.direction_bin_deg,
    }
    return {
        "schema_version": CALIBRATION_SNAPSHOT_VERSION,
        "captured_ts": (captured_ts
                        or datetime.now(timezone.utc).isoformat(timespec="seconds")),
        "calibration": _clean_json(data),
        "parameters": _clean_json(parameters),
    }


def _bind_scene(result: SessionResult) -> dict | None:
    """Record the camera profile and calibration gate this session ran under.

    The binding is best effort: a stored analysis must never be lost because
    the profile was deleted between the run and the write.
    """
    from src.scenes import store as scene_store
    gate = result.scene_gate or {}
    profile = scene_store.get_profile(result.scene_profile_id)
    camera_id = profile.camera_id if profile else gate.get("camera_id")
    if not camera_id:
        return None
    try:
        scene_store.bind_session(
            result.session, profile_id=result.scene_profile_id,
            camera_id=camera_id, calibration_version=gate.get("version"),
            calibration_status=gate.get("status"),
            conclusion_gate=("allowed" if gate.get("allowed")
                             else (gate.get("note") or "not allowed")))
    except Exception:                                  # noqa: BLE001
        return None
    return scene_store.session_binding(result.session)


def save_session_to_db(result: SessionResult) -> dict:
    """Persist a run under its own session id, atomically.

    Rows are written in dependency order: observations and summaries, then the
    `run_stats` parent row, then the batch of trajectory points and the
    calibration snapshot that reference it. Re-saving the same session
    replaces its rows instead of duplicating them. Every write runs in one
    transaction, so a failure restores the previously saved session rather
    than leaving it cleared or partially rewritten.
    """
    cfg = load_config()
    log = ResultLogger(cfg.paths.db, session=result.session)
    try:
        with log.transaction():
            log.clear_session_events(result.session)
            log.clear_session_summaries(result.session)
            log.clear_session_points(result.session)
            log.clear_session_calibration(result.session)
            log.clear_session_evidence(result.session)
            log.clear_session_alerts(result.session)
            log.clear_session_movement(result.session)
            log.clear_session_coverage(result.session)
            for rec in result.obs.to_dict("records"):
                log.log_event(int(rec["frame"]), _db_event_row(rec))
            for s in result.summaries:
                log.log_track_summary(s["stats"], s["color"], s["shape"],
                                      s["first_frame"], s["last_frame"],
                                      class_name=s.get("class_name"),
                                      end_reason=s.get("end_reason"))
            log.log_zone_events(result.session, result.zone_events)
            log.log_evidence(result.session, result.evidence)
            log.log_alerts(result.session, result.alerts)
            movement_rows = log.log_track_movement(result.session,
                                                   result.movements)
            coverage_saved = log.log_coverage(result.session, result.coverage)
            log.log_run({
                "session": result.session, "source": result.source_label,
                "kind": result.source_kind, "synthetic": result.is_synthetic,
                "frames": result.frames_processed, "width": result.frame_width,
                "height": result.frame_height, "fps": result.fps,
                "wall_s": result.wall_s, "max_frames": result.max_frames,
                "started_ts": result.started_ts, "ended_ts": result.ended_ts,
            })
            points = log.log_track_points(result.session,
                                          trajectory_points(result))
            snapshot = calibration_snapshot(result.scene, result.ended_ts)
            if snapshot is not None:
                log.log_calibration(result.session, snapshot)
        binding = _bind_scene(result) if result.scene_profile_id else None
        return {"events": len(result.obs), "summaries": len(result.summaries),
                "points": points, "calibration": snapshot is not None,
                "movements": movement_rows, "coverage": coverage_saved,
                "scene_profile": binding}
    finally:
        log.close()


def _db_event_row(rec: dict) -> dict:
    """Map an OBS_COLS record onto the track_events entry contract."""
    out = dict(rec)
    out["frame_idx"] = rec["frame"]
    return out


def load_history(db_path: Path | str) -> list[dict]:
    log = ResultLogger(db_path, session="__history__")
    try:
        sessions = log.list_sessions()
        for s in sessions:
            run = log.get_run(s["session"]) or {}
            s["source"] = run.get("source")
            s["kind"] = run.get("kind")
            s["synthetic"] = bool(run.get("synthetic"))
            s["wall_s"] = run.get("wall_s")
            s["frames"] = run.get("frames")
        return sessions
    finally:
        log.close()


def load_session_data(db_path: Path | str, session: str
                      ) -> tuple[pd.DataFrame, pd.DataFrame, dict | None]:
    """Historical events + summaries + run info for one stored session."""
    log = ResultLogger(db_path, session=session)
    try:
        ecols, erows = log.session_events(session)
        ccols, crows = log.session_summaries(session)
        run = log.get_run(session)
        return (pd.DataFrame(erows, columns=ecols),
                pd.DataFrame(crows, columns=ccols), run)
    finally:
        log.close()


def delete_session(db_path: Path | str, session: str) -> dict:
    log = ResultLogger(db_path, session=session)
    try:
        return log.close_session(session)
    finally:
        log.close()
