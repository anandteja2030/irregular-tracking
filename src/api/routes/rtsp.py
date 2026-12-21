"""Optional RTSP camera endpoints (server-side ingestion only).

Clients send a camera alias, never a URL or a password. The server resolves
the alias from its own environment or a restricted secrets file. RTSP is
optional and deployment-dependent: a long-lived worker host is required, and
Vercel itself cannot ingest an RTSP stream.
"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from src.api.errors import api_error
from src.api.rtsp import (MAX_RTSP_FRAMES, MAX_RTSP_SECONDS, RtspLimit,
                          RtspNotFound, RtspSessionError, RtspUnavailable,
                          manager)
from src.ingest.rtsp import (RtspConfigError, has_rtsp_backend, list_cameras,
                             secrets_status)

router = APIRouter(prefix="/rtsp", tags=["rtsp"])

DEPLOYMENT_NOTE = (
    "RTSP runs only in a long-lived analysis worker on a server or container "
    "that can hold a camera connection. A serverless platform such as Vercel "
    "cannot ingest RTSP; deploy this API on a suitable host and configure each "
    "camera on the server. Passwords stay server-side and are never returned "
    "by this API.")


class RtspCreate(BaseModel):
    camera_id: str = Field(min_length=1, max_length=32)
    profile_id: str | None = Field(default=None, max_length=120)
    max_frames: int | None = Field(default=None, ge=1,
                                   le=MAX_RTSP_FRAMES)
    max_seconds: float | None = Field(default=None, gt=0,
                                      le=MAX_RTSP_SECONDS)
    fps_hint: float | None = Field(default=None, gt=0, le=60)


def _translate(exc: Exception):
    if isinstance(exc, RtspNotFound):
        return api_error(404, "rtsp_not_found", str(exc))
    if isinstance(exc, RtspUnavailable):
        return api_error(503, "rtsp_unavailable", str(exc))
    if isinstance(exc, RtspLimit):
        return api_error(429, "rtsp_limit", str(exc))
    if isinstance(exc, RtspConfigError):
        return api_error(422, "rtsp_config", str(exc))
    if isinstance(exc, RtspSessionError):
        return api_error(409, "rtsp_state", str(exc))
    return api_error(500, "rtsp_failed", str(exc))


@router.get("/cameras", summary="Configured RTSP cameras, secrets redacted")
def rtsp_cameras() -> dict:
    available = has_rtsp_backend()
    cameras = list_cameras()
    return {
        "available": available,
        "optional": True,
        "deployment_dependent": True,
        "backend": "OpenCV FFmpeg" if available else None,
        "cameras": cameras,
        "configured_count": len(cameras),
        "secrets": secrets_status(),
        "active_captures": len(manager.list()),
        "deployment_note": DEPLOYMENT_NOTE,
        "credentials_note": (
            "Configure RTSP_CAMERA_<ALIAS> or data/rtsp_cameras.json on the "
            "server. Passwords are masked in every response."),
    }


@router.get("/sessions", summary="In-progress RTSP captures")
def list_rtsp_sessions() -> dict:
    sessions = manager.list()
    return {"total": len(sessions), "sessions": sessions}


@router.post("/sessions", status_code=201, summary="Start an RTSP capture")
def create_rtsp_session(request: RtspCreate) -> dict:
    gate = None
    if request.profile_id is not None:
        from src.scenes import gate as scene_gate_for, get_profile
        if get_profile(request.profile_id) is None:
            raise api_error(404, "scene_not_found",
                            f"No scene profile with id "
                            f"{request.profile_id!r}.")
        gate = scene_gate_for(request.profile_id)
    try:
        snapshot = manager.create(
            camera_id=request.camera_id, profile_id=request.profile_id,
            gate=gate, max_frames=request.max_frames,
            max_seconds=request.max_seconds, fps_hint=request.fps_hint)
    except Exception as exc:                           # noqa: BLE001
        raise _translate(exc) from exc
    return {"session": snapshot}


@router.get("/sessions/{rtsp_id}", summary="RTSP capture state and stream health")
def get_rtsp_session(rtsp_id: str) -> dict:
    try:
        return {"session": manager.snapshot(rtsp_id)}
    except RtspNotFound as exc:
        raise _translate(exc) from exc


@router.post("/sessions/{rtsp_id}/stop",
             summary="Stop an RTSP capture and persist the session")
def stop_rtsp_session(rtsp_id: str) -> dict:
    try:
        return {"session": manager.stop(rtsp_id)}
    except RtspNotFound as exc:
        raise _translate(exc) from exc


@router.post("/sessions/{rtsp_id}/cancel",
             summary="Discard an RTSP capture without persisting it")
def cancel_rtsp_session(rtsp_id: str) -> dict:
    try:
        return {"session": manager.cancel(rtsp_id)}
    except (RtspNotFound, RtspSessionError) as exc:
        raise _translate(exc) from exc
