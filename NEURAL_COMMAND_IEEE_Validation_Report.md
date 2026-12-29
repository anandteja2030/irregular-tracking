# NEURAL COMMAND — IEEE research paper validation report

Date: 29 December 2026
Paper title: **Intelligent Irregular Object Tracking and Scene-Aware Anomaly
Detection Using Computer Vision**

## 1. Deliverables produced

| Deliverable | Path | Status |
|---|---|---|
| Editable Word paper | `NEURAL_COMMAND_IEEE_Research_Paper.docx` | Created, reopened with python-docx, 8 native table objects, 30 inline images, ZIP integrity passed |
| Final PDF | `NEURAL_COMMAND_IEEE_Research_Paper.pdf` | Created, 18 pages, rendered and visually inspected page by page after the visual redesign |
| LaTeX source | `NEURAL_COMMAND_IEEE_Research_Paper.tex` | Created, IEEEtran conference source, 23 references, 30 figures, 7 tables, 9 equations; not compiled because no TeX distribution is installed |
| Overleaf package | `NEURAL_COMMAND_IEEE_Overleaf.zip` | Created, 13.0 MB, 32 entries: TeX with `figures/` path, 20 vector figure PDFs, 10 screenshot PNGs, README; ZIP integrity passed |
| Figures | `NEURAL_COMMAND_IEEE_Figures/` (70 files: 30 PNG, 20 vector PDF, 20 SVG) | Created; all files readable |
| Research evidence | `NEURAL_COMMAND_IEEE_Research_Evidence/` | Updated; see its `README.md` |
| This report | `NEURAL_COMMAND_IEEE_Validation_Report.md` | Updated |

No source code, database row, model file, sample clip or test was modified for
the paper. The work used the repository as the source of truth, and the paper
artifacts were produced from the content model and evidence files only.

## 2. Input documents analysed

- **Reference IEEE paper** `Final_Paper_IEEE_Revised..docx` (8-page fake-review
  paper). Its organisation was followed: four-author title block, abstract and
  keywords, Roman-numbered main sections, lettered subsections, comparative
  literature table, proposed-work section with equations and module table,
  results with tables, screenshots and plots, conclusion and future work, and
  IEEE numbered references. No paragraph, result, table, claim or reference from
  the fake-review paper was copied.
- **Project knowledge transfer** `NEURAL_COMMAND_Complete_Project_Knowledge_Transfer.docx`
  (798 paragraphs, 15 tables). The critical addendum, method, database, API,
  evaluation, QA, limitations and future-scope facts were used together with a
  direct check of the repository files listed in the evidence provenance file.

## 3. Completed paper structure

- Title and four-author IEEE author block.
- Abstract: 214 words (target 180-250).
- Keywords: 8 terms.
- **I. Introduction**: background, manual monitoring limits, motion-detection
  limits, detection/tracking need, scene awareness, research problem, gap,
  proposed solution, six stated contributions.
- **II. Literature Survey**: background subtraction, deep detection, tracking,
  statistical and trajectory anomaly detection, deep and scene-aware anomaly
  detection, explainability and metrics, Table I comparative summary, research
  gap.
- **III. Proposed Work**: mathematical formulation, ten architecture/method
  figures, acquisition and preprocessing, the three detection routes,
  Kalman/Hungarian tracking with Re-ID, feature extraction, online calibration,
  three anomaly channels, fusion formula and thresholds, zone events, evidence,
  SQLite/FastAPI/React integration, Table II module overview.
- **IV. Experimentation, Analysis, and Results**: environment and input
  inventory (Table III), dataset and input description, experimental setup,
  measured processing performance (Tables IV and V, Figures 11-13), software
  testing (Table VI), accuracy and evaluation limitations, stored-data plots
  (Figures 14-20), interface evidence (Figures 21-30), Table VII qualitative
  comparison.
- **V. Conclusion and Future Work**: implemented features separated from future
  research.
- References: 23 entries, all cited in the body in first-appearance order.

