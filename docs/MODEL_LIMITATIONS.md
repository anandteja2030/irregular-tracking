# NEURAL COMMAND — Model Limitations

## 1. Detector

- Model: YOLOv4-tiny (OpenCV DNN, CPU backend).
- Reported classes are limited to `config.detector.classes`, which defaults
  to 12 surveillance classes: person, backpack, handbag, suitcase, umbrella,
  chair, bench, car, truck, bus, motorcycle, bicycle. Set it to `[]` to
  track every COCO class.
- The colour/contour engine used for the synthetic samples reports no
  semantic class: colour and shape only.
- No face, identity, weapon or intent is detected or reported. This system
  does not perform biometric identification.
- A missing model file is non-fatal: the run falls back to the colour/contour
  engine and `/ready` reports `available: false`.
- GPU inference is not verified in this environment; `NEURAL_YOLO_TARGET=cuda`
  falls back to CPU and reports `backend: "cpu"`.

## 2. Detection quality

- The detector is trained on COCO, not on CCTV-specific data. Performance on
  real CCTV scenes is not measured (accuracy is NOT YET MEASURED).
- Low-contrast, grey or dark objects can be missed; the live panel states
  this. Live captures add MOG2 moving-foreground detection to improve
  coverage of moving objects, but stationary low-saturation objects may still
  be missed.
- Two objects that heavily and persistently overlap can, in edge cases, swap
  IDs (intrinsic limitation of IoU/position-only matching without appearance
  features).

## 3. Tracking

- Kalman constant-velocity filter with Hungarian assignment. Tracks
  positions in pixels and px/s; no homography to real-world metres is
  applied.
- ID stability depends on detection continuity and overlap; missed
  detections can delay events by up to the configured tolerance.

## 4. Calibration and scoring

- Calibration is per run, not per camera reuse. A scene must accumulate
  enough observations before `SceneStats.ready` becomes true.
- Scores are bounded anomaly scores, never probabilities.
- Fusion weights (rule 0.45, ML 0.35, scene 0.20) are tunable defaults,
  not learned optima.
- Isolation Forest and rules are unsupervised; labels are used only by the
  evaluation surface.

## 5. Live and RTSP

- Browser webcam capture uses `getUserMedia` over HTTPS/localhost and posts
  frames to the API. It is not RTSP.
- RTSP is a probe only (`GET /api/v1/sources/rtsp`); no RTSP URL is
  admitted as a job source. RTSP capture is not hardware-verified in this
  environment.
- Live captures are process-local until stopped; an unfinished capture is
  dropped on restart, not a saved one.

## 6. Hardware and deployment

- CPU only on the Render Starter plan. No GPU verified.
- Single instance, single worker (SQLite single writer, in-process job
  registry). No horizontal scaling.
- 10 GB disk; retention and upload TTL bound storage.
