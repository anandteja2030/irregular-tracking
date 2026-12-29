# Data provenance

## 1. Performance and test values

| Paper item | Value | Source |
|---|---|---|
| Table III parameters | Host, runtime, detector, tracking/Re-ID, calibration and scoring settings; Linux gVisor, Python 3.12.3, OpenCV 4.14.0, 2 logical cores | `docs/PERFORMANCE_REPORT.md`, `config/config.py` |
| Table IV synthetic processing | 26.02 / 22.58 FPS; 300 / 420 frames; 11.809 / 18.960 s | `docs/PERFORMANCE_REPORT.md` |
| Table V YOLO inference | 12.74 / 16.52 / 12.47 / 18.34 FPS; latency and peak memory | `docs/PERFORMANCE_REPORT.md` |
| Figures 12 and 13 | FPS, latency, CPU and RSS values | Same report; copied to CSV files in this folder |
| Table VI testing | 477 backend, 212 frontend, 22 deployment, 10 restart | `docs/FINAL_QA_REPORT.md` |
| API latency paragraph | 5.0 to 31.5 ms means | `docs/PERFORMANCE_REPORT.md` |

No benchmark value in the paper was estimated, extrapolated or generated.

## 2. Database-derived values and plots

Database: `data/app_data.db` (SQLite, schema version 8).

### anomaly_clip.mp4 session

- `anomaly_evidence`: 1,031 rows for session `anomaly_clip.mp4`, frames 3-419,
  tracks 0, 1, 2, 3.
- Stored levels: 993 Suspicious, 38 Irregular (this table holds elevated rows).
- Fused score range: 0.416 to 0.860.
- Per-track elevated counts: track 0: 405 (393 Suspicious, 12 Irregular);
  track 1: 406 (406 Suspicious, 0 Irregular); track 2: 46 (45 Suspicious,
  1 Irregular); track 3: 174 (149 Suspicious, 25 Irregular).
- Source CSV: `anomaly_scores_anomaly_clip.csv` (one row per stored elevated
  observation, with frame, track, level, rule, ML, scene and fused scores).
- The dashboard screenshot for the same run reports 1,060 total observations
  (29 Normal, 993 Suspicious, 38 Irregular). The 29 Normal observations are
  from the full observation stream, not from the elevated-evidence table.

### Live session `live_20261217_042509_5b03ca` (stored calibration snapshot)

- `run_stats`: 24 frames, 1280x720, 1.065 fps, wall 42.01 s, source "live camera".
- `track_points`: 373 rows across 31 distinct track identifiers.
- `track_summaries`: 23 rows for the same session.
- `calibration_snapshots` (nested `calibration`): n_samples 328, n_tracks 31,
  observed_seconds 231.16, ready true, speed_p10 0.8777, speed_p50 14.9752,
  speed_p90 101.0831, speed_mean 42.2906, speed_std 82.2194,
  moving_fraction 0.8794, direction_hist {E 0.1372, N 0.1463, NE 0.1280,
  NW 0.1494, S 0.0945, SE 0.0823, SW 0.0366, W 0.2256}, dominant W with
  flow_share 0.2256.
- Note: the calibration snapshot contains more observed seconds and tracks than
  the single run_stats row. It is the accumulated live-session record written at
  stop. The paper quotes the stored snapshot as stored and does not combine it
  with the 24-frame run row.

Plots using these values: Figures 14, 15, 16, 17, 18, 19 and 20 in the paper
(machine files `fig24_score_distribution` to `fig30_track_events`).

## 3. Figure files and screenshots

Figures 1-10 (architecture and flowcharts) are original vector drawings built
from the implemented module flow and code parameters. Figures 11-20
(analytical plots) are vector plots built only from the measured report values
and SQLite records listed above. Each generated figure exists as a vector PDF,
a vector SVG and a 600 dpi PNG in `NEURAL_COMMAND_IEEE_Figures/`; the LaTeX
source and the Overleaf ZIP use the vector PDF versions.

Ten authentic captures were copied unchanged from the repository. No screenshot
was created, staged, retouched or generated with an image model. Exact mapping
is in `screenshot_inventory.json` and `figure_descriptions.md`.

## 4. Code facts quoted in the paper

Verified directly in the repository before writing:

- `config/config.py`: detector classes and thresholds, colour ranges, tracking,
  calibration and anomaly parameters.
- `src/video/object_detector.py`: YOLOv4-tiny loading and input 512.
- `src/tracking/kalman.py`, `src/tracking/track_manager.py`: state order, cost,
  two-stage gates, life cycle, Re-ID thresholds.
- `src/analysis/features.py`, `src/analysis/calibration.py`: features, readiness
  gate, SceneStats and scene-relative score increments.
- `src/anomaly/rules.py`, `src/anomaly/isolation.py`, `src/anomaly/fusion.py`:
  rules, forest parameters and fusion weights/thresholds.
- `src/pipeline.py`: KNN background subtractor on live paths.
- `docs/EVALUATION_GUIDE.md` and `docs/MODEL_LIMITATIONS.md`: evaluation status
  and limitations.

## 5. Claims not made

No detection, tracking or anomaly accuracy metric is reported. No labelled CCTV
dataset is claimed. COCO is identified only as the pretrained detector's source
dataset. The synthetic clips are identified as synthetic demonstration and test
inputs. No custom training or fine-tuning is claimed.