Machine-readable counts are in
`NEURAL_COMMAND_IEEE_Research_Evidence/paper_metrics.json`: 18 PDF pages, 7,959
body words plus a 214-word abstract, 30 figures, 7 tables, 9 equations,
23 references, 6 top-level sections, 38 subsections and 6 sub-subsections. The
DOCX has 286 paragraphs, 8 tables (7 content tables plus the author grid),
30 inline images and 8 sections.

## 4. Reference verification

All 23 references were verified against publisher/IEEE/CVF/Springer/Elsevier/
arXiv/JMLR records. Detailed notes are in
`NEURAL_COMMAND_IEEE_Research_Evidence/reference_verification_notes.md`.

Key points:

- Every reference entry is cited at least once in the body and every in-text
  citation resolves to an entry. An automated check confirmed ascending
  first-appearance numbering from [1] to [23].
- Three newer peer-reviewed scene-aware/trajectory papers were verified and
  included: Sun & Yang (CVIU 2023), Sun & Gong (CVPR 2023), Cao et al. (IEEE
  TPAMI 2025).
- Discrepancies were handled, not hidden: YOLO9000 page ranges differ between
  IEEE and CVF records (CVF range used); YOLOv4 is cited as an arXiv preprint;
  HOTA is cited with its 2021 volume year; OpenCV and scikit-learn references
  have no journal DOI and none was invented.
- No reference is presented as an implemented component of NEURAL COMMAND unless
  it is actually used (e.g., Isolation Forest, Kalman, Hungarian, SORT-family
  association, OpenCV, scikit-learn).
- Table I now lists 14 studies using the exact requested columns: Author and
  Year, Research Method, Main Contribution, Identified Limitation.

## 5. Visual redesign completed

### 5.1 Architecture diagrams and flowcharts (Figures 1-10)

All ten diagrams were redrawn from scratch with a single publication-style
engine (`tmp/ieee/build_diagrams.py`) and exported as vector PDF and SVG plus
600 dpi PNG:

- **Fig. 1** — full-width system architecture: video input, acquisition and
  preprocessing, detection with the three labelled route boxes (YOLOv4-tiny,
  HSV colour and contour, KNN background subtraction), tracking, movement
  features, scene-aware calibration, the three parallel anomaly channels
  (Rule 0.45, Isolation Forest 0.35, Scene-relative 0.20), weighted fusion,
  classification thresholds (Normal < 0.40, Suspicious 0.40 to < 0.75,
  Irregular >= 0.75), evidence and events, SQLite, FastAPI and React dashboard.
- **Fig. 2** — acquisition and preprocessing, including the validity decision.
- **Fig. 3** — detection route selection and candidate handling for synthetic,
  uploaded and live sources.
- **Fig. 4** — tracking with Kalman prediction, two-stage association, Hungarian
  assignment, life cycle and appearance-assisted Re-ID.
- **Fig. 5** — per-observation and trajectory-level movement features.
- **Fig. 6** — scene calibration with readiness check, statistics, directional
  flow and versioned snapshot.
- **Fig. 7** — three anomaly channels, weighted fusion, classification,
  evidence and event persistence.
- **Fig. 8** — weighted fusion and classification detail.
- **Fig. 9** — end-to-end dashboard user journey.
- **Fig. 10** — SQLite, FastAPI and React integration.

Design rules applied throughout: consistent serif academic typography
(STIXGeneral), restrained five-colour palette (navy, muted blue, teal, muted
orange, grey, with rust only for irregular-state accents), aligned blocks,
orthogonal connectors, proper decision diamonds with Yes/No labels, explicit
start/end points, short labels, no overlapping text and no crossing connectors.

### 5.2 Analytical plots (Figures 11-20)

All plots were restyled with STIXGeneral serif fonts, the same restrained
palette, teal threshold rules, and a restricted trajectory colour set. Every
plot keeps its original measured values or stored SQLite values; no value was
changed. Outputs are vector PDF/SVG plus 600 dpi PNG.

### 5.3 Authentic screenshots (Figures 21-30)

The ten console screenshots are unchanged authentic repository captures. Their
paper figure numbering and provenance are in
`NEURAL_COMMAND_IEEE_Research_Evidence/screenshot_inventory.json`.

