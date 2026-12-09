"""Zone management and per-session zone events.

Zones are stored in the analysis database, so they survive an API restart and
are loaded by the next analysis run. Geometry is relative (0..1) and may be a
rectangle or a polygon.
"""
from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException

from src.api import analytics
from src.api.errors import api_error
from src.analysis.logger import ResultLogger
from config.config import load_config
from src.profiles import get_profile
from src.zones import (Zone, delete_zone, get_meta, get_zone, list_zones,
                       upsert_zone)

router = APIRouter(tags=["zones"])


def _active_profile():
    profile_id = get_meta("active_profile")
    return get_profile(profile_id) if profile_id else None


def _with_profile_defaults(data: dict) -> dict:
    """Fill missing policy from the active profile's matching zone type."""
    profile = _active_profile()
    if profile is None:
        return data
    zone_type = str(data.get("type") or data.get("zone_type") or "")
    template = next((z for z in profile.zones if z.zone_type == zone_type), None)
    if template is None:
        return data
    out = dict(data)
    out.setdefault("dwell_seconds", template.dwell_seconds)
    out.setdefault("severity", template.severity)
    out.setdefault("allowed_classes", list(template.allowed_classes))
    out.setdefault("description", template.description)
    return out


def _parse(data: dict) -> Zone:
    try:
        return Zone.from_dict(_with_profile_defaults(data))
    except (ValueError, TypeError, KeyError) as exc:
        raise api_error(422, "zone_invalid", str(exc)) from exc


@router.get("/zones", summary="Configured zones, optionally for one camera")
def get_zones(camera: str | None = None) -> dict:
    zones = [z.to_dict() for z in list_zones(camera=camera)]
    return {"count": len(zones), "zones": zones, "camera": camera,
            "active_profile": get_meta("active_profile")}


@router.post("/zones", status_code=201, summary="Create a zone",
             responses={422: {"description": "Invalid zone"}})
def create_zone(payload: dict = Body(...)) -> dict:
    zone = _parse(payload)
    if get_zone(zone.id) is not None:
        raise api_error(409, "zone_exists",
                        f"A zone with id {zone.id!r} already exists.")
    upsert_zone(zone)
    return {"zone": zone.to_dict()}


@router.put("/zones/{zone_id}", summary="Replace a zone",
            responses={404: {"description": "Unknown zone"},
                       422: {"description": "Invalid zone"}})
def update_zone(zone_id: str, payload: dict = Body(...)) -> dict:
    if get_zone(zone_id) is None:
        raise api_error(404, "zone_not_found", f"No zone {zone_id!r}.")
    data = dict(payload)
    data["id"] = zone_id
    zone = _parse(data)
    upsert_zone(zone)
    return {"zone": zone.to_dict()}


@router.delete("/zones/{zone_id}", summary="Delete a zone",
               responses={404: {"description": "Unknown zone"}})
def remove_zone(zone_id: str) -> dict:
    if not delete_zone(zone_id):
        raise api_error(404, "zone_not_found", f"No zone {zone_id!r}.")
    return {"deleted": True, "id": zone_id}


@router.get("/sessions/{session_id}/zone-events",
            summary="Zone entry, exit, dwell and repeat events",
            responses={404: {"description": "Unknown session"}})
def session_zone_events(session_id: str, limit: int = 500) -> dict:
    analytics.overview_or_404(analytics.validate_session_id(session_id))
    log = ResultLogger(load_config().paths.db, session=session_id)
    try:
        events = log.zone_events(session_id, limit=max(1, min(limit, 2000)))
    finally:
        log.close()
    return {"session": session_id, "count": len(events), "events": events}
