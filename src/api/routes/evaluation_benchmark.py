"""Dataset registry, stored benchmark runs and report downloads (Stage 12)."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field

from config.config import PROJECT_ROOT
from src.api.errors import api_error
from src.evaluation import datasets

router = APIRouter(prefix="/evaluation", tags=["evaluation"])


class BenchmarkRequest(BaseModel):
    manifest_path: str | None = Field(
        default=None,
        description="Manifest inside the project (default datasets/dataset_manifest.json)")
    allow_non_test: bool = Field(
        default=False,
        description="Run a diagnostic on non-test clips; never independent validation")
    max_frames: int | None = Field(default=None, ge=1, le=100000)
    iou_threshold: float = Field(default=0.5, gt=0, le=1)


def _safe_manifest(value: str | None) -> Path:
    path = Path(value) if value else datasets.default_manifest_path()
    try:
        resolved = path.resolve()
    except OSError as exc:
        raise api_error(422, "invalid_manifest_path", str(exc)) from exc
    if PROJECT_ROOT.resolve() not in resolved.parents:
        raise api_error(403, "manifest_outside_project",
                        "The manifest must be inside the project directory.")
    return resolved


@router.get("/datasets", summary="Dataset readiness and accuracy status")
def dataset_status() -> dict:
    status = datasets.manifest_status()
    return {
        **status,
        "note": ("No footage is bundled. A run is refused until a manifest "
                 "with verified test-split clips exists. Accuracy is never "
                 "inferred from the software test suite."),
    }


@router.get("/datasets/template", summary="Dataset manifest template")
def dataset_template() -> dict:
    import json
    path = datasets.TEMPLATE_MANIFEST
    if not path.is_file():
        raise api_error(404, "template_missing",
                        "The dataset manifest template is not present.")
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/annotation-instructions",
            summary="Annotation workflow instructions",
            response_class=Response)
def annotation_instructions() -> Response:
    path = datasets.INSTRUCTIONS
    if not path.is_file():
        raise api_error(404, "instructions_missing",
                        "Annotation instructions are not present.")
    return Response(
        content=path.read_text(encoding="utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Cache-Control": "private, no-store"})


@router.get("/runs", summary="Stored evaluation runs")
def list_runs(dataset_id: str | None = Query(default=None, max_length=120),
              limit: int = Query(default=50, ge=1, le=200)) -> dict:
    runs = datasets.list_runs(dataset_id=dataset_id, limit=limit)
    return {"count": len(runs), "runs": runs,
            "note": ("A run is independent validation only when every clip "
                     "came from the test split.")}


@router.get("/runs/{run_id}", summary="One stored evaluation run")
def get_run(run_id: str) -> dict:
    run = datasets.get_run(run_id)
    if run is None:
        raise api_error(404, "run_not_found", f"No evaluation run {run_id!r}.")
    return {"run": run}


@router.get("/runs/{run_id}/report", summary="Stored Markdown report",
            response_class=Response)
def get_report(run_id: str) -> Response:
    run = datasets.get_run(run_id)
    if run is None:
        raise api_error(404, "run_not_found", f"No evaluation run {run_id!r}.")
    try:
        text = datasets.report_text(run)
    except datasets.DatasetError as exc:
        raise api_error(404, exc.code, exc.message) from exc
    return Response(
        content=text, media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'inline; filename="{run_id}_report.md"',
            "Cache-Control": "private, no-store",
        })


@router.post("/runs", status_code=201,
             summary="Run the pipeline over the test split and store the result")
def create_run(body: BenchmarkRequest) -> dict:
    manifest = _safe_manifest(body.manifest_path)
    try:
        record = datasets.run_benchmark(
            manifest, allow_non_test=body.allow_non_test,
            max_frames=body.max_frames, iou_threshold=body.iou_threshold)
    except datasets.DatasetError as exc:
        status = 409 if exc.code in {"no_test_videos", "no_videos"} else 422
        raise api_error(status, exc.code, exc.message) from exc
    return {"run": record}