### 5.4 Tables (I-VII)

All seven tables were rebuilt with the exact requested columns and professional
booktabs styling: black text, white background with only a subtle grey tint on
Table II group rows, horizontal rules only, bold headings, aligned numeric
columns, consistent padding and no clipped or overflowing text.

| Table | Columns | Placement |
|---|---|---|
| I | Author and Year; Research Method; Main Contribution; Identified Limitation | Full page width, 14 studies |
| II | Module; Technique / Technology; Primary Function; Output | Column width, six merged group rows |
| III | Parameter; Configuration; Description | Column width |
| IV | Video; Frames; Processing FPS; Latency (ms/frame); Total Time (s) | Column width |
| V | Resolution; Input Size; Inference FPS; Latency (ms/frame); Peak Memory (MiB) | Column width; pixel unit stated in the note |
| VI | Component; Test Category; Verified Result; Status | Column width |
| VII | Evaluation Aspect; Existing Approaches; NEURAL COMMAND | Full page width |

Table V keeps the exact requested headings `Resolution` and `Input Size`; the
pixel unit is stated in its note. Every table is referenced in the body text.
Tables are native editable tables in DOCX
and LaTeX (`booktabs` with `\toprule`, `\midrule`, `\bottomrule`); the PDF
renderer draws the same rules.

## 6. Figure file map

`NEURAL_COMMAND_IEEE_Figures/` contains 70 files:

- **Figures 1-10** — paper diagrams: `fig01_system_architecture` to
  `fig10_integration`, each as `.png` (600 dpi), `.pdf` (vector) and `.svg`
  (vector).
- **Figures 11-20** — paper plots: `fig21_throughput` to `fig30_track_events`,
  each as `.png` (600 dpi), `.pdf` (vector) and `.svg` (vector).
- **Figures 21-30** — authentic screenshot PNGs: `fig11_dashboard.png` to
  `fig20_overview_alerts.png`.

The LaTeX source selects the vector `.pdf` file when one exists and uses the
screenshot `.png` otherwise. The Overleaf ZIP contains exactly those 30
referenced files in `figures/`.

### Screenshot provenance map

| Paper figure | File in Figures folder | Source in repository |
|---|---|---|
| Fig. 21 | `fig11_dashboard.png` | `stage11-dashboard.png` |
| Fig. 22 | `fig12_video_studio.png` | `artifacts/phase6/studio/review/05_complete.png` |
| Fig. 23 | `fig13_annotated_frame.png` | `artifacts/frame414-annotated.png` |
| Fig. 24 | `fig14_tracking_movement.png` | `artifacts/phase7/tracks/05_movement_and_frames.png` |
| Fig. 25 | `fig15_anomaly_center.png` | `stage9-anomalies.png` |
| Fig. 26 | `fig16_scene_intelligence.png` | `artifacts/page-scene.png` |
| Fig. 27 | `fig17_track_explorer.png` | `artifacts/page-tracks.png` |
| Fig. 28 | `fig18_event_evidence.png` | `artifacts/review-frame-evidence.png` |
| Fig. 29 | `fig19_evaluation.png` | `stage12-evaluation.png` |
| Fig. 30 | `fig20_overview_alerts.png` | `stage9-dashboard.png` |

All 30 figures are referenced in the body, all captions are numbered in document
order, and all seven tables are referenced in the body.

## 7. Experimental values checked

