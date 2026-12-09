"""Operational reset: erase every tracked session and its artifacts."""
from __future__ import annotations

from fastapi import APIRouter, Query

from config.config import load_config
from src.analysis.logger import ResultLogger
from src.api.purge import purge_all
from src.core.analysis_service import delete_session

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post(
    "/reset",
    summary="Erase every persisted session and in-memory artifact",
    description=(
        "Cancels running analysis jobs and live captures, deletes every row "
        "from the analysis database, clears retained preview frames, "
        "trajectories and evidence, removes uploaded videos and empties the "
        "finished-job history. This cannot be undone."),
    responses={200: {"description": "Measured counts of everything removed"}})
def reset_everything() -> dict:
    return {"purged": purge_all()}


@router.get("/audit", summary="Recent operator actions")
def audit_log(limit: int = Query(default=100, ge=1, le=1000)) -> dict:
    log = ResultLogger(load_config().paths.db, session="__audit__")
    try:
        rows = log.audit_rows(limit)
    finally:
        log.close()
    return {"count": len(rows), "entries": rows}


@router.delete("/sessions/{session_id}",
               summary="Delete one session and every dependent row")
def delete_one_session(session_id: str) -> dict:
    removed = delete_session(load_config().paths.db, session_id)
    return {"deleted": True, "session": session_id, "removed": removed}
