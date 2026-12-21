"""Grouped alert episodes: list, detail and human review."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Body, Query

from config.config import load_config
from src.analysis.logger import ResultLogger
from src.api import analytics
from src.api import repository as repo
from src.api.analytics_schemas import AlertItem, AlertList
from src.api.errors import api_error

router = APIRouter(prefix="/sessions", tags=["anomalies"])

ALERT_REVIEW_STATUSES = ("confirmed", "false_alert", "needs_review",
                         "resolved")


def _clean(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


@router.get("/{session_id}/alerts", response_model=AlertList,
            summary="Grouped alert episodes (one per ongoing incident)",
            responses={404: {"description": "Unknown session"},
                       422: {"description": "Invalid filter"}})
def list_alerts(
        session_id: str,
        severity: Literal["Suspicious", "Irregular"] | None = Query(
            default=None, description="Restrict to one classification"),
        status: Literal["open", "closed"] | None = Query(
            default=None, description="Episode lifecycle state"),
        review_status: Literal["unreviewed", "confirmed", "false_alert",
                              "needs_review", "resolved"] | None = Query(
            default=None, description="Human review state"),
        limit: int = Query(default=100, ge=1, le=500),
        offset: int = Query(default=0, ge=0)) -> dict:
    session = analytics.validate_session_id(session_id)
    analytics.overview_or_404(session)
    total, rows = repo.list_alerts(
        session, severity=severity, status=status,
        review_status=review_status, limit=limit, offset=offset)
    alerts = []
    for row in rows:
        payload = dict(row)
        payload.setdefault("review", None)
        payload.setdefault("review_status", "unreviewed")
        alerts.append(payload)
    return {"total": total, "count": len(alerts), "limit": limit,
            "offset": offset, "severity": severity, "status": status,
            "alerts": alerts}


@router.get("/{session_id}/alerts/{alert_id}", response_model=AlertItem,
            summary="One alert episode with measured evidence",
            responses={404: {"description": "Unknown session or alert"}})
def alert_detail(session_id: str, alert_id: str) -> dict:
    session = analytics.validate_session_id(session_id)
    analytics.overview_or_404(session)
    payload = repo.alert_event(session, alert_id)
    if payload is None:
        raise api_error(404, "alert_not_found",
                        f"Session {session!r} has no alert {alert_id!r}.")
    payload.setdefault("review", None)
    payload.setdefault("review_status", "unreviewed")
    return payload


@router.post("/{session_id}/alerts/{alert_id}/review",
             summary="Record the human decision for one alert",
             responses={404: {"description": "Unknown alert"},
                        422: {"description": "Invalid review status"}})
def review_alert(session_id: str, alert_id: str,
                 payload: dict = Body(...)) -> dict:
    session = analytics.validate_session_id(session_id)
    analytics.overview_or_404(session)
    status = str(payload.get("status") or "").strip()
    if status not in ALERT_REVIEW_STATUSES:
        raise api_error(422, "invalid_review_status",
                        "status must be one of "
                        + ", ".join(ALERT_REVIEW_STATUSES))
    note = _clean(payload.get("note"))
    reviewer = _clean(payload.get("reviewer"))
    if note is not None and len(note) > 2000:
        raise api_error(422, "review_note_too_long",
                        "note must be at most 2000 characters.")
    log = ResultLogger(load_config().paths.db, session=session)
    try:
        review = log.upsert_alert_review(session, alert_id, status, note,
                                         reviewer)
        alert = log.alert_for(session, alert_id)
    finally:
        log.close()
    if review is None or alert is None:
        raise api_error(404, "alert_not_found",
                        f"Session {session!r} has no alert {alert_id!r}.")
    return {"alert_id": alert_id,
            "review": review,
            "ai_classification": alert.get("classification"),
            "severity": alert.get("severity"),
            "alert": alert}