| Paper item | Value used | Checked against |
|---|---|---|
| Environment | Linux gVisor, Python 3.12.3, OpenCV 4.14.0, 2 logical cores | `docs/PERFORMANCE_REPORT.md` |
| Synthetic clip runs | 300 frames 26.02 FPS 11.809 s; 420 frames 22.58 FPS 18.960 s | `docs/PERFORMANCE_REPORT.md` |
| YOLO inference | 12.74 / 16.52 / 12.47 / 18.34 FPS at inputs 512 / 416 | `docs/PERFORMANCE_REPORT.md` |
| CPU/RSS | 138.5-152.9 % CPU; 517.1-523.4 MiB YOLO; 576.7/616.2 MiB clips | `docs/PERFORMANCE_REPORT.md` |
| API latency | 5.0, 5.5, 13.0, 8.4, 10.1, 31.5 ms means | `docs/PERFORMANCE_REPORT.md` |
| Tests | 477 backend, 212 frontend, 31 frontend files, 38 backend modules, typecheck 0, build success, 22 deployment, 10 restart | `docs/FINAL_QA_REPORT.md` |
| Stored anomaly run | 1,031 elevated rows; 993 Suspicious, 38 Irregular; fused 0.416-0.860; four tracks | SQLite `anomaly_evidence` for `anomaly_clip.mp4` |
| Stored calibration | p10 0.8777, p50 14.9752, p90 101.0831; W share 0.2256; 328 samples | SQLite `calibration_snapshots` |
| Stored trajectories | 373 points, 31 track identifiers | SQLite `track_points` |

The dashboard totals (1,060 observations, 29 Normal / 993 Suspicious / 38
Irregular) are quoted from the session summary and are explained as different
from the elevated-evidence row count. A discrepancy in the stored live demo data
(24 frames in `run_stats` versus 31 tracks and 231.16 s in the accumulated
calibration snapshot) is recorded in `data_provenance.md`; the paper does not
combine those two records into one claim.

## 8. Research-integrity controls applied

- **No fabricated model training.** The paper states repeatedly that YOLOv4-tiny
  COCO weights are pretrained and not trained or fine-tuned in this project.
- **No fabricated dataset.** COCO is described only as the source of the
  pretrained weights; the three clips are called synthetic demonstration/test
  inputs; uploaded videos are runtime inputs; no labelled CCTV dataset is
  claimed.
- **No fabricated accuracy.** "Real-world accuracy has not yet been measured
  because a labelled CCTV ground-truth dataset is not currently available" is
  stated in the abstract, Section IV-F and the conclusion. No precision, recall,
  F1, mAP, ROC-AUC, HOTA or IDF1 number appears for this project. A text scan
  found no copied accuracy values from the reference paper.
- **Performance separated from accuracy.** Throughput, latency, CPU and memory
  are reported with workload labels; 416 input is marked as having unmeasured
  accuracy; the 512 default is retained.
- **Exaggerated claims avoided.** No claim of perfect tracking, zero false
  alarms, crime prediction, intent, face recognition, weapon detection,
  production certification or automatic authorization is made. Scores are
  described as bounded anomaly indicators, not probabilities of crime or intent.
- **Role authorization.** The paper states that a role rule without a role source
  remains unverified and does not produce a violation.
- **Screenshots.** All ten are authentic existing captures; their source paths
  are recorded. No fake screenshot was produced in PowerPoint or an image model.

## 9. Formatting inspection

- **PDF**: US Letter, IEEE conference two-column layout, Times-style serif
  typography, full-width title and four-author block, full-width Fig. 1 and
  Tables I and VII, column-width Figures 2-30 and Tables II-VI, centered
  numbered equations, numbered captions and references, page numbers on all
  pages. All 18 pages were rendered at 100 dpi and inspected after the final
  build. Defects found and corrected during inspection included: a two-word
  orphan line under Table I; orphaned subsection and Conclusions headings at
  column bottoms; screenshots intruding before the References heading; reference
  [9] splitting across columns; crowded labels in early diagram drafts; and
  Table II header/group alignment. The final render has no clipped text,
  overlapping labels or unreadable tables; page 18 is the last page and ends
  with the complete reference list [1]-[23]. The final PDF is 18 MB.
- **DOCX**: reopened with python-docx; 286 paragraphs, 8 tables (7 content plus
  the author grid), 30 inline images, 8 sections, fixed-layout tables with
  booktabs-style borders and merged Table II group rows, page-number fields,
  no Markdown `**` residue, ZIP integrity passed. The Word file was not rendered
  in Microsoft Word or LibreOffice in this environment, so its final pagination
  in Word was not visually checked.
