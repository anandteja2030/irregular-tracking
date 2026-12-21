# NEURAL COMMAND — Evaluation Guide

## 1. Status

Real-world accuracy is **NOT YET MEASURED**. No labelled CCTV footage ships
with the repository, so no detection, tracking, movement or anomaly accuracy
metric has been measured on real scenes. The evaluation framework, annotation
workflow, metrics and reporting tools are ready.

The API reports `accuracy_status: "NOT YET MEASURED"` until a verified test
split exists. A passing software test suite is not evidence of detection,
tracking or anomaly accuracy.

## 2. What is measured in software

The backend suite (477 passed) verifies engine contracts, API contracts,
persistence, security and operations. Performance measurements (FPS, latency,
memory) are recorded in `docs/PERFORMANCE_REPORT.md` and
`docs/STAGE_13_PERFORMANCE.md`. These are not accuracy metrics.

## 3. Evaluation framework

`src/evaluation/` provides a file-based benchmark:

- Ground truth is object-centric JSON (schema version 1).
- Predictions are frame-centric (`videos[].frames[].objects[]` with
  `track_id`, `bbox`, `level`, optional `category`).
- Matching is one-to-one per video/frame using IoU >= 0.5 by default.
- Metrics: detection precision/recall/F1, anomaly precision/recall/F1/FPR,
  confusion matrix, track continuity, ID switches, trajectory points.
- `scripts/benchmark_pipeline.py` runs the pipeline and evaluates without
  persisting a session.
- `scripts/evaluate_predictions.py` evaluates existing predictions.
- `scripts/run_dataset_evaluation.py` runs a whole labelled dataset and stores
  results in `evaluation_runs`.

## 4. How to evaluate on real data

1. Copy `datasets/dataset_manifest.template.json` to
   `datasets/dataset_manifest.json`.
2. Add real, lawfully obtained clips and verified annotations under
   `datasets/clips/` and `datasets/annotations/`.
3. Follow `docs/ANNOTATION_GUIDE.md` (and `datasets/annotation_instructions.md`).
4. Run `scripts/run_dataset_evaluation.py --manifest datasets/dataset_manifest.json`.
5. Report detection, tracking, movement and anomaly results separately, with
   dataset id, split, model version and date.

## 5. Rules

- Only `test`-split clips count as independent validation.
- Never tune thresholds or model settings on the test split and then present
  the same split as independent.
- If a metric is unavailable, state why; do not estimate it.
- Do not present diagnostic runs as independent validation.

## 6. Supported model classes

The detector reports only the allow-listed COCO classes in
`config.detector.classes` (default 12): person, backpack, handbag, suitcase,
umbrella, chair, bench, car, truck, bus, motorcycle, bicycle. Set the list
to `[]` to track every COCO class. The colour/contour engine reports no
semantic class (colour and shape only). No face, identity, weapon or intent
is reported. See `docs/MODEL_LIMITATIONS.md`.
