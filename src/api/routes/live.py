"""Live webcam session endpoints.

A browser opens a live session, posts decoded webcam frames one at a time, and
receives the real per-frame tracking output to draw over its own video element.
Stopping the capture persists it as a normal session id, so the rest of the
console (tracks, anomalies, scene, evaluation, media, report) reads it exactly
like any file-based run.
"""
from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from src.api.errors import api_error
from src.api.live import (
    LiveFrameError,
    LiveLimitError,
    LiveNotFound,
    LivePersistError,
    LiveStateError,
    manager,
)

router = APIRouter(prefix="/live", tags=["live"])


def _translate(exc: Exception) -> HTTPException:
    if isinstance(exc, LiveNotFound):
        return api_error(404, "live_not_found",
                        f"No live capture with id {exc.live_id!r}.")
    if isinstance(exc, LiveStateError):
        return api_error(409, "live_state", str(exc))
    if isinstance(exc, LiveLimitError):
        return api_error(429, "live_limit", str(exc))
    if isinstance(exc, LiveFrameError):
        return api_error(422, "invalid_frame", str(exc))
    if isinstance(exc, LivePersistError):
        return api_error(500, "live_persist_failed", str(exc))
    return api_error(500, "live_failed", str(exc))


class LiveCreateRequest(BaseModel):
    # Optional Stage 7 binding: the camera scene profile this webcam stands
    # for. Its own calibration gate then limits strong conclusions.
    profile_id: str | None = Field(default=None, max_length=120)


@router.post("/sessions", status_code=201,
             summary="Open a live camera session",
             responses={429: {"description": "Too many concurrent captures"},
                        404: {"description": "Unknown scene profile"}})
def create_live_session(request: LiveCreateRequest | None = None) -> dict:
    body = request or LiveCreateRequest()
    gate = None
    if body.profile_id is not None:
        from src.scenes import gate as scene_gate_for, get_profile
        if get_profile(body.profile_id) is None:
            raise api_error(404, "scene_not_found",
                            f"No scene profile with id {body.profile_id!r}.")
        gate = scene_gate_for(body.profile_id)
    try:
        return {"session": manager.create(body.profile_id, gate)}
    except LiveLimitError as exc:
        raise _translate(exc) from exc


@router.get("/sessions", summary="List in-progress live sessions")
def list_live_sessions() -> dict:
    sessions = manager.active()
    return {"total": len(sessions), "sessions": sessions}


@router.get("/sessions/{live_id}", summary="Live session state")
def get_live_session(live_id: str) -> dict:
    try:
        return {"session": manager.snapshot(live_id)}
    except LiveNotFound as exc:
        raise _translate(exc) from exc


@router.post("/sessions/{live_id}/frames",
             summary="Score one webcam frame",
             responses={404: {"description": "Unknown live session"},
                        409: {"description": "Session already stopped"},
                        413: {"description": "Frame too large"},
                        422: {"description": "Undecodable frame"}})
def ingest_frame(
        live_id: str,
        frame: UploadFile = File(..., description="A JPEG or PNG webcam frame"),
        frame_seq: int | None = Form(
            default=None,
            description="Monotonic client frame number; a gap is reported as "
                        "dropped frames, never silently discarded"),
        captured_ts_ms: float | None = Form(
            default=None,
            description="Client capture time in epoch milliseconds, used to "
                        "measure real transport latency")) -> dict:
    """Decode the frame, run the real pipeline once, return its tracking output.

    The response carries bounding boxes, levels, scores and the human-readable
    explanation for every object the pipeline tracked in this frame, plus
    running counts for the capture.
    """
    try:
        payload = frame.file.read()
        return manager.ingest(live_id, payload, frame_seq=frame_seq,
                              captured_ts_ms=captured_ts_ms)
    except (LiveNotFound, LiveStateError, LiveLimitError, LiveFrameError) as exc:
        raise _translate(exc) from exc


@router.post("/sessions/{live_id}/stop",
             summary="Stop, persist and return the capture summary",
             responses={404: {"description": "Unknown live session"},
                        409: {"description": "No frames received"},
                        500: {"description": "Results could not be stored"}})
def stop_live_session(live_id: str) -> dict:
    try:
        return {"session": manager.stop(live_id)}
    except (LiveNotFound, LiveStateError, LivePersistError) as exc:
        raise _translate(exc) from exc


@router.post("/sessions/{live_id}/cancel",
             summary="Discard a live capture without persisting it")
def cancel_live_session(live_id: str) -> dict:
    try:
        return {"session": manager.cancel(live_id)}
    except LiveNotFound as exc:
        raise _translate(exc) from exc
