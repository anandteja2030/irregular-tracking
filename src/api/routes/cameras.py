"""Camera management: identity, scene binding and measured operational state.

A camera is a real record, not a placeholder. Its state comes from the running
processes: a live webcam capture, an RTSP capture's stream health and an active
analysis job. When none is running the state is `idle`, never "connected".
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from src.api import repository as repo
from src.api.errors import api_error
from src.api.jobs import ACTIVE_STATES as JOB_ACTIVE
from src.api.jobs import manager as job_manager
from src.api.live import manager as live_manager
from src.api.rtsp import manager as rtsp_manager
from src.cameras import camera_state_rows, delete_camera, get_camera, upsert_camera
from src.ingest.rtsp import RtspConfigError, load_camera
from src.scenes import calibration as cal, store as scene_store

router = APIRouter(prefix="/cameras", tags=["cameras"])

CameraKind = Literal["fixed", "webcam", "rtsp", "file"]


class CameraWrite(BaseModel):
    camera_id: str = Field(min_length=1, max_length=64)
    label: str | None = Field(default=None, max_length=160)
    location: str | None = Field(default=None, max_length=160)
    kind: CameraKind = "fixed"
    scene_profile_id: str | None = Field(default=None, max_length=120)
    # Alias only. A URL, user name or password is rejected.
    credential_ref: str | None = Field(default=None, max_length=32)
    enabled: bool = True


class CameraUpdate(BaseModel):
    label: str | None = Field(default=None, max_length=160)
    location: str | None = Field(default=None, max_length=160)
    kind: CameraKind | None = None
    scene_profile_id: str | None = Field(default=None, max_length=120)
    credential_ref: str | None = Field(default=None, max_length=32)
    enabled: bool | None = None


def _profile_state(profile_id: str | None) -> tuple[dict | None, dict | None]:
    if not profile_id:
        return None, None
    profile = scene_store.get_profile(profile_id)
    if profile is None:
        return None, None
    try:
        calibration = cal.status_payload(profile_id)
    except cal.CalibrationError:
        calibration = None
    return profile.summary(), calibration


def _operational_state(camera: dict, profile_id: str | None) -> dict:
    jobs = [
        {"job_id": job["job_id"], "state": job["state"],
         "stage": job["stage"], "processed": job["progress"]["processed"]}
        for job in job_manager.list(limit=200)[1]
        if job["state"] in JOB_ACTIVE
        and profile_id is not None
        and job.get("scene_profile_id") == profile_id
    ]
    live = [
        {"live_id": session["live_id"], "session_id": session["session_id"],
         "frames": session["frames"], "fps": session["fps"]}
        for session in live_manager.active()
        if session.get("scene_profile_id") == profile_id
        and profile_id is not None
    ]
    rtsp = [
        {"rtsp_id": session["rtsp_id"], "state": session["state"],
         "connected": session["stream_health"]["connected"],
         "frames": session["frames"], "fps": session["fps"],
         "read_failures": session["stream_health"]["read_failures"]}
        for session in rtsp_manager.list()
        if session["camera_id"] == camera["camera_id"]
    ]
    configured = False
    credential_problem = None
    if camera["credential_ref"]:
        try:
            load_camera(camera["credential_ref"])
            configured = True
        except RtspConfigError as exc:
            credential_problem = str(exc)
    streaming = (any(item["connected"] for item in rtsp)
                 or any(item["frames"] > 0 for item in live))
    processing = bool(jobs or live or rtsp)
    if not camera["enabled"]:
        connection = "disabled"
    elif streaming:
        connection = "streaming"
    elif rtsp:
        connection = "reconnecting"
    elif camera["credential_ref"] and not configured:
        connection = "not_configured"
    else:
        connection = "idle"
    return {
        "connection": connection,
        "streaming": streaming,
        "processing": processing,
        "jobs": jobs,
        "live_captures": live,
        "rtsp_captures": rtsp,
        "credential_configured": configured,
        "credential_problem": credential_problem,
        "video_retention_days": _retention_days(),
    }


def _retention_days() -> int:
    from src.api.retention import retention_days
    return retention_days()


def _camera_payload(camera: dict) -> dict:
    profile_summary, calibration = _profile_state(camera["scene_profile_id"])
    state = _operational_state(camera, camera["scene_profile_id"])
    calibration_state = (calibration or {}).get("calibration") or {}
    return {
        **camera,
        "profile": profile_summary,
        "calibration": {
            "status": calibration_state.get("status", "not_started"),
            "gate": (calibration or {}).get("gate"),
            "sufficiency": calibration_state.get("sufficiency"),
        },
        "state": state,
        "sessions": camera.get("sessions", 0),
        "last_session_ts": camera.get("last_session_ts"),
        "secret_policy": (
            "Only a credential alias is stored. Stream URLs and passwords stay "
            "in server-side environment variables or a restricted secrets file."),
    }


def _all() -> list[dict]:
    return [_camera_payload(camera) for camera in camera_state_rows()]


@router.get("", summary="Cameras with binding, calibration and live state")
def list_cameras() -> dict:
    cameras = _all()
    return {
        "count": len(cameras),
        "cameras": cameras,
        "connected": sum(1 for c in cameras if c["state"]["streaming"]),
        "processing": sum(1 for c in cameras if c["state"]["processing"]),
        "retention_days": _retention_days(),
        "note": ("'streaming' means a live or RTSP capture is delivering "
                 "frames right now. A file run never shows as a connected "
                 "camera."),
    }


@router.get("/{camera_id}", summary="One camera")
def camera_detail(camera_id: str) -> dict:
    camera = get_camera(camera_id)
    if camera is None:
        raise api_error(404, "camera_not_found",
                        f"No camera with id {camera_id!r}.")
    row = next((c for c in camera_state_rows()
                if c["camera_id"] == camera_id), camera)
    return {"camera": _camera_payload(row)}


@router.post("", status_code=201, summary="Create a camera record")
def create_camera(request: CameraWrite) -> dict:
    if request.scene_profile_id is not None and \
            scene_store.get_profile(request.scene_profile_id) is None:
        raise api_error(404, "scene_not_found",
                        f"No scene profile with id "
                        f"{request.scene_profile_id!r}.")
    try:
        upsert_camera(request.camera_id, label=request.label,
                      location=request.location, kind=request.kind,
                      scene_profile_id=request.scene_profile_id,
                      credential_ref=request.credential_ref,
                      enabled=request.enabled)
    except ValueError as exc:
        raise api_error(422, "invalid_camera", str(exc)) from exc
    return camera_detail(request.camera_id)


@router.put("/{camera_id}", summary="Update a camera record")
def update_camera(camera_id: str, request: CameraUpdate) -> dict:
    camera = get_camera(camera_id)
    if camera is None:
        raise api_error(404, "camera_not_found",
                        f"No camera with id {camera_id!r}.")
    changes = request.model_dump(exclude_unset=True)
    if changes.get("scene_profile_id") is not None and \
            scene_store.get_profile(changes["scene_profile_id"]) is None:
        raise api_error(404, "scene_not_found",
                        f"No scene profile with id "
                        f"{changes['scene_profile_id']!r}.")
    try:
        upsert_camera(
            camera_id,
            label=changes.get("label", camera["label"]),
            location=changes.get("location", camera["location"]),
            kind=changes.get("kind", camera["kind"]),
            scene_profile_id=changes.get("scene_profile_id",
                                        camera["scene_profile_id"]),
            credential_ref=changes.get("credential_ref",
                                       camera["credential_ref"]),
            enabled=changes.get("enabled", camera["enabled"]))
    except ValueError as exc:
        raise api_error(422, "invalid_camera", str(exc)) from exc
    return camera_detail(camera_id)


@router.delete("/{camera_id}", summary="Delete an unbound camera")
def remove_camera(camera_id: str) -> dict:
    try:
        deleted = delete_camera(camera_id)
    except ValueError as exc:
        raise api_error(409, "camera_in_use", str(exc)) from exc
    if not deleted:
        raise api_error(404, "camera_not_found",
                        f"No camera with id {camera_id!r}.")
    return {"deleted": True, "camera_id": camera_id}
