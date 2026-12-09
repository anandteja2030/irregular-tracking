"""Read-only project identity, scope and surveillance profile catalog.

Part 0 of the brief: the API states the official project name, the domain, the
four application profiles and the analytical chain with its real
implementation state. Nothing here mutates the engine.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from src.profiles import get_profile, list_profiles, project_document
from src.zones import get_meta, set_meta

router = APIRouter(tags=["project"])


@router.get("/project", summary="Project identity, scope and profile catalog")
def get_project() -> dict:
    return project_document()


@router.get("/project/profiles", summary="The four surveillance profiles")
def get_profiles() -> dict:
    profiles = [profile.as_dict() for profile in list_profiles()]
    return {"count": len(profiles), "profiles": profiles}


@router.get("/project/profiles/active",
            summary="The profile applied to new zones")
def active_profile() -> dict:
    profile_id = get_meta("active_profile")
    profile = get_profile(profile_id) if profile_id else None
    return {"active_profile": profile_id,
            "profile": profile.as_dict() if profile else None}


@router.get("/project/profiles/{profile_id}",
            summary="One surveillance profile",
            responses={404: {"description": "Unknown profile"}})
def get_profile_by_id(profile_id: str) -> dict:
    profile = get_profile(profile_id)
    if profile is None:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown surveillance profile {profile_id!r}.")
    return profile.as_dict()


@router.post("/project/profiles/{profile_id}/apply",
             summary="Apply a profile to new zone defaults",
             responses={404: {"description": "Unknown profile"}})
def apply_profile(profile_id: str) -> dict:
    """Set the active profile.

    The profile supplies dwell, severity and allowed classes when a new zone
    of a matching type is created without them. It does not draw geometry and
    does not overwrite existing zones.
    """
    profile = get_profile(profile_id)
    if profile is None:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown surveillance profile {profile_id!r}.")
    set_meta("active_profile", profile_id)
    return {"active_profile": profile_id, "profile": profile.as_dict(),
            "applied": True}