- **LaTeX**: complete `IEEEtran` conference source generated from the same
  content model. Environment begin/end pairs, brace counts, `\includegraphics`
  paths (30 files, all present), booktabs commands, full-width `figure*` and
  `table*` environments and 23 `\bibitem` entries were checked. It was not
  compiled because no TeX distribution (pdflatex/xelatex/latexmk/tectonic) is
  installed here.
- **Overleaf ZIP**: 32 entries (TeX, README, 30 figures under `figures/`),
  `\graphicspath{{figures/}}`, no missing image targets, `zipfile.testzip()`
  returned no error. 13.0 MB. The user should compile it once on Overleaf to
  confirm the final page breaks under the live TeX installation.

## 10. Unavailable evidence and stated limitations

1. **No labelled real CCTV ground truth** is present, so no accuracy metric is
   reported. The evaluation framework is implemented but not validated on real
   data.
2. **The application was not relaunched to capture new screenshots.** Backend
   dependencies are not fully installed in this environment (OpenCV was missing
   after the time-limited install), so the evidence uses the repository's
   existing authentic captures and stored SQLite records instead.
3. **Webcam and RTSP hardware**, GPU inference and a real Render/Vercel
   deployment were not tested; this matches the project's own QA limitations.
4. **The DOCX visual layout** could not be rendered here; only structural checks
   were possible.
5. **The LaTeX file and Overleaf ZIP** were not compiled here.
6. **The stored live-session calibration record** does not match the 24-frame
   `run_stats` window; it is reported as stored and flagged in provenance.

## 11. Final quality-control checklist

- [x] Both supplied documents were analysed.
- [x] Reference paper organisation and presentation were followed without copying content.
- [x] Actual repository implementation was inspected.
- [x] All four authors follow the approved author block supplied in the reference paper (the only author information available in this workspace).
- [x] Abstract describes NEURAL COMMAND in 214 words with no unsupported accuracy figure.
- [x] Introduction explains problem, gap, solution and six contributions.
- [x] Literature survey uses 23 verified publications.
- [x] Methodology matches the implemented code and parameters.
- [x] Pretrained YOLOv4-tiny is explained correctly; no custom training claimed.
- [x] Kalman filter and Hungarian assignment are explained correctly.
- [x] Online scene calibration and its readiness conditions are explained accurately.
- [x] Fusion equation (0.45/0.35/0.20) and thresholds (0.40/0.75) match the code.
- [x] Measured performance values are reported with their workloads.
- [x] Synthetic clips are not described as real CCTV data.
- [x] Real-world accuracy is marked NOT YET MEASURED throughout.
- [x] All ten diagrams and flowcharts were redrawn with consistent typography, palette, orthogonal arrows, decision labels and clean spacing.
- [x] Fig. 1 shows the complete required architecture from video input to React dashboard.
- [x] All seven tables were rebuilt with the exact requested columns and booktabs styling.
- [x] All generated diagrams and plots are delivered as vector PDF/SVG plus 600 dpi PNG.
- [x] Ten authentic dashboard/application screenshots are included with provenance.
- [x] Ten analytical plot figures use measured report values or SQLite records.
- [x] Every figure has a caption and is referenced in the text.
- [x] Every table is numbered and referenced in the text.
- [x] Conclusion separates implemented work from future scope.
- [x] References are verified, cited and consistently formatted in IEEE style.
- [x] Every page of the final 18-page PDF was rendered and visually inspected; remaining layout issues were corrected.
- [x] Rebuilt Overleaf ZIP contains the TeX source and all 30 referenced figure files under `figures/`.
- [x] Editable DOCX, PDF, LaTeX source, Overleaf ZIP, figures folder and evidence folder are delivered.

## 12. Author information note

The user instruction asked for approved author information "supplied
separately". No separate author sheet was present in the workspace or this chat.
The four-author block was therefore taken exactly from the supplied reference
IEEE paper (`Final_Paper_IEEE_Revised..docx`), including names, order,
affiliations, emails, phone and ORCID. No author detail was invented. The user
should confirm this block or replace it if a newer approved sheet exists.
