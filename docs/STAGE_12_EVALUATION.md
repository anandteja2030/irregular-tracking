# Stage 12 — Evaluation and accuracy validation

A passing software test suite is not proof of AI accuracy. This stage keeps
evaluation separate from tests and reports real-world accuracy as **NOT YET
MEASURED** until verified CCTV clips exist.

## Current status

No labelled, lawfully obtained CCTV dataset is present in this repository.
`GET /api/v1/evaluation/datasets` therefore returns:

```json
{
  "configured": false,
  "accuracy_status": "NOT YET MEASURED",
  "videos": 0
}
```

The framework, annotation workflow, manifest template, metrics, error
analysis, stored run records and reports are ready. No number is invented.

## Dataset requirements

* Categories: `banking`, `college`, `restricted`, `general`.
* Conditions: `day`, `night`, `indoor`, `outdoor`, `crowded`, `sparse`,
  `occlusion`, `low_resolution`, `high_angle`, `low_angle`,
  `variable_lighting`.
* Splits: `train`, `validation`, `test`. Only `test` clips count as
  independent validation.
* Use consented, lawfully available or appropriately anonymised footage.
  Record the licence/permission and consent basis in the manifest.
* Do not tune thresholds, rules or model settings on the test split and then
  present that split as independent.

Files:

* `datasets/dataset_manifest.template.json` — copy to
  `datasets/dataset_manifest.json`.
* `datasets/annotation_instructions.md` — schema, splits, verification and
  reporting rules.
* `datasets/README.md` — layout and status.

## Annotation workflow

1. Annotate every visible object of interest with a stable `object_id`,
   `label` (`Normal`/`Anomaly`), optional `category`, optional `object_class`
   and per-frame `bbox` `[x, y, width, height]`.
2. Leave occlusion gaps; do not interpolate.
3. Two annotators verify a sample; unresolved disagreement is not test data.
4. Store one JSON document per clip and list it in the manifest.
5. Use the existing Label Studio page for per-session labels, or the
   file-based annotation format for cross-video benchmarks.

## Metrics

### Detection

* Precision, recall, F1, matched-box mean IoU.
* Per-class precision, recall, F1 and counts (`object_class` required).
* Mean average precision at the IoU threshold, from confidence-ranked
  predictions (`confidence` required). The AP uses each prediction's best
  same-class IoU; it is not a second one-to-one assignment.
* False positives and false negatives, with detailed lists.
* Class accuracy and class confusion for matched boxes.

### Tracking

* IDF1, HOTA, detection accuracy and association accuracy from
  `src/evaluation/tracking_metrics.py` (centroid trajectories).
* ID switches, track fragmentation, track coverage, mostly-tracked tracks and
  track continuity from the box-based evaluator.
* Lost tracks (coverage below 50%) with object ids.

### Anomaly

* Precision, recall, F1, false-positive rate, accuracy and confusion matrix.
* ROC-AUC when matched observations carry a continuous `anomaly_score`; a
  reason is returned when they do not.
* Event-level metrics: contiguous alert episodes per track (gap ≤ 2 frames)
  matched to GT anomaly episodes. TP/FP/FN, precision/recall/F1, duplicate
  alerts and detection delay in frames (negative means early).
* Missed anomalies and false alerts, with detailed lists.

### Error analysis

Stored per run and rendered in the report:

* missed object detections;
* false positives;
* incorrect object classes;
* lost tracks;
* ID switches;
* false anomaly alerts;
* missed anomalies;
* duplicate alerts;
* condition breakdown (lighting, occlusion, crowd, resolution, angle) when
  clips are tagged;
* processing time (frames, wall seconds, FPS) from the benchmark run.

Detailed lists are capped per bucket (200) with full counts, so a large run
does not create an unbounded record.

## Stored runs

Each run stores: run id, dataset id and name, model version (weights hash,
config hash, git commit), configuration, date, metrics, confusion matrix,
detailed errors, report path, evaluation path, predictions path, IoU
threshold, clip/frame counts, split and whether it is independent validation.

Tables: `evaluation_runs` (migration 6). Reports and JSON live under
`output/evaluation/<run_id>/`.

## Running

```bash
# CLI (real pipeline over test-split clips)
.venv/bin/python scripts/run_dataset_evaluation.py \
  --manifest datasets/dataset_manifest.json

# API
curl -X POST http://127.0.0.1:3000/api/v1/evaluation/runs \
  -H 'Content-Type: application/json' \
  -d '{"manifest_path": "datasets/dataset_manifest.json"}'
```

Endpoints:

| method | path | purpose |
|---|---|---|
| GET | `/evaluation/datasets` | readiness, categories, splits, runs, accuracy status |
| GET | `/evaluation/datasets/template` | manifest template |
| GET | `/evaluation/annotation-instructions` | annotation workflow |
| GET | `/evaluation/runs` | stored runs |
| GET | `/evaluation/runs/{id}` | one run record |
| GET | `/evaluation/runs/{id}/report` | Markdown report |
| POST | `/evaluation/runs` | run the pipeline over the test split |

A run without a test split is refused with 409 `no_test_videos`. A diagnostic
run on non-test clips is allowed only with `allow_non_test=true` and is stored
with `independent_validation: false`.

## Existing framework preserved

* Ground-truth JSON schema and loaders (`annotations.py`).
* Pipeline adapter (`adapter.py`), now also carrying class, confidence and
  fused score when the pipeline reports them.
* Box-based evaluator (`evaluation.py`) and centroid tracking metrics
  (`tracking_metrics.py`).
* JSON and Markdown reports (`report.py`), extended with the new sections.
* `scripts/benchmark_pipeline.py` and `scripts/evaluate_predictions.py` keep
  working; the new dataset runner adds stored runs.

## Limits

* No real dataset, so no real accuracy claim. The fixture in
  `tests/test_stage12_evaluation.py` is test data only.
* mAP uses best same-class IoU per prediction, not a second one-to-one
  assignment; it is documented in the report.
* Event-level matching uses the majority GT object for a predicted track and
  frame overlap; it is a practical operator-level measure, not a MOTChallenge
  event metric.
* ROC-AUC needs a continuous score and both classes; otherwise it is null with
  a reason.
* Processing delay is measured only for benchmark runs; it is not inferred.
