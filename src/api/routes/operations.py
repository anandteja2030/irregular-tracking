"""The operational dashboard: cameras, active processing and the newest run.

Every value is measured. A camera is "streaming" only while frames arrive, an
object list is one stored observation per track, and an alert carries the
evidence it was generated with. Missing data is null with a reason.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Query

from src.api import repository as repo
from src.api.routes.cameras import _all as _all_cameras
from src.api.errors import api_error
from src.api.jobs import ACTIVE_STATES as JOB_ACTIVE
from src.api.jobs import manager as job_manager
from src.api.live import manager as live_manager
from src.api.rtsp import manager as rtsp_manager

router = APIRouter(tags=["operations"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _latest_session_id() -> str | None:
    _, sessions = repo.list_sessions(limit=1)
    return sessions[0]["session"] if sessions else None


def _baseline(session: str | None) -> dict:
    if not session:
        return {"available": False,
                "reason": "No session has been persisted yet."}
    snapshot, problem = repo.read_calibration_snapshot(session)
    if snapshot is None:
        return {"available": False,
                "reason": problem or (
                    "This session has no stored calibration snapshot; the "
                    "scene baseline is not available.")}
    calibration = snapshot.get("calibration") or {}
    return {
        "available": True,
        "ready": bool(calibration.get("ready")),
        "samples": calibration.get("n_samples"),
        "tracks": calibration.get("n_tracks"),
        "observed_seconds": calibration.get("observed_seconds"),
        "speed_p10_px_s": calibration.get("speed_p10"),
        "speed_p50_px_s": calibration.get("speed_p50"),
        "speed_p90_px_s": calibration.get("speed_p90"),
        "dominant_directions": calibration.get("dominant_directions") or [],
        "captured_ts": snapshot.get("captured_ts"),
    }


@router.get("/operations",
            summary="Cameras, active processing, current objects and alerts")
def operations(session: str | None = Query(
        default=None, max_length=80,
        description="Session to inspect; defaults to the newest persisted one")):
    chosen = session or _latest_session_id()
    overview = None
    objects: list[dict] = []
    alerts: list[dict] = []
    anomaly_count = 0
    normal_tracks = 0
    unusual_tracks = 0
    if chosen is not None:
        overview = repo.session_overview(chosen)
        if overview is None:
            raise api_error(404, "session_not_found",
                            f"No persisted session with id {chosen!r}.")
        objects = repo.latest_observations(chosen)[:50]
        alerts = repo.list_alerts(chosen, limit=5)[1]
        anomaly_count = overview["counts"]["anomalies"]
        stats = repo.session_summary_stats(chosen)
        unusual_tracks = stats["with_anomalies"]
        normal_tracks = max(0, stats["track_total"] - unusual_tracks)

    cameras = _all_cameras()
    live = live_manager.active()
    rtsp = rtsp_manager.list()
    jobs = [job for job in job_manager.list(limit=200)[1]
            if job["state"] in JOB_ACTIVE]
    unusual = [item for item in objects if item["level"] != "Normal"]
    return {
        "generated_ts": _now(),
        "session": overview,
        "session_id": chosen,
        "cameras": {
            "total": len(cameras),
            "streaming": sum(1 for c in cameras if c["state"]["streaming"]),
            "processing": sum(1 for c in cameras if c["state"]["processing"]),
            "items": [{
                "camera_id": c["camera_id"],
                "label": c["label"],
                "kind": c["kind"],
                "connection": c["state"]["connection"],
                "processing": c["state"]["processing"],
                "streaming": c["state"]["streaming"],
                "scene_profile_id": c["scene_profile_id"],
                "calibration_status": c["calibration"]["status"],
                "calibration_allowed": bool(
                    (c["calibration"].get("gate") or {}).get("allowed")),
                "sessions": c.get("sessions", 0),
                "last_session_ts": c.get("last_session_ts"),
            } for c in cameras],
        },
        "active": {
            "jobs": jobs,
            "live_captures": live,
            "rtsp_captures": rtsp,
            "count": len(jobs) + len(live) + len(rtsp),
        },
        "objects": objects,
        "movement": {
            "normal_tracks": normal_tracks,
            "unusual_tracks": unusual_tracks,
            "anomaly_observations": anomaly_count,
            "unusual_objects": unusual,
            "note": ("Track bands use the persisted verdict rule (repeated "
                     "evidence), not a single frame."),
        },
        "alerts": alerts,
        "baseline": _baseline(chosen),
        "notes": [
            "Connected means a capture is delivering frames now; it is never "
            "inferred from configuration.",
            "Object rows are each track's newest persisted observation, so "
            "'doing' is the recorded movement and explanation at that frame.",
            "Alerts carry their stored evidence; a session without retained "
            "evidence says so instead of inventing a reason.",
        ],
    }
