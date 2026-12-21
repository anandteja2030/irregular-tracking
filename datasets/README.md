# Evaluation datasets

This directory holds the manifest and annotation instructions for the
real-world evaluation in Stage 12. It intentionally contains **no footage and
no evaluation numbers**.

* `dataset_manifest.template.json` — copy to `dataset_manifest.json` and add
  real, lawfully obtained clips.
* `annotation_instructions.md` — annotation schema, splits, verification and
  reporting rules.
* `clips/` and `annotations/` — create these when real data is available.

Until a verified test split exists, the API reports:

```json
{"accuracy_status": "NOT YET MEASURED"}
```

The framework, annotation workflow, metrics, error analysis and stored run
records are ready. A passing software test suite is not evidence of detection,
tracking or anomaly accuracy.
