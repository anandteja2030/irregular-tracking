"""Camera-specific scene profiles and their per-camera calibration.

A profile always belongs to one camera. The four required profile types
(banking, college campus, restricted area, general security) come from the
project catalog; creating a profile for a camera starts from that template and
then keeps the operator's configuration.

Calibration endpoints act on one profile only. Nothing here copies a
calibration from another camera; importing a session snapshot is an explicit,
confirmed operator action and is recorded in the history.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from src.api import repository as repo
from src.api.errors import api_error
from src.profiles import list_profiles as catalog_profiles
from src.scenes import calibration as cal
from src.scenes import store
from src.scenes.model import SceneProfile, build_profile

router = APIRouter(prefix="/scenes", tags=["scenes"])
session_router = APIRouter(prefix="/sessions", tags=["scenes"])

SceneType = Literal["banking", "college_campus", "restricted_area",
                    "general_security"]


class ProfileCreate(BaseModel):
    scene_type: SceneType
    camera_id: str = Field(min_length=1, max_length=64)
    camera_label: str = Field(default="", max_length=160)
    location: str = Field(default="", max_length=160)
    name: str | None = Field(default=None, max_length=160)
    allowed_classes: list[str] | None = None
    zones: list[dict] | None = None
    movement: dict | None = None
    dwell: dict | None = None
    rules: list[dict] | None = None
    severity_defaults: dict | None = None
    calibration: dict | None = None
    notes: list[str] | None = None


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=160)
    camera_label: str | None = Field(default=None, max_length=160)
    location: str | None = Field(default=None, max_length=160)
    allowed_classes: list[str] | None = None
    zones: list[dict] | None = None
    movement: dict | None = None
    dwell: dict | None = None
    rules: list[dict] | None = None
    severity_defaults: dict | None = None
    calibration: dict | None = None
    notes: list[str] | None = None


class CalibrationStart(BaseModel):
    warmup_seconds: float | None = Field(default=None, gt=0, le=3600)
    min_samples: int | None = Field(default=None, ge=1, le=100_000)
    min_tracks: int | None = Field(default=None, ge=1, le=10_000)
    note: str | None = Field(default=None, max_length=500)


class CalibrationSample(BaseModel):
    speed_px_s: float = Field(ge=0, le=1_000_000)
    direction_deg: float | None = Field(default=None, ge=0, lt=360)
    track_id: str | int | None = None


class CalibrationSamples(BaseModel):
    samples: list[CalibrationSample] = Field(default_factory=list,
                                             max_length=10_000)
    observed_seconds: float | None = Field(default=None, ge=0, le=86_400)
    track_ids: list[str] | None = Field(default=None, max_length=500)


class CalibrationReset(BaseModel):
    reason: str = Field(default="", max_length=500)


class CalibrationImport(BaseModel):
    session_id: str = Field(min_length=1, max_length=80)
    confirm_camera: bool = False
    note: str | None = Field(default=None, max_length=500)


def _translate(exc: Exception) -> HTTPException:
    if isinstance(exc, cal.CalibrationError):
        return api_error(exc.status_code, exc.code, str(exc))
    if isinstance(exc, ValueError):
        return api_error(422, "invalid_scene_profile", str(exc))
    return api_error(500, "scene_failed", str(exc))


def _profile_or_404(profile_id: str) -> SceneProfile:
    profile = store.get_profile(profile_id)
    if profile is None:
        raise api_error(404, "scene_not_found",
                        f"No scene profile with id {profile_id!r}.")
    return profile


# ------------------------------------------------------------------ catalog
@router.get("/templates", summary="The four required scene profile types")
def scene_templates() -> dict:
    return {
        "count": len(catalog_profiles()),
        "templates": [profile.as_dict() for profile in catalog_profiles()],
        "note": ("A template is a starter configuration. Create a profile to "
                 "bind it to one camera, then calibrate that camera."),
    }


# ----------------------------------------------------------------- profiles
@router.get("", summary="Stored camera scene profiles")
def list_scene_profiles() -> dict:
    profiles = store.list_profiles()
    return {"count": len(profiles),
            "profiles": [profile.as_dict() for profile in profiles]}


@router.post("", status_code=201, summary="Create a profile for one camera")
def create_scene_profile(request: ProfileCreate) -> dict:
    existing = store.profile_for_camera(request.camera_id)
    if existing is not None:
        raise api_error(
            409, "camera_profile_exists",
            f"Camera {request.camera_id!r} already has profile "
            f"{existing.profile_id!r}. Edit that profile instead.")
    try:
        profile = build_profile(
            request.scene_type, request.camera_id, name=request.name,
            camera_label=request.camera_label, location=request.location,
            allowed_classes=request.allowed_classes, zones=request.zones,
            movement=request.movement, dwell=request.dwell,
            rules=request.rules, severity_defaults=request.severity_defaults,
            calibration=request.calibration, notes=request.notes)
        store.save_profile(profile)
    except (ValueError, TypeError) as exc:
        raise _translate(exc) from exc
    return {"profile": profile.as_dict(),
            "calibration": cal.status_payload(profile.profile_id)}


@router.get("/{profile_id}", summary="One camera scene profile")
def get_scene_profile(profile_id: str) -> dict:
    profile = _profile_or_404(profile_id)
    return {"profile": profile.as_dict(),
            "calibration": cal.status_payload(profile_id)}


@router.put("/{profile_id}", summary="Update a camera scene profile")
def update_scene_profile(profile_id: str, request: ProfileUpdate) -> dict:
    profile = _profile_or_404(profile_id)
    changes = request.model_dump(exclude_unset=True)
    data = profile.as_dict()
    for key, value in changes.items():
        if key in ("allowed_classes", "zones", "rules", "notes"):
            data[key] = value
        elif key in ("movement", "dwell", "calibration"):
            data[key] = {**(data.get(key) or {}), **value}
        elif key == "severity_defaults":
            data[key] = {**(data.get("severity_defaults") or {}), **value}
        elif key == "camera_label":
            data["camera"]["label"] = value
        elif key == "location":
            data["camera"]["location"] = value
        else:
            data[key] = value
    try:
        updated = build_profile(
            data["scene_type"], profile.camera_id,
            name=data.get("name"), camera_label=data["camera"].get("label"),
            location=data["camera"].get("location"),
            allowed_classes=data.get("allowed_classes"),
            zones=data.get("zones"), movement=data.get("movement"),
            dwell=data.get("dwell"), rules=data.get("rules"),
            severity_defaults=data.get("severity_defaults"),
            calibration=data.get("calibration"), notes=data.get("notes"))
        updated.created_ts = profile.created_ts
        store.save_profile(updated)
    except (ValueError, TypeError) as exc:
        raise _translate(exc) from exc
    return {"profile": updated.as_dict(),
            "calibration": cal.status_payload(profile_id)}


@router.delete("/{profile_id}", summary="Delete a profile and its calibration")
def delete_scene_profile(profile_id: str) -> dict:
    _profile_or_404(profile_id)
    return {"deleted": store.delete_profile(profile_id),
            "profile_id": profile_id,
            "note": "Completed sessions keep their binding and measurements."}


# -------------------------------------------------------------- calibration
@router.get("/{profile_id}/calibration",
            summary="Calibration status, sufficiency and gate")
def calibration_status(profile_id: str) -> dict:
    _profile_or_404(profile_id)
    try:
        return cal.status_payload(profile_id)
    except cal.CalibrationError as exc:
        raise _translate(exc) from exc


@router.get("/{profile_id}/calibration/history",
            summary="Versioned calibration history")
def calibration_history(profile_id: str) -> dict:
    _profile_or_404(profile_id)
    items = cal.history(profile_id)
    return {"profile_id": profile_id, "count": len(items), "versions": items}


@router.post("/{profile_id}/calibration/start",
             summary="Start a new calibration warm-up")
def calibration_start(profile_id: str,
                      request: CalibrationStart | None = None) -> dict:
    _profile_or_404(profile_id)
    body = request or CalibrationStart()
    try:
        return cal.start(profile_id, warmup_seconds=body.warmup_seconds,
                         min_samples=body.min_samples,
                         min_tracks=body.min_tracks, note=body.note)
    except cal.CalibrationError as exc:
        raise _translate(exc) from exc


@router.post("/{profile_id}/calibration/samples",
             summary="Add measured movement samples to the warm-up")
def calibration_samples(profile_id: str,
                        request: CalibrationSamples) -> dict:
    _profile_or_404(profile_id)
    try:
        return cal.add_samples(
            profile_id,
            [sample.model_dump() for sample in request.samples],
            observed_seconds=request.observed_seconds,
            track_ids=request.track_ids)
    except cal.CalibrationError as exc:
        raise _translate(exc) from exc


@router.post("/{profile_id}/calibration/complete",
             summary="Complete calibration when the evidence is sufficient")
def calibration_complete(profile_id: str) -> dict:
    _profile_or_404(profile_id)
    try:
        return cal.complete(profile_id)
    except cal.CalibrationError as exc:
        raise _translate(exc) from exc


@router.post("/{profile_id}/calibration/reset",
             summary="Reset calibration; earlier versions stay in history")
def calibration_reset(profile_id: str,
                      request: CalibrationReset | None = None) -> dict:
    _profile_or_404(profile_id)
    body = request or CalibrationReset()
    try:
        return cal.reset(profile_id, body.reason)
    except cal.CalibrationError as exc:
        raise _translate(exc) from exc


@router.post("/{profile_id}/calibration/import-session",
             summary="Adopt a session's calibration for this camera explicitly")
def calibration_import(profile_id: str,
                       request: CalibrationImport) -> dict:
    _profile_or_404(profile_id)
    try:
        return cal.import_session_calibration(
            profile_id, request.session_id,
            confirm_camera=request.confirm_camera, note=request.note)
    except cal.CalibrationError as exc:
        raise _translate(exc) from exc


# ------------------------------------------------------------ session binding
@session_router.get("/{session_id}/scene-profile",
                    summary="The camera profile and calibration a session ran under")
def session_scene_profile(session_id: str) -> dict:
    if repo.session_overview(session_id) is None:
        raise api_error(404, "session_not_found",
                        f"No persisted session with id {session_id!r}.")
    binding = store.session_binding(session_id)
    if binding is None:
        return {"session": session_id, "bound": False,
                "note": "This session was not run under a camera scene "
                        "profile, so no calibration gate applied to it.",
                "binding": None, "profile": None, "calibration": None}
    profile = store.get_profile(binding["profile_id"])
    return {
        "session": session_id,
        "bound": True,
        "binding": binding,
        "profile": profile.as_dict() if profile else None,
        "calibration": (cal.current_calibration(binding["profile_id"])
                        if profile else None),
    }
