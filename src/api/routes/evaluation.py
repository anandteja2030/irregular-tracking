"""Evaluation metrics, ground-truth labels and session exports.

Labels are written only from explicit user input: one request labels every
persisted observation of the chosen tracks. Nothing is labelled automatically.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field

from config.config import load_config
from src.analysis.ground_truth import clear_labels, save_labels
from src.analysis.logger import ResultLogger
from src.api import analytics
from src.api import repository as repo
from src.api.analytics_schemas import (CoverageResponse, EvaluationResponse,
                                       TrackingEvaluationResponse)
from src.api.errors import api_error
from src.api.reports import build_report
from src.evaluation.tracking_metrics import evaluate_tracking

router = APIRouter(prefix="/sessions", tags=["evaluation"])


class LabelTracksRequest(BaseModel):
    """Label every persisted observation of the listed tracks."""

    track_ids: list[int] = Field(min_length=1, max_length=500)
    label: Literal["Normal", "Anomaly"]


class TrackingPoint(BaseModel):
    track_id: str = Field(min_length=1, max_length=80)
    frame: int = Field(ge=0)
    x: float
    y: float


class TrackingGroundTruthRequest(BaseModel):
    """Operator-supplied ground-truth centroids for one session."""

    points: list[TrackingPoint] = Field(min_length=1, max_length=200000)

_EVENT_HEADER = ["frame", "ts_utc", "track_id", "level", "fused_score",
                 "rule_score", "ml_score", "scene_score", "speed_px_s",
                 "direction_deg", "why"]
_TRACK_HEADER = ["track_id", "color", "shape", "first_frame", "last_frame",
                 "observations", "anomalies", "normal", "suspicious",
                 "irregular", "worst_level", "duration_s", "mean_speed_px_s",
                 "max_speed_px_s", "path_length_px", "straightness",
                 "directions"]


@router.get("/{session_id}/evaluation", response_model=EvaluationResponse,
            summary="Ground-truth evaluation (available vs. zero is explicit)",
            responses={404: {"description": "Unknown session"}})
def session_evaluation(session_id: str) -> dict:
    analytics.overview_or_404(analytics.validate_session_id(session_id))
    return analytics.evaluation_payload(session_id)


@router.post("/{session_id}/labels",
             summary="Store ground-truth labels for whole tracks",
             responses={404: {"description": "Unknown session or track"}})
def write_labels(session_id: str, body: LabelTracksRequest) -> dict:
    analytics.overview_or_404(analytics.validate_session_id(session_id))
    rows = repo.evaluation_observations(session_id)
    wanted = set(body.track_ids)
    labels = [{"frame_idx": row["frame"], "track_id": row["track_id"],
               "label": body.label}
              for row in rows if row["track_id"] in wanted]
    if not labels:
        raise api_error(404, "track_not_found",
                        f"Session {session_id!r} has no observations for tracks "
                        f"{sorted(wanted)}.")
    saved = save_labels(Path(load_config().paths.db), session_id, labels)
    return {"session": session_id, "saved": saved,
            "evaluation": analytics.evaluation_payload(session_id)}


@router.delete("/{session_id}/labels",
               summary="Remove every stored label for a session")
def delete_labels(session_id: str) -> dict:
    analytics.overview_or_404(analytics.validate_session_id(session_id))
    cleared = clear_labels(Path(load_config().paths.db), session_id)
    return {"session": session_id, "cleared": cleared,
            "evaluation": analytics.evaluation_payload(session_id)}


@router.get("/{session_id}/tracking-evaluation",
            response_model=TrackingEvaluationResponse,
            summary="IDF1, HOTA and identity metrics when trajectories exist",
            responses={404: {"description": "Unknown session"}})
def tracking_evaluation(
        session_id: str,
        distance_px: float = Query(default=50.0, gt=0.5, le=2000.0,
                                   description="Centroid match distance in px")
        ) -> dict:
    analytics.overview_or_404(analytics.validate_session_id(session_id))
    log = ResultLogger(load_config().paths.db, session=session_id)
    try:
        truth = log.tracking_ground_truth(session_id)
    finally:
        log.close()
    predictions = repo.all_track_points(session_id)
    result = evaluate_tracking(truth, predictions, distance_px=distance_px)
    payload = result.as_dict()
    return {"session": session_id, "reason": payload.pop("reason"), **payload}


@router.post("/{session_id}/tracking-ground-truth",
             summary="Store operator-labelled tracking trajectories",
             responses={404: {"description": "Unknown session"}})
def write_tracking_ground_truth(session_id: str,
                                body: TrackingGroundTruthRequest) -> dict:
    analytics.overview_or_404(analytics.validate_session_id(session_id))
    log = ResultLogger(load_config().paths.db, session=session_id)
    try:
        saved = log.replace_tracking_ground_truth(
            session_id, [p.model_dump() for p in body.points])
        truth = log.tracking_ground_truth(session_id)
    finally:
        log.close()
    predictions = repo.all_track_points(session_id)
    result = evaluate_tracking(truth, predictions)
    return {"session": session_id, "saved": saved,
            "evaluation": {"session": session_id, **result.as_dict()}}


@router.delete("/{session_id}/tracking-ground-truth",
               summary="Remove a session's labelled tracking trajectories")
def delete_tracking_ground_truth(session_id: str) -> dict:
    analytics.overview_or_404(analytics.validate_session_id(session_id))
    log = ResultLogger(load_config().paths.db, session=session_id)
    try:
        cleared = log.clear_tracking_ground_truth(session_id)
    finally:
        log.close()
    return {"session": session_id, "cleared": cleared}


@router.get("/{session_id}/coverage", response_model=CoverageResponse,
            summary="Frames processed, skipped, detections and tracking losses",
            responses={404: {"description": "Unknown session"}})
def session_coverage(session_id: str) -> dict:
    analytics.overview_or_404(analytics.validate_session_id(session_id))
    coverage = repo.detection_coverage(session_id)
    reason = (None if coverage is not None else
              "No coverage record is stored for this session. It may have "
              "been analysed before Stage 6, so frame coverage is unknown.")
    return {"session": session_id, "available": coverage is not None,
            "reason": reason, "coverage": coverage}


@router.get("/{session_id}/export/csv",
            summary="Session-specific CSV export (events or tracks)",
            response_class=Response,
            responses={200: {"content": {"text/csv": {}}},
                       404: {"description": "Unknown session"}})
def export_csv(session_id: str,
               dataset: Literal["events", "tracks"] = Query(default="events")) -> Response:
    analytics.overview_or_404(analytics.validate_session_id(session_id))
    if dataset == "tracks":
        header, rows = _TRACK_HEADER, repo.export_tracks(session_id)
    else:
        header, rows = _EVENT_HEADER, repo.export_events(session_id)

    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    filename = f"{session_id}_{dataset}.csv"
    return Response(
        content=buffer.getvalue(), media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Row-Count": str(len(rows)),
            "Cache-Control": "private, no-store",
        })


@router.get("/{session_id}/report",
            summary="Session markdown report",
            response_class=Response,
            responses={200: {"content": {"text/markdown": {}}},
                       404: {"description": "Unknown session"}})
def session_report(session_id: str,
                   download: bool = Query(default=False)) -> Response:
    analytics.overview_or_404(analytics.validate_session_id(session_id))
    markdown = build_report(analytics.report_payload(session_id))
    disposition = ("attachment" if download else "inline")
    return Response(
        content=markdown, media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition":
                f'{disposition}; filename="{session_id}_report.md"',
            "Cache-Control": "private, no-store",
        })
