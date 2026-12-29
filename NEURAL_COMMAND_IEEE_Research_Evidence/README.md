# NEURAL COMMAND IEEE research evidence

This folder holds the provenance and result files behind
`NEURAL_COMMAND_IEEE_Research_Paper.docx`, `.pdf`, `.tex` and
`NEURAL_COMMAND_IEEE_Overleaf.zip`.

| File | Contents |
|---|---|
| `benchmark_source_values.md` | Environment, YOLOv4-tiny inference, synthetic video processing, HTTP latency and QA results copied from the repository reports |
| `data_provenance.md` | Which paper value comes from which report, SQLite table or source file |
| `figure_descriptions.md` | All 30 paper figures with captions and provenance; Figures 1-20 are vector diagrams/plots plus 600 dpi PNG, Figures 21-30 are authentic screenshots |
| `screenshot_inventory.json` | Final paper figure number, destination file, source path and provenance for the 10 authentic screenshots |
| `reference_verification_notes.md` | Per-reference verification notes and citation checks for the 23 references |
| `paper_metrics.json` | Page, word, figure, table, equation, reference and figure-format counts |
| `anomaly_scores_anomaly_clip.csv` | 1,031 stored elevated observations for session `anomaly_clip.mp4` (frame, track, level, rule, ML, scene, fused) |
| `benchmark_yolo.csv` | Measured YOLO inference rows |
| `benchmark_video.csv` | Measured synthetic-video rows |
| `benchmark_http.csv` | Measured HTTP latency rows |
| `experiment_values.json` | Machine-readable summary of the above values and the stored calibration snapshot |

The figures use vector PDF/SVG files for all generated diagrams and plots and
600 dpi PNG versions for raster use. The 10 console screenshots are authentic
PNG captures copied unchanged from repository QA/review artifacts. The seven
tables are native editable tables in DOCX and LaTeX (booktabs rules, no vertical
grid), with the exact column sets requested for Tables I-VII.

No accuracy metric is supplied because no labelled CCTV ground truth exists in
the repository. See `NEURAL_COMMAND_IEEE_Validation_Report.md` for the full
limitations and checks.
