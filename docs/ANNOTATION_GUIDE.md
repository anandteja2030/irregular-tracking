# NEURAL COMMAND — Annotation Guide

See also `datasets/annotation_instructions.md` and
`datasets/dataset_manifest.template.json`.

## 1. Lawful footage only

Use footage you own, have written permission to use, or that is lawfully
available and appropriately anonymised. Record licence and consent in the
manifest. Do not collect faces, voices or identity data. This project does not
use face recognition or biometric matching, and annotations must not add
identity labels.

## 2. Dataset layout

```
datasets/
  dataset_manifest.json
  clips/
  annotations/
```

Each clip is assigned to one category: banking, college, restricted or
general. Tag every condition that applies (day, night, indoor, outdoor,
crowded, sparse, occlusion, low_resolution, high_angle, low_angle,
variable_lighting).

## 3. Splits

Use `train`, `validation` and `test`. Only `test` clips count as
independent validation. Never tune thresholds, rules or model settings on
the test split and then present the same split as independent.

## 4. What to annotate

For every visible object of interest, annotate one object per real-world
entity and keep the same `object_id` across frames. `bbox` is
`[x, y, width, height]` in pixels, top-left origin. Annotate every frame
where the object is visible enough to identify; do not interpolate across
long occlusions. `label` is `Normal` or `Anomaly`; use `Anomaly` only for
behaviour an operator should review and put the reason in `category`
(loitering, restricted_zone, unusual_direction). `object_class` is the real
class from the supported list; leave it out when unclear. `trajectory` is
optional and kept for provenance. Do not label the same object twice in one
frame.

## 5. Verification

Two people annotate a sample independently, compare boxes and labels,
resolve disagreements against the clip, and record verification in the
manifest. A clip with unresolved disagreement is not test data.

## 6. Running the evaluation

```
.venv/bin/python scripts/run_dataset_evaluation.py \
  --manifest datasets/dataset_manifest.json
```

The run stores dataset id, model version, configuration, date, metrics,
confusion matrix, detailed errors and report file in `evaluation_runs`, and
writes `evaluation.json`, `report.md`, `predictions.json` and `run.json`
under `output/evaluation/<run_id>/`.

## 7. Reporting

Report detection, tracking, movement and anomaly results separately. State
dataset id, split, model version and date. Never present a diagnostic run as
independent validation. If a metric is unavailable, say why; do not estimate
it.
