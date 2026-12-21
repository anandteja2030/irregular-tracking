# Annotation instructions (Stage 12)

These instructions produce the ground truth used by
`src/evaluation/evaluation.py`. The repository contains no real footage and no
evaluation numbers. Until verified clips are added, real-world accuracy is
**NOT YET MEASURED**.

## 1. Lawful footage only

Use footage you own, have written permission to use, or that is lawfully
available and appropriately anonymised. Record the licence or permission in
the manifest. Do not collect faces, voices or identity data. This project does
not use face recognition or biometric matching, and annotations must not add
identity labels.

## 2. Dataset layout

```
datasets/
  dataset_manifest.json          # copy of the template, real entries only
  clips/                         # video files (not committed by default)
  annotations/                   # one JSON document per clip
```

Each clip is assigned to one category:

* `banking` — branch, cash hall, ATM lobby.
* `college` — campus gate, corridor, laboratory, library.
* `restricted` — perimeter, server room, equipment yard.
* `general` — lobby, corridor, loading bay, fire exit.

Tag every condition that applies: `day`, `night`, `indoor`, `outdoor`,
`crowded`, `sparse`, `occlusion`, `low_resolution`, `high_angle`, `low_angle`,
`variable_lighting`. The report groups errors by these tags, so a missing tag
hides the failure mode it describes.

## 3. Splits

Use `train`, `validation` and `test`. Only `test` clips count as independent
validation. Never tune thresholds, rules or model settings on the test split
and then present the same split as independent. If a diagnostic run uses
non-test clips, the stored run is marked `independent_validation: false`.

## 4. What to annotate

For every visible object of interest, annotate one object per real-world
entity and keep the same `object_id` across frames:

```json
{
  "schema_version": 1,
  "videos": [
    {
      "video_id": "bank_branch_01_day",
      "category": "banking",
      "conditions": ["day", "indoor", "sparse"],
      "source": "Branch 1, camera 3",
      "objects": [
        {
          "object_id": "person-1",
          "label": "Normal",
          "category": null,
          "object_class": "person",
          "frames": [
            {"frame_idx": 0, "bbox": [412.0, 180.0, 64.0, 148.0]}
          ],
          "trajectory": [
            {"frame_idx": 0, "x": 444.0, "y": 254.0}
          ]
        }
      ]
    }
  ]
}
```

Rules:

* `bbox` is `[x, y, width, height]` in pixels, top-left origin.
* Annotate every frame where the object is visible enough to identify. Do not
  interpolate across long occlusions; leave the gap.
* `label` is `Normal` or `Anomaly`. Use `Anomaly` only for behaviour that the
  operator should review, and write the reason in `category` (for example
  `loitering`, `restricted_zone`, `unusual_direction`).
* `object_class` is the real class (`person`, `car`, `truck`, `bus`,
  `motorbike`, `bicycle`, `backpack`, `handbag`, `suitcase`, `umbrella`,
  `chair`, `bench`). Leave it out when the class is not clear; do not guess.
* `trajectory` is optional and is kept for provenance.
* Do not label the same object twice in one frame.

## 5. Verification

Two people annotate a sample independently. Compare boxes and labels, resolve
disagreements against the clip, and record the verification in the manifest
notes. A clip with unresolved disagreement is not test data.

## 6. Running the evaluation

```bash
.venv/bin/python scripts/run_dataset_evaluation.py \
  --manifest datasets/dataset_manifest.json
```

The run stores the dataset id, model version, configuration, date, metrics,
confusion matrix, detailed errors and report file in `evaluation_runs`, and
writes `evaluation.json`, `report.md`, `predictions.json` and `run.json` under
`output/evaluation/<run_id>/`.

## 7. Reporting

Report detection, tracking, movement and anomaly results separately. State the
dataset id, split, model version and date. Never present a diagnostic run as
independent validation. If a metric is unavailable, say why; do not estimate
it.
