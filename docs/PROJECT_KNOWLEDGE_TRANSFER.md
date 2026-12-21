# NEURAL COMMAND — Complete Project Knowledge Transfer

**Project:** Intelligent Irregular Object Tracking and Scene-Aware Anomaly Detection Using Computer Vision  
**System name:** NEURAL COMMAND  
**Document date:** 18 December 2026  
**Audience:** Project owner, project guide, internal and external examiners

> **How to read this document.** This document is based on the repository code, database, tests, reports, sample media, presentation files and git history. The code is the source of truth. Where the old slides and the code disagree, this document follows the code and states the difference. Nothing in this document is a claim of measured accuracy. The repository itself says real-world accuracy is **NOT YET MEASURED**.

---

## Audit, coverage report and progress tracker

### Files and folders inspected

| Area | Inspected | Evidence |
|---|---|---|
| Backend engine | `src/pipeline.py`, `src/video/*`, `src/tracking/*`, `src/analysis/*`, `src/anomaly/*`, `src/scenes/*`, `src/zones/*`, `src/evaluation/*`, `src/core/analysis_service.py` | Read key code paths and function lists |
| API | `src/api/main.py`, all route modules under `src/api/routes/`, `jobs.py`, `live.py`, `rtsp.py`, `uploads.py`, `analytics.py`, `analytics_schemas.py`, `auth/*` | Route decorators extracted by AST; route logic checked |
| Frontend | `frontend/src/App.tsx`, `app/navigation.ts`, all 12 pages, all components and library modules | Routes, headings, API client and UI components checked |
| Database | `data/app_data.db`, `src/analysis/logger.py`, migrations | Actual tables and columns read from SQLite |
| Tests | `tests/**`, `frontend/src/**/*.test.*` | 38 backend test files and 31 frontend test files exist |
| Config and dependencies | `config/config.py`, `requirements.txt`, `requirements-api.txt`, `frontend/package.json`, `vite.config.ts`, `.env.example` | Read |
| Sample media and models | `samples/*`, `models/*`, `datasets/*` | File listing and generator script read |
| Documentation | `README.md`, `docs/*.md`, `CHANGELOG.md` | Read final reports, scope, evaluation, performance, QA, architecture |
| Presentation | `Project Presentation Updated.pptx`, `deliverables/presentation/main.tex`, `deliverables/presentation_v3/NEURAL_COMMAND_Review1.pptx` | Slide text extracted |
| Git history | `git log` | Recent 50+ commits inspected |

### Progress tracker

| Item | State |
|---|---|
| Parts 1–20 and critical addendum | Completed in this document |
| Folders inspected | `src`, `frontend/src`, `tests`, `config`, `scripts`, `docs`, `datasets`, `models`, `samples`, `data`, `deliverables` |
| Unverified information | Real-CCTV accuracy is not measured. Live webcam and RTSP hardware were not tested on physical devices here. GPU inference is not verified. Real Vercel/Render deployment is not performed. |
| Missing documentation | No labelled real CCTV dataset or verified ground-truth annotations ship with the repository. |
| Source code changes | None. This task only inspects and documents. A dedicated slide was added to the existing presentation deck as requested. |

---

## CRITICAL ADDENDUM — Datasets, Model Training, Pretrained Model and Actual Detection Mechanism

### 1. Direct answers

**Does this project train its own model? No.**  
No training script, optimizer, loss function, epoch loop, training log, train/validation/test split, checkpoint, or fine-tuning code exists for a learned object detector or anomaly classifier. `scikit-learn` is used, but only for **Isolation Forest**, which is fitted online at run time on motion features. This is not neural-network training and it is not trained on a labelled dataset.

**Does it use a pretrained model? Yes, for real-camera object naming.**  
The project uses **YOLOv4-tiny**, trained on the COCO dataset (80 object classes), through OpenCV's DNN module. The repository contains:

- `models/yolov4-tiny.weights` (about 24 MB)
- `models/yolov4-tiny.cfg`
- `models/coco.names` (80 class names)

`src/video/object_detector.py::YoloObjectDetector` loads these files with `cv2.dnn.readNetFromDarknet`. The model runs on CPU by default. The project does **not** train or fine-tune this model. It filters the model output to a 12-class surveillance allow-list in `config/config.py::DetectorConfig.classes`: person, backpack, handbag, suitcase, umbrella, chair, bench, car, truck, bus, motorbike, bicycle.

**Does it use traditional computer vision? Yes.**  
`src/video/detection.py` implements HSV colour thresholding, contour detection, and shape classification. `src/video/preprocessing.py` uses Gaussian blur, HSV/gray conversion, morphological opening, and connected-component cleanup. Live and RTSP streams add background subtraction with OpenCV KNN (`cv2.createBackgroundSubtractorKNN`) and colour/motion candidate merging.

**Does it use statistical / rule-based anomaly detection? Yes.**  
`src/anomaly/rules.py` has interpretable threshold rules. `src/anomaly/isolation.py` uses Isolation Forest on speed, heading change and acceleration. `src/anomaly/fusion.py` combines rule score, ML score and scene-relative score.

**How are final results generated?**  
By **frame-by-frame analysis of a recorded video, uploaded video, live webcam frames or RTSP frames**, using a combination of:

1. Pretrained YOLOv4-tiny COCO detection (when available and when the source contains recognizable objects),
2. HSV colour + contour shape detection for synthetic samples and fallback candidates,
3. KNN moving-foreground detection on live/RTSP streams,
4. Kalman filter + Hungarian assignment tracking with appearance re-identification,
5. Movement feature extraction and per-run scene calibration,
6. Rule checks + Isolation Forest + scene-relative statistical scoring,
7. Typed zone/event rules and structured evidence,
8. SQLite persistence, FastAPI responses and React console display.

**Is the application "real-time"?**  
It supports **live frame-by-frame webcam/RTSP analysis** and also **recorded video processing**. Recorded uploads are processed as a background job and are not live camera detection. The measured Stage 13 performance report shows about 12.5 inference FPS for YOLOv4-tiny at 512 input on 1280×720 on a 2-core CPU VM, and about 22.6 processed FPS for the synthetic colour/contour clip. "Real-time" should therefore be explained carefully: the pipeline is streaming-capable and live capture is implemented, but frame rate depends on hardware and detector input size.

**Does the system learn normal behaviour?**  
Yes, but **not by training a neural network**. `ScenarioCalibrator` observes the current run and builds a statistical baseline: speed percentiles (p10, p50, p90), mean, standard deviation, direction histogram in 8 octants, dominant flow directions and moving fraction. Calibration is ready after at least 2 distinct tracks, at least 12.0 observed seconds and at least 30 movement samples. The baseline is saved as a versioned JSON snapshot in `calibration_snapshots`. Separately, `Scene Profiles` stores camera-level calibration records that can be built from samples or imported from a session.

### 2. Datasets used

| Dataset | Role in this repository | Evidence |
|---|---|---|
| COCO (80 classes) | Source of pretrained YOLOv4-tiny weights only. Not present as images in this repo. | `models/coco.names`, `docs/FINAL_IMPLEMENTATION_BASELINE.md` |
| Bundled synthetic samples `normal_traffic.mp4`, `anomaly_clip.mp4`, `tiny_noise.mp4` | Demonstration and software-test inputs. Generated by `scripts/generate_samples.py` with drawn coloured shapes. They are **not** a training dataset. | `samples/`, `scripts/generate_samples.py` |
| Real labelled CCTV dataset | **Not present.** `datasets/` has only README, annotation instructions and manifest template. | `datasets/README.md` |
| User-uploaded videos | Runtime analysis input. Not stored as a training set. | `src/api/uploads.py`, `src/core/analysis_service.py` |

### 3. Comparison table

| Technical question | Actual implementation | Evidence/source file |
|---|---|---|
| Dataset used for training | None for a custom model. COCO is the original training set of the pretrained YOLOv4-tiny weights. | `models/`, `src/video/object_detector.py` |
| Dataset used for testing | Three synthetic sample clips generated locally. No real labelled test split ships. | `samples/`, `scripts/generate_samples.py`, `datasets/README.md` |
| Custom model trained? | No | No training code in repository |
| Pretrained model used? | Yes: YOLOv4-tiny COCO via OpenCV DNN | `models/yolov4-tiny.*`, `src/video/object_detector.py` |
| Fine-tuning performed? | No | No fine-tuning code or checkpoints |
| Object detection technique | YOLOv4-tiny DNN on real footage; HSV colour segmentation + contour shape classification on synthetic/fallback footage; KNN background subtraction on live/RTSP | `src/video/object_detector.py`, `src/video/detection.py`, `src/pipeline.py` |
| Object tracking algorithm | Constant-velocity Kalman filter + Hungarian assignment, two-stage confident/weak association, appearance histogram re-identification | `src/tracking/kalman.py`, `src/tracking/track_manager.py` |
| Tracking library | `scipy.optimize.linear_sum_assignment` for assignment; custom NumPy Kalman filter; OpenCV histograms | `src/tracking/*` |
| Anomaly detection technique | Rules + Isolation Forest + scene-relative percentile/flow scoring, weighted fusion | `src/anomaly/rules.py`, `src/anomaly/isolation.py`, `src/anomaly/fusion.py` |
| Scene calibration method | Online percentile/flow baseline per run; optional camera scene profiles with persisted calibration versions | `src/analysis/calibration.py`, `src/scenes/*` |
| Training pipeline available? | No | No training scripts |
| Model weights available? | Yes, YOLOv4-tiny files in `models/` | `models/` |
| Uploaded video supported? | Yes: sample or uploaded video through job API | `src/api/routes/jobs.py`, `src/api/routes/videos.py` |
| Live camera supported? | Yes: browser webcam via `/live` and RTSP capture via `/rtsp` | `src/api/live.py`, `src/api/rtsp.py`, `frontend/src/components/LiveCameraPanel.tsx` |
| Frame-by-frame analysis? | Yes | `src/pipeline.py::TrackingPipeline.process_frame` |
| Real-time processing verified? | Live capture path exists; hardware webcam/RTSP not verified in this environment. Measured CPU throughput is in `docs/PERFORMANCE_REPORT.md`. | `docs/FINAL_IMPLEMENTATION_BASELINE.md` |
| Final results generation mechanism | Traditional CV + pretrained YOLO + Kalman/Hungarian tracking + statistical/rule anomaly fusion + zone events, persisted to SQLite | `src/pipeline.py`, `src/core/analysis_service.py`, `src/analysis/logger.py` |

### 4. Actual frame-to-result mechanism

1. **Source:** bundled sample, uploaded video, browser webcam frame or RTSP frame.
2. **Decode:** OpenCV reads frames; upload is validated by extension, MIME, magic bytes, container match and real decode.
3. **Preprocess:** Gaussian blur (kernel 5), HSV conversion, grayscale conversion, optional colour mask cleaning (morphological opening + small-blob removal).
4. **Detect:** real footage uses YOLOv4-tiny at 512×512 input, 0.15 uncertain floor, 0.25 named-class confidence, NMS IoU 0.45, max 40 boxes; weak detections become "uncertain" with no class name. Synthetic samples use the colour/contour engine. Live/RTSP adds KNN motion candidates and merges them with detector boxes. Colour ranges are in `ColorDetectionConfig.ranges`.
5. **Appearance:** each detection gets a 12-bin HSV histogram (8 hue + 4 saturation) for association and re-identification.
6. **Track:** Kalman predicts each box; Hungarian cost = centroid distance − 20×IoU + appearance distance weight; gate 120 px; tracks confirm after 3 hits in file runs, 2 in live; coast up to 12 frames; tracks keep up to 400 trajectory positions.
7. **Movement:** `TrackFeatureExtractor` computes speed, bearing, acceleration and heading change; `TrackMovementAnalyzer` adds smoothed speed/heading, stops, turns, repeated paths, back-and-forth, circular motion, loitering, proximity, group movement and disappearance reason.
8. **Calibrate:** `ScenarioCalibrator` learns speed percentiles and flow octants; scores frame objects before updating calibration with that frame.
9. **Score:** rule engine, Isolation Forest and scene-relative score; fusion score = 0.45×rule + 0.35×ML + 0.20×scene; Normal < 0.40, Suspicious 0.40–0.75, Irregular ≥ 0.75.
10. **Zones:** typed zone lifecycle emits entry/exit/dwell/repeat events; rules create zone access/dwell violation evidence.
11. **Annotate and persist:** boxes, IDs, trails, headings, level and calibration badge are drawn; observations, tracks, points, calibration snapshot, evidence, alerts and reviews are stored in SQLite.
12. **Show:** FastAPI serves session, tracks, anomalies, scene, evaluation, media and report endpoints; React console renders tables, SVG charts, trajectories, video frames and reports.

### 5. What is NOT implemented

- No custom trained deep-learning anomaly detector (no AutoEncoder, GAN, LSTM, 3D-CNN, Vision Transformer or vision-language model in the application).
- No model training or fine-tuning pipeline.
- No labelled real CCTV accuracy result.
- No object class for colour-detection tracks (they report colour and shape, not semantic class).
- No face recognition, person identity, weapon detection or intent detection.
- No automatic staff authorization source for role-based zone rules; role rules stay `role_not_verified`.
- RTSP is not used as a job source, but a separate RTSP capture path exists. The legacy probe endpoint exists too.
- PostgreSQL is intentionally refused; only SQLite is supported.
- Per-camera calibration reuse is partial: scene profiles and calibration are stored, but a session binds to a camera profile and gate; live per-run calibration is still per run.

---

# PART 1: COMPLETE PROJECT INTRODUCTION

## 1.1 What exactly is this project?

**NEURAL COMMAND** is an intelligent CCTV video-analysis system. It reads video, detects visible objects, tracks each object across frames with a stable ID, measures movement, learns the normal movement pattern of the current scene, and reports unusual movement or configured zone violations with an explanation for human review.

Key terms:

- **Computer Vision:** a field of computing where a program extracts information from images or video. In this project, OpenCV reads frames, converts colour spaces, detects shapes and boxes, and draws annotations.
- **Object Detection:** finding where an object is in a frame. The system outputs a bounding box `(x, y, w, h)`, centroid, optional class and confidence. Example: YOLOv4-tiny outputs `person` or `car`; colour detection outputs a red rectangle or blue circle.
- **Object Tracking:** keeping the same identity for an object across frames. The system predicts the next position with a Kalman filter and matches it to a new detection with the Hungarian algorithm.
- **Object Tracking vs Detection:** detection answers "what is here now?"; tracking answers "is this the same object as before?".
- **Track ID:** an integer given to a track when it starts (`track_id`). It stays with the track until the track dies or is recovered by re-identification.
- **Trajectory:** the ordered history of a track's centroid positions `(frame_idx, x, y)`. The tracker keeps up to 400 positions per track; the database stores track points.
- **Normal Movement:** movement that agrees with the learned baseline of the current scene and does not trigger strong rule/ML signals. The baseline is statistical, not a fixed universal rule.
- **Irregular Movement:** a high fused anomaly score (≥ 0.75) produced by rules, Isolation Forest or scene deviation. It is a review signal, not proof of crime or intent.
- **Suspicious Movement:** a middle band (0.40–0.75). It is weaker than Irregular.
- **Scene Awareness:** using information about the current scene (speed distribution, dominant flow direction, configured zones, scene profile, calibration status) while scoring an object.
- **Scene Calibration:** observing the current run's movement for a warm-up window and learning speed percentiles and direction histogram. The system also supports camera-bound scene profiles with explicit calibration records.
- **Trajectory Analysis:** computing path length, net displacement, straightness, dwell, turns, revisit ratio, circularity and other path statistics.
- **Anomaly Detection:** finding observations that differ from expected normal behaviour. Here it combines interpretable rules, Isolation Forest and scene-relative comparison.

The actual chain is: **video → preprocess → detect (YOLO or color/contour or motion) → track (Kalman + Hungarian) → movement features → scene calibration → rule + ML + scene scoring → zones/evidence → SQLite/API → console.**

## 1.2 Why was this project developed?

Traditional CCTV depends on a human watching screens continuously. Humans become tired, miss events, and cannot watch many cameras at once. Simple motion detection triggers on trees, light changes and shadows. Fixed speed thresholds fail when camera height, lens or scene changes. Detecting objects alone does not tell whether their movement is normal. An anomaly score without a reason is hard for an operator to trust or review.

This project tries to solve these practical problems:

- Detect and track objects automatically.
- Measure motion in pixels and seconds instead of guessing.
- Learn a scene-specific baseline automatically during the run.
- Compare each object with the scene's own speed envelope and dominant flow.
- Combine multiple evidence channels instead of relying on one threshold.
- Explain each flagged event with measured values.
- Provide an operator console, database persistence, evaluation tools and review workflow.
- Run on ordinary CPU hardware without a GPU or paid API.

## 1.3 Problem statement

**Existing problem:** manual CCTV monitoring is slow and inconsistent; fixed-rule analytics do not adapt to new scenes and produce either many false alarms or missed events.

**Research problem:** how can a surveillance system learn normal movement from a scene itself, compare each object with its own history and the scene's flow, and produce an explainable anomaly verdict without a labelled anomaly dataset?

**Technical challenges:** reliable low-cost detection on real footage, stable identity across frames and short occlusions, meaningful motion measurement in pixel units, online calibration with limited warm-up data, combining different score channels without hiding false positives, and storing/displaying evidence safely.

**Research gap:** many deep video anomaly detectors need large labelled datasets and GPU resources and often give only a score or frame-level flag. Many rule systems use fixed global thresholds. This project does not claim to solve all of these. It provides an open, CPU-friendly, explainable, scene-calibrated engineering implementation and an evaluation framework for future labelled measurement.

**Proposed solution:** the implemented multi-stage pipeline described in this document.

**Expected results:** an end-to-end working system that detects, tracks, calibrates, scores, explains, persists and exports results; real-world accuracy remains **NOT YET MEASURED** until labelled CCTV data is added.

## 1.4 Project objectives

Primary objectives implemented:

1. Detect objects from video using a pretrained COCO detector where appropriate and colour/contour/motion candidates otherwise.
2. Track objects with stable IDs using Kalman filtering and Hungarian assignment.
3. Measure movement features: speed, direction, acceleration, heading change, path statistics, stops, turns, dwell, proximity and group behaviour.
4. Learn scene behaviour online and support camera-bound scene profiles and calibration.
5. Detect irregular/suspicious movement with rules, Isolation Forest and scene-relative scoring.
6. Explain detections in human-readable text with measured values.
7. Persist results in SQLite, expose a FastAPI service, and provide a React console with evaluation and exports.
8. Add typed zones, event lifecycles, evidence, alert episodes and human review.
9. Provide authentication, role-based access, audit, retention, backup, monitoring, tests and deployment configuration.

Secondary/operational objectives implemented: upload validation, job queue and progress WebSocket, live webcam capture, RTSP capture/probe support, media previews, scene profiles, camera registry, dataset evaluation framework and reports.

## 1.5 Real-world applications

**Supported now (software capability):** smart surveillance of recorded video and live webcam/RTSP streams; campus/banking/restricted/general-security scene presets; zone entry, dwell and access-rule checks; operator review of alerts; session comparison and report export.

**Needs additional deployment/validation:** large multi-camera control rooms, airport/railway/industrial integration, traffic monitoring at scale, 24×7 production CCTV with real hardware, edge boxes, automatic margin/person authorization, and legal/regulatory deployment. These are potential uses, not claims of production certification.

## 1.6 Project beneficiaries

Security operators (fewer screens to watch, evidence-backed alerts), security managers (audit trail and reports), campus/bank/facility administrators (configurable zone policies), researchers/students (open pipeline and evaluation framework), and system integrators (REST API, WebSocket progress, Docker/Render configuration).

## 1.7 Actual project contribution

The honest contribution is an integrated, working, CPU-oriented surveillance analytics stack that combines pretrained object naming, classical CV fallback, multi-object tracking with appearance re-identification, online scene calibration, three-channel explainable scoring, typed zones/evidence/review, persistent SQLite storage, a FastAPI service and a React console. It is not the first system of its kind. Its value is the integration and the explicit evidence/honesty rules: missing data is null, accuracy is not invented, and scores are anomaly scores rather than probabilities.

---

# PART 2: EXISTING SYSTEMS AND COMPLETE LITERATURE SURVEY

## 2.1 Historical development

1. **Traditional CCTV:** analogue/digital cameras with human operators. No automated semantics.
2. **Motion detection / background subtraction:** compare frames or learn per-pixel background (for example Stauffer & Grimson's Gaussian mixture model). Good for change, poor at identity and semantics.
3. **Object detection:** learn/recognise object classes. Classical features + boosted cascades (Viola–Jones 2001) and later CNN detectors such as YOLO/SSD. The current project uses the pretrained YOLOv4-tiny COCO detector via OpenCV DNN.
4. **Object tracking:** associate detections over time. SORT/DeepSORT use Kalman filters and assignment (DeepSORT adds learned appearance). This project uses Kalman + Hungarian + handcrafted HSV appearance histogram.
5. **Machine-learning anomaly detection:** unsupervised models such as Isolation Forest (Liu et al. 2008) score outlier features. This project fits Isolation Forest online on speed/heading/acceleration per run.
6. **Deep-learning video anomaly detection:** AutoEncoders, GANs, 3D-CNNs, two-stream networks, LSTMs, transformers, trajectory predictors and vision-language models. The project does not implement these.
7. **Scene-aware surveillance:** uses camera calibration, zones, homography or scene context. This project uses statistically learned scene baselines, flow histograms and typed zones; it does not compute physical world metres or camera homography.
8. **Modern intelligent video analytics:** combines detection, tracking, rules, ML, storage, review UI and alerts. This project belongs to this engineering category.

## 2.2 Verified research papers

The following citations were verified during this audit. Each entry states the actual research and its limits.

| # | Paper | Authors / Year / Venue / Link | Problem & method | Limits / research gap relevant here |
|---|---|---|---|---|
| 1 | Track Any Anomalous Object: A Granular Video Anomaly Detection Pipeline | Yuzhi Huang et al., CVPR 2025, DOI 10.1109/CVPR52734.2025.00812, https://openaccess.thecvf.com/content/CVPR2025/html/Huang_Track_Any_Anomalous_ObjectA_Granular_Video_Anomaly_Detection_Pipeline_CVPR_2025_paper.html | Object-level localization, prompts, segmentation and tracking to produce granular anomaly masks/tracks. | Relies on detection/segmentation quality and learned components; not a lightweight CPU rule/scene-calibration pipeline. |
| 2 | Odd-One-Out: Anomaly Detection by Comparing with Neighbors | Ankan Bhunia, Changjian Li, Hakan Bilen, CVPR 2025, DOI 10.1109/CVPR52734.2025.01899, https://openaccess.thecvf.com/content/CVPR2025/html/Bhunia_Odd-One-Out_Anomaly_Detection_by_Comparing_with_Neighbors_CVPR_2025_paper.html | Compare object-centric 3D representations across a multi-view posed scene; benchmarks ToysAD-8K and PartsAD-15K. | Multi-view static-object setting, not single-camera temporal motion; closes the conceptual idea of neighbour comparison only. |
| 3 | VERA: Explainable Video Anomaly Detection via Verbalized Learning of Vision-Language Models | Muchao Ye, Weiyang Liu, Pan He, CVPR 2025, DOI 10.1109/CVPR52734.2025.00811, https://openaccess.thecvf.com/content/CVPR2025/html/Ye_VERA_Explainable_Video_Anomaly_Detection_via_Verbalized_Learning_of_Vision-Language_CVPR_2025_paper.html | Learns guiding questions through VLM verbal interaction using coarse labels to score video segments/frames with explanations. | Needs VLM resources and coarse labelled training data. This project has no VLM and no labelled anomaly training. |
| 4 | Anomaly Detection in Crowd Scenes via Cross Trajectories | Murat Akpulat, Murat Ekinci, Applied Intelligence 55, 525 (2025), DOI 10.1007/s10489-025-06338-z, https://link.springer.com/article/10.1007/s10489-025-06338-z | Motion clusters, finite-time braid entropy and motion-vector features for local/global crowd anomaly detection on UMN, UCSD and UCF-Crime. | Crowd/trajectory-specific and evaluated on those benchmarks; this project has per-object rules and scene flow, not braid entropy. |
| 5 | C2Net: Content-Dependent and -Independent Cross-Attention Network for Anomaly Detection in Videos | Jiafei Liang et al., Applied Intelligence 54(2), 1980–1996 (2024), DOI 10.1007/s10489-023-05252-6 | Cross-attention fusion of content-dependent and content-independent information with Siamese subnetworks. | Deep learned model needing training; no Kalman/Hungarian tracker or scene calibration. |
| 6 | Appearance-Motion Heterogeneous Networks for Video Anomaly Detection | Hongjun Li, Xiaohu Sun, Mingyi Chen, Multimedia Tools and Applications 83, 44023–44045 (2024), DOI 10.1007/s11042-023-17382-7 | Unsupervised spatial autoencoder + temporal U-Net + key-value network for appearance/motion normality; evaluated on UCSD Ped2, Avenue, ShanghaiTech. | Deep and data-hungry; not verified outside its reported benchmarks. |
| 7 | An Exploratory Study on Human-Centric Video Anomaly Detection through Variational Autoencoders and Trajectory Prediction | Ghazal Alinezhad Noghre, Armin Danesh Pazho, Hamed Tabkhi, WACV 2024 Workshops, pp. 995–1004, DOI 10.1109/WACVW60836.2024.00109, https://openaccess.thecvf.com/content/WACV2024W/ASTAD/html/Noghre_An_Exploratory_Study_on_Human-Centric_Video_Anomaly_Detection_Through_Variational_WACV_2024_paper.html | Human-pose VAE plus trajectory-prediction branch for pose-based anomaly detection. | Human-pose centric; cannot cover non-human or pose-unobservable anomalies. |
| 8 | Real-World Anomaly Detection in Surveillance Videos | Waqas Sultani, Chen Chen, Mubarak Shah, CVPR 2018, DOI 10.1109/CVPR.2018.00678, https://openaccess.thecvf.com/content_cvpr_2018/html/Sultani_Real-World_Anomaly_Detection_CVPR_2018_paper.html | Deep multiple-instance ranking from video-level labels with sparsity/temporal smoothness for anomalous segment localization; introduced UCF-Crime. | Needs labelled anomalous videos and deep training; outputs learnt scoring, not measured rule evidence. |
| 9 | Isolation Forest | Fei Tony Liu, Kai Ming Ting, Zhi-Hua Zhou, ICDM 2008, pp. 413–422, DOI 10.1109/ICDM.2008.17, https://ieeexplore.ieee.org/document/4781136 | Random partitioning trees; anomalies have shorter average isolation path length. | Unsupervised outlier score, not semantic explanation; sensitive to feature choice and contamination. **Actually used in this project** (`scikit-learn` IsolationForest). |
| 10 | Adaptive Background Mixture Models for Real-Time Tracking | Chris Stauffer, W. Eric L. Grimson, CVPR 1999, DOI 10.1109/CVPR.1999.784637, https://ieeexplore.ieee.org/document/784637 | Online Gaussian mixture per pixel separates foreground from background. | Only detects change, not object class or intent. This project uses KNN background subtraction on live/RTSP, a related idea. |
| 11 | Rapid Object Detection using a Boosted Cascade of Simple Features | Paul Viola, Michael Jones, CVPR 2001, DOI 10.1109/CVPR.2001.990517, https://ieeexplore.ieee.org/document/990517 | Integral images, Haar-like features, AdaBoost selection and cascade rejection for fast face detection. | Classical frontal-face detector, not general multi-object detection; historical context only. |
| 12 | Simple Online and Realtime Tracking with a Deep Association Metric (DeepSORT) | Nicolai Wojke, Alex Bewley, Dietrich Paulus, ICIP 2017, DOI 10.1109/ICIP.2017.8296962, https://ieeexplore.ieee.org/document/8296962 | Kalman motion + learned appearance metric for online multi-object tracking, reducing ID switches. | Needs a pretrained deep ReID embedding network; this project uses a simple handcrafted HSV histogram instead. |

Additional verified works for context: YOLO family detectors and OpenCV DNN documentation; SORT (Bewley et al. 2016); ByteTrack (Zhang et al. 2022) inspires the confident/weak two-stage association implemented here. These are background references, not claimed as implemented models.

## 2.3 Existing project comparison

| Approach | Objective | Difference from NEURAL COMMAND |
|---|---|---|
| Traditional CCTV | Human watches footage | This system detects, measures, scores, explains and stores results for review |
| Motion detection | Find changed pixels | This system adds object boxes, identity, classes (when YOLO available), movement features and zone context |
| Detection-only | Find objects per frame | This system links detections into tracks and analyses trajectories |
| Tracking systems | Keep IDs | This system adds scene calibration, anomaly fusion, zones, evidence, API, UI and reports |
| Rule-based anomaly | Apply fixed thresholds | This system uses rules plus scene-learned p90/flow plus Isolation Forest |
| Statistical anomaly | Outlier scores | This system fuses statistical scores with interpretable rules and measured explanations |
| ML anomaly | Learn from training data | Here Isolation Forest fits online per run, with no labelled training set |
| Deep video anomaly | Learn video normality | Not implemented. This is a key difference and a limitation/future scope |
| Scene-aware systems | Use scene context | This system uses interactive zones and statistical scene baselines, not geometric camera calibration in metres |

## 2.4 Literature survey table (short form)

| Paper/System | Year | Technologies | Algorithms | Dataset | Advantage | Limitation |
|---|---|---|---|---|---|---|
| Track Any Anomalous Object | 2025 | Deep detection/segmentation/tracking | Prompted segmentation + tracking | Video anomaly benchmarks | Object-level granularity | Heavy components |
| Odd-One-Out | 2025 | 3D object-centric representations | Neighbor comparison | ToysAD-8K, PartsAD-15K | Scene-relative oddness | Multi-view images, not temporal CCTV |
| VERA | 2025 | Vision-language models | Verbalized learning | VAD benchmarks | Natural-language explanations | VLM cost |
| Cross Trajectories | 2025 | Trajectory/motion features | Braid entropy | UMN, UCSD, UCF-Crime | Crowd trajectory analysis | Crowd-specific |
| C2Net | 2024 | Cross-attention networks | Siamese/cross-attention | Outdoor + indoor sets | Content fusion | Deep, trained |
| AMHN | 2024 | Autoencoder + U-Net | Appearance-motion reconstruction | Ped2, Avenue, ShanghaiTech | Unsupervised | Heavy, benchmark-bound |
| Human-centric VAE + trajectory | 2024 | VAE, pose, trajectory prediction | Pose/trajectory normality | Human-centric sets | Human motion modelling | Needs pose |
| Sultani et al. | 2018 | Deep MIL ranking | C3D features + ranking | UCF-Crime | Weakly labelled video anomalies | Labelled anomalies needed |
| Isolation Forest | 2008 | Tree ensemble | Random partitioning | General tabular data | Unsupervised, fast | No semantic cause |
| Stauffer–Grimson | 1999 | Background mixtures | Online GMM | Video | Simple foreground | No class/identity |
| Viola–Jones | 2001 | Boosting/cascade | Haar + AdaBoost | Face data | Fast CPU detection | Limited object generality |
| DeepSORT | 2017 | Kalman + deep ReID | Assignment + CNN embedding | MOT benchmarks | Strong identity | Needs embedding model |

## 2.5 Research gap identification

Existing systems already do detection, tracking and anomaly scoring, and deep methods achieve strong results on benchmark datasets. Remaining practical gaps: labelled anomaly data is scarce, fixed thresholds do not transfer between scenes, deep models are costly/opaque, and many systems do not expose reviewable evidence. This implementation attempts to address the practical side with online calibration, scene-relative flow, multiple transparent channels, typed zones and evidence. It **does** provide a working integrated CPU pipeline and explainable outputs. It **partially** provides per-camera calibration reuse and live hardware support. It **does not** provide state-of-the-art deep anomaly accuracy, labelled-dataset accuracy, or proof of generalization.

## 2.6 Existing system vs our proposed system (with evidence)

| Area | Existing typical system | This implementation | Evidence |
|---|---|---|---|
| Video processing | Single fixed pipeline | Sample/upload jobs, live webcam, RTSP capture, OpenCV decode and validation | `analysis_service.py`, `live.py`, `rtsp.py`, `uploads.py` |
| Object detection | One detector | YOLOv4-tiny + colour/contour + KNN motion candidates with merge | `object_detector.py`, `detection.py`, `pipeline.py` |
| Tracking | ID by position only or simple tracker | Kalman + Hungarian + two-tier confidence + appearance ReID + coasting | `kalman.py`, `track_manager.py` |
| Trajectory | Positions only | Positions + path length, displacement, straightness, turns, revisit, stops | `features.py`, `movement.py` |
| Scene awareness | Fixed thresholds | Online calibration + optional camera scene profiles and conclusion gate | `calibration.py`, `scenes/*` |
| Anomaly detection | Single score | Rules + Isolation Forest + scene-relative weighted fusion | `rules.py`, `isolation.py`, `fusion.py` |
| Explanation | Score only | Measured `why`, rule descriptions, ML note, scene note, evidence payload | `fusion.py`, `evidence.py`, pipeline |
| Event zones | Basic rectangle | Typed rectangle/polygon zones, dwell/cooldown/severity/access rules, zone events | `zones/*` |
| Review | Not present | Event review, grouped alert episodes, review note/reviewer | `alerts.py`, `episodes.py`, routes |
| Persistence | Flat files | SQLite schema v8, migrations, track points, calibration snapshots, evidence, audit | `logger.py`, `data/app_data.db` |
| API/UI | Script only | FastAPI REST + WebSocket, React console with 12 surfaces | `src/api`, `frontend` |
| Testing | Ad hoc | 477 backend tests, 212 frontend tests (recorded final baseline) | `docs/FINAL_QA_REPORT.md` |

---

# PART 3: COMPLETE SYSTEM ARCHITECTURE

## 3.1 Components and responsibilities

| Component | What it does | Why it exists | Input | Output | Failure behaviour |
|---|---|---|---|---|---|
| Video input (`VideoSource`) | Opens file/webcam/stream, reads frames, fps, timestamps | One interface for all sources | Path/index/stream | `VideoFrame` BGR images | Friendly open error; invalid source rejected |
| Preprocessor | Blur, HSV, gray, mask clean | Stable detection input, remove noise | BGR frame | `PreprocessResult`, clean masks | Empty mask or error propagates as job failure |
| YOLO detector (`YoloObjectDetector`) | COCO object naming and boxes | Real-footage semantic detection | BGR frame | `ObjectDetection` list | Model missing => unavailable, fallback to colour |
| Colour/shape detector (`ContourDetector`) | HSV masks + contour + shape | Detect synthetic/saturated objects without a model | HSV + mask | `ObjectDetection` list | No blobs => empty detections |
| Motion support (`_motion_mask`) | KNN foreground + history dilation | Find low-saturation moving objects on live | Gray frame | Motion mask | First frame seeds model; no false opening motion |
| Tracker (`TrackManager`) | Predict, associate, confirm, coast, re-identify, archive | Stable identities and trajectories | Detections | `TrackedObject`s | Lost track dies after max_age |
| Movement analyser (`TrackMovementAnalyzer`) | Speed smoothing, stops, turns, loitering, groups, disappearance | Rich evidence beyond basic speed | Track stream | Per-frame and per-track movement profiles | Missing dimensions yield null |
| Calibrator (`ScenarioCalibrator`) | Learn speed percentiles and flow | Scene-specific normality | Movement snapshots | `SceneStats` | Not ready until minimum evidence |
| Rule engine (`RuleEngine`) | Interpretable threshold rules | Explicit evidence | Snapshot, stats, trajectory, zone context | `RuleSignal`s | No evidence => empty signals |
| Isolation Forest (`IsolationAnomalyDetector`) | Outlier score on speed/heading/accel | Data-driven individual anomaly | Movement snapshots | score 0..1 + note | Before 30 samples score 0 |
| Fusion (`AnomalyFusion`) | Weighted score and verdict | Combine independent channels | rule, ML, scene scores | `AnomalyVerdict` | Missing channels contribute 0 |
| Zone tracker (`ZoneEventTracker`) | Entry/exit/dwell/repeat lifecycle | Convert positions into zone incidents | Tracks + zones | Zone events/context | No zones => no events |
| Evidence/episodes (`build_evidence`, `EpisodeGrouper`, `AlertTracker`) | Structured proof + grouped incidents | Human review and audit | Entries | Evidence rows, alert episodes | Missing values stored null |
| Persistence (`ResultLogger`) | SQLite writes and queries | Durable sessions | Observations, metadata | Tables/rows | Transaction rollback/HTTP failure |
| API (`src/api`) | REST/WS, auth, validation, jobs | Programmatic and UI access | HTTP/WS requests | JSON/files | Standard error envelope |
| Console (`frontend`) | Display, upload, live camera, control | Operator workflow | API data | Rendered UI | Loading/empty/error states |

## 3.2 Mermaid master architecture

```mermaid
flowchart LR
  subgraph Client[React 19 + TypeScript console]
    UI[Pages and components]
    APIc[src/lib/api.ts]
    Live[LiveCameraPanel getUserMedia]
  end
  subgraph Service[FastAPI service src/api]
    Routes[Routes /api/v1 + legacy mirror]
    Auth[Auth middleware, RBAC, CSRF]
    Jobs[JobManager ThreadPoolExecutor]
    LiveM[LiveSessionManager]
    Rtsp[RTSP manager]
    Analytics[analytics.py + repository.py]
    Media[session_store preview frames]
  end
  subgraph Engine[Python CV engine]
    Ingest[VideoSource / decode]
    Pre[Preprocessor]
    Det[YOLOv4-tiny / HSV contour / KNN motion]
    Trk[TrackManager Kalman + Hungarian]
    Feat[Features + Movement intelligence]
    Cal[ScenarioCalibrator]
    Zone[ZoneEventTracker]
    Score[RuleEngine + IsolationForest + Fusion]
    Ev[Evidence + episodes + alerts]
    Viz[OpenCV annotation]
  end
  DB[(SQLite data/app_data.db schema v8)]
  Files[(samples, uploads, output)]
  UI --> APIc --> Routes
  Live --> Routes
  Routes --> Auth --> Jobs
  Routes --> LiveM
  Routes --> Rtsp
  LiveM --> Engine
  Rtsp --> Engine
  Jobs --> Ingest --> Pre --> Det --> Trk --> Feat --> Cal --> Score
  Feat --> Zone --> Score
  Trk --> Zone
  Score --> Ev --> Viz
  Viz --> Media
  Engine --> DB
  Routes --> Analytics --> DB
  Jobs --> Files
  Media --> Routes
```

Node meaning: the browser never touches SQLite directly; it calls `/api/v1`. FastAPI validates auth and CSRF, starts jobs or live sessions, and the engine writes SQLite. Read endpoints use repository/analytics builders. If the API is down, the console shows API offline/error states. If the model files are missing, YOLO reports unavailable and the engine falls back to colour/contour.

---

# PART 4: COMPLETE END-TO-END APPLICATION WORKFLOW

## 4.1 Application startup

1. Python environment: `.venv/bin/pip install -r requirements.txt -r requirements-api.txt`.
2. API: `.venv/bin/python -m uvicorn src.api.main:app --host 0.0.0.0 --port 8000`.
3. Frontend: `cd frontend && npm ci && PORT=3000 npm run dev -- --host 0.0.0.0 --port 3000`.
4. Vite proxies `/api` to `http://127.0.0.1:8000` (`frontend/vite.config.ts`).
5. FastAPI lifespan runs database migrations and starts the job manager; shutdown cancels/waits for workers.
6. `config/config.py::load_config()` returns the global `SETTINGS` singleton. Paths, thresholds, HSV ranges, tracker gates, rules, weights and calibration settings live there. Runtime config can be read/patched via `/api/v1/config`.
7. SQLite `data/app_data.db` is created on first write; schema version 8; additive, idempotent migrations (`src/analysis/migrations.py`, `src/analysis/logger.py`).
8. Auth bootstrap creates the first administrator. Auth is on by default; sessions are opaque random tokens stored hashed in `auth_sessions`; CSRF token is required for mutations.
9. Vite serves the SPA; React Router loads `/login` or the authenticated shell.

## 4.2 Video upload and input

- **Source choices:** bundled sample name, uploaded file, browser webcam, RTSP stream.
- **Frontend:** `StudioIntake` and `StudioIntake`/`uploadVideo` validate extension and size, send `multipart/form-data` via XHR with CSRF header, show upload progress.
- **Backend:** `src/api/uploads.py::store_upload` checks extension (`mp4/avi/mov/mkv/webm` depending on allowed map), declared MIME, magic bytes/container family, then real OpenCV decode; rejects empty, invalid, oversized, or unreadable files with 4xx JSON error.
- **Job creation:** `POST /api/v1/jobs` accepts `source.kind` (`sample` or `upload`) and `source.ref`; rejects path traversal, invalid upload id, unknown sample, unknown scene profile, oversized `max_frames`, duplicate job (409), full queue (429).
- **Errors:** friendly messages surface in `JobConsole`/toasts; upload failures do not create a job.

## 4.3 Video preprocessing

`VideoSource` opens with `cv2.VideoCapture`, reads fps (fallback 30), frame count, frame BGR and optional timestamp (`src/video/video_input.py`). `Preprocessor.process` applies Gaussian blur with odd kernel 5, converts to HSV and grayscale. Masks are cleaned with an ellipse morphological opening kernel 3 and connected components smaller than 150 px removed. Working resolution config is 1280×720 by default; the pipeline processes the decoded frame shape and coordinates stay in frame pixels. Preview frames are downscaled to max width 640 and capped (preview stride and max frames). Preview retention is bounded (max 240 frames); job/live managers bound memory.

## 4.4 Object detection

- **Pretrained branch:** `YoloObjectDetector.detect` calls `cv2.dnn.blobFromImage(frame, 1/255, (512,512), swapRB=True)`, runs OpenCV DNN, parses outputs, filters allowed classes, applies confidence floor, size filters, `cv2.dnn.NMSBoxes`, stores class/confidence/uncertain flag. Default thresholds: uncertain floor 0.15, confident class 0.25, NMS 0.45, min box 16 px, max box 95% frame area, max 40 detections.
- **Route choice for recorded video:** `run_analysis` marks a source synthetic only when the file is inside `samples/`. Non-synthetic files are probed on the first 12 frames with YOLO. If YOLO detects any allowed object, the run uses YOLO; otherwise it uses the colour/contour engine. Synthetic samples use colour/contour.
- **Colour/shape branch:** `_candidate_detections` builds a high-saturation mask `S>60 and V>60`, cleans it, finds contours, filters area 120–120000 px², computes bbox, centroid, aspect, dominant colour from the 6 configured HSV ranges, and shape from `cv2.approxPolyDP`, circularity and vertex count (circle, square, rectangle, triangle, polygon).
- **Live/RTSP branch:** sets `use_object_detector=True`, `motion_augment=True`, `report_candidates=True`, `tracking_min_hits=2`. YOLO runs on the frame; KNN motion mask (history 120, dist2Threshold 400, shadows off) is accumulated over up to 4 recent masks and dilated; colour and motion contours are contoured separately, aligned edge bands merged, and fallback candidates added only where they do not duplicate a detector box (IoU > 0.30 or centroid inside box). This fills class gaps and finds dark/low-saturation moving objects.

## 4.5 Object tracking

`TrackManager.update`:
1. Predict every track with `KalmanBox` state `[cx, cy, w, h, vx, vy]`, measurement `[cx, cy, w, h]`, process noise 2.0, measurement noise 12.0.
2. Split detections into high tier (colour candidates or confidence ≥ 0.45) and low tier (0.15–0.45). Match high first with Hungarian on centroid distance − 20×IoU + 25×appearance histogram distance, gate 120 px. Match remaining tracks with low tier at gate max(20, 0.75×gate). Low detections cannot start new tracks.
3. Unmatched existing tracks increment `misses`; after `max_age=12` frames they move to `dead_tracks` with an end reason.
4. Unmatched high detections try appearance re-identification against dead tracks: max gap 45 frames, class compatibility, distance ≤ 2×120 px, histogram L1 distance ≤ 0.35, combined score; recovered track keeps its ID and increments `reid_count`.
5. New tracks get the next integer ID. Duplicate detections with IoU > 0.35 against an already matched or newly created detection are dropped.
6. Track confirms after `min_hits` (3 file, 2 live). Appearance is a 12-bin normalised HSV histogram from the crop. Class uses majority vote across frames; confidence decays slowly. `positions` is a `deque(maxlen=400)` trajectory. Missing tracks are coasted by the Kalman prediction, not treated as real measurements.

## 4.6 Movement and trajectory analysis

`TrackFeatureExtractor.observe` computes per observation:
- Position from trajectory last two points.
- Time step `dt = (frame2-frame1)/fps` (or real timestamps in movement analyser).
- Speed = Euclidean displacement / dt in px/s.
- Direction = `atan2(-dy, dx)` in degrees, 0 = right, counter-clockwise positive.
- Acceleration = (speed_now − speed_prev)/dt; once enough history, replaced by a two-window estimate over 5-frame windows to reduce pixel jitter.
- Heading change = smallest absolute angle difference between consecutive movement bearings.

`TrajectoryFeatures.from_track` computes path length (sum of segment lengths), net displacement (distance start→end), straightness = net/path, mean/max speed, direction histogram in 8 octants, dwell seconds, start/end, bbox extent, revisit ratio on an 8×8 grid over the track extent, cumulative turn angle, and stop seconds (speed < 5 px/s).

`TrackMovementAnalyzer` adds time-aware smoothed speed/heading (EMA with real frame timestamp or frame/fps), acceleration, sudden stop events, direction changes, repeated paths via arc-length resampling and mean path distance, back-and-forth reversals, circular detection (turn ≥ 300°, closure), loitering, long stationary periods, close proximity pair duration, group co-movement, zone dwell/entries/transitions, and disappearance cause inference (`left_view`, `occluded`, `detector_miss`, `tracker_loss`, `uncertain_disappearance`).

**Worked example:** track points at frame 10 `(100,100)` and frame 11 `(110,100)` with fps 30. `dx=10`, `dy=0`, `dt=1/30 s`; distance = 10 px; speed = 10/(1/30) = 300 px/s; bearing = 0° (east); straightness for a straight 100 px path with 100 px net = 1.0.

## 4.7 Scene awareness and calibration

Two related mechanisms exist:

1. **Per-run calibration** (`src/analysis/calibration.py`): `ScenarioCalibrator.update` collects each reported object's speed (>0) into a 6000-sample buffer, tracks unique IDs, accumulates observed seconds as `len(snapshots)/fps`, and counts directions in 8 octants. `is_ready` requires ≥2 distinct tracks, ≥12.0 s observed time and ≥30 samples. `stats()` returns ready, sample/track counts, observed seconds, speed p10/p50/p90/mean/std, direction histogram, top two dominant directions (share ≥20%), dominant angles, moving fraction and flow share (share of top two). `scene_relative` compares speed with p90 and heading with dominant angles (tolerance 70°) and returns a 0..1 score plus note. Calibration updates after scoring each frame. Snapshot saved to `calibration_snapshots`.
2. **Camera scene profiles** (`src/scenes/`): profiles bind a scene type/camera to zone templates, calibration requirements and versioned calibration records (`camera_calibrations`). Calibration can start, accept measured samples, complete, reset or import from a stored session. `sufficiency` checks tracks/seconds/samples; `gate(profile_id)` gives a conclusion gate. If a run is bound to a profile whose calibration is not sufficient, `gate_level` limits Irregular to Suspicious and marks `calibration_limited`; the why text states the reason. Unavailable/incomplete/invalid/insufficient states are explicit; no gate exists when no profile is bound.

## 4.8 Anomaly detection

Three channels:

1. **Rules (`RuleEngine.evaluate`)**: 12 rule methods plus zone policy rules. Fired signals have bounded severity 0..1 and description. Rules: excessive speed (>1.6× scene p90, needs ≥20 samples), direction against flow (off dominant flow beyond tolerance 70° and flow share ≥30%, heading share <25%), erratic heading (heading change ≥45°), sudden acceleration (|a| ≥1200 px/s²), zone violation (legacy configured zone dwell ≥ threshold), zone policy (restricted entry, staff-only presence, excessive dwell, repeated entry, class/role access mismatch), zone unusual movement (revisit ≥0.45 or turn ≥540° in zone), sudden stop, repeated passage (revisit ≥0.35), circular motion (turn ≥540°, straightness <0.5), close proximity (≤60 px), loitering (dwell ≥3 s, net displacement <1.5× object size, mean speed <25 px/s). Per-zone cooldown suppresses repeated alerts.
2. **Isolation Forest (`IsolationAnomalyDetector`)**: feature vector `[speed, heading_change, acceleration]`. Global buffer up to 2000 observations, refit every 60 observations when ≥30 exist, 80 trees, contamination 0.08, RobustScaler. Global score maps `decision_function` from [-0.2,0.2] to 0..1 via `clip(0.5 - df/0.4*0.5)`. Per-track score: when own last 40 observations have ≥10, robust z-score max/4 clipped to 0..1. Final ML score = max(global, per-track). Explanation names the feature with largest robust deviation.
3. **Scene-relative (`ScenarioCalibrator.scene_relative`)**: +0.4 if speed >1.5× p90; +0.2 if >1.2× p90; +0.2 if speed < p50/4 and >1; +0.3 if direction deviates beyond tolerance while flow share ≥0.30; +0.15 if deviation > tolerance+45°. Clip to 1.0.

**Fusion (`AnomalyFusion.fuse`)**: rule signals sorted descending by severity; rule_score = sum(severity × 0.7^i), capped 1.0. Fused = 0.45×rule_score + 0.35×ml_score + 0.20×scene_score. Verdict: Normal <0.40, Suspicious ≥0.40 and <0.75, Irregular ≥0.75. `explain()` builds sentences from top three signals, ML note if score >0.4, scene note if >0.3, and always includes `why`. A single weak/noisy frame normally does not reach Suspicious alone.

**False positives/negatives:** false positives can come from reflections, shadows, camera shake, detection jitter, unusual but legitimate running, crowded scenes, or strict zone rules. False negatives can come from occlusion, missed detections, low-resolution objects, model class allow-list filtering, calibration not ready, or anomaly patterns outside the rule/feature set. No accuracy claim is made without labels.

## 4.9 Final result generation

Per frame, `draw_zones`/`draw_zone_models` draw configured zones, `draw_tracked_objects` draws boxes, IDs, class/colour/shape, level colours, trails and headings, and `draw_calibration_badge` shows readiness. Preview frames are stored as JPEG in bounded in-process store for the UI. Each observation is written to `track_events`; points to `track_points`; summaries to `track_summaries`; calibration snapshot to `calibration_snapshots`; elevated evidence to `anomaly_evidence`; zone events to `zone_events`; alert episodes/reviews to `alert_episodes`/`alert_reviews`; movement profile JSON to `track_movement`; coverage to `detection_coverage`; run metadata to `run_stats`. Exports: session CSV (`events` or `tracks`) and Markdown report; CLI can write annotated video.

## 4.10 Analytics and evaluation

- **Session overview/summary:** counts by Normal/Suspicious/Irregular, shares, observations, tracks, processing time, FPS, source, resolution, availability limitations.
- **Tracks:** roster with class/colour/shape, frame range, speeds, path, straightness; detail with motion, movement profile, observations, frames, trajectory.
- **Anomalies:** filtered list, severity, event type, channel scores, rules, ML/scene notes, frame evidence, related track, review state.
- **Scene:** calibration snapshot, speed percentiles, direction histogram, per-track deviations, zone activity, spatial density, scene-score stats.
- **Evaluation:** session labels (`Normal`/`Anomaly` ground truth) produce confusion matrix (TP/FP/FN/TN), precision, recall, F1, accuracy, ROC-AUC and ROC curve from persisted fused scores; tracking evaluation with provided tracking ground truth gives IDF1, HOTA, detection accuracy, association accuracy, ID switches, fragmentation, mostly/partly tracked, coverage, distance. Dataset benchmark status is `NOT YET MEASURED` until a real manifest/test split exists.

## 4.11 Complete workflow diagram

```mermaid
flowchart TD
  A[Start API and React] --> B[Login and auth check]
  B -->|invalid| B1[401/403 error shown]
  B -->|valid| C[Choose sample, upload, webcam or RTSP]
  C --> D{Input valid?}
  D -->|no| D1[422/400/413 friendly error; stop]
  D -->|yes| E[Decode frames with OpenCV]
  E --> F[Preprocess blur HSV gray masks]
  F --> G{Source type}
  G -->|synthetic sample| H[HSV colour + contour detection]
  G -->|real file with YOLO hit in probe| I[YOLOv4-tiny allowed classes]
  G -->|real file no hit| H
  G -->|webcam or RTSP| J[YOLO + KNN motion + colour merge]
  H --> K[Appearance histogram + detections]
  I --> K
  J --> K
  K --> L[Kalman predict + Hungarian match]
  L --> M{Matched?}
  M -->|yes| N[Update track state trajectory]
  M -->|no, high conf| O[Try ReID dead track else new ID]
  M -->|no track| P[Coast then archive after 12 misses]
  N --> Q[Features: speed heading accel]
  O --> Q
  Q --> R[Calibration stats and scene score]
  R --> S[Rules + Isolation Forest]
  S --> T[Fuse 0.45/0.35/0.20 and level]
  T -->|Normal| U[Normal]
  T -->|Suspicious| V[Suspicious]
  T -->|Irregular| W{Calibration gate allows?}
  W -->|yes| X[Irregular]
  W -->|no| Y[Suspicious calibration_limited]
  U --> Z[Zone events + evidence + annotation]
  V --> Z
  X --> Z
  Y --> Z
  Z --> AA{SQLite save ok?}
  AA -->|no| AB[Job failed; error shown]
  AA -->|yes| AC[Session persisted]
  AC --> AD[API summaries tracks anomalies scene evaluation]
  AD --> AE[React tables SVG charts report downloads]
```

---

# PART 5: COMPLETE EXPLANATION OF APPLICATION PAGES AND UI COMPONENTS

All pages use `PageHeader`, `Panel`, `Field`, `MetricCard`, `StatusPill`, `DataTable`, `EmptyState`, charts from `components/charts.tsx`, and API calls from `lib/api.ts`. Loading, empty and error states are explicit; unavailable data is shown as unavailable rather than zero.

| Page / route | Purpose and visible sections | Key interactions and API | Frontend files |
|---|---|---|---|
| Login `/login` | Operator sign-in; username, password, Sign in, note on PBKDF2 hashing and HttpOnly cookie | `POST /auth/login`, CSRF cookie; on success loads `/auth/me` and enters app | `pages/LoginPage.tsx`, `app/AuthProvider.tsx`, `lib/api.ts` |
| Command Overview `/` | Runtime vitals, workspace readiness, sample inventory, session ledger, outcome mix, elevated object leaders, run comparison, pipeline explanation | Reads `/sources`, `/sessions`, `/sessions/{id}/summary`, `/sessions/{id}/track...`; selects session; compares elevated share | `pages/OverviewPage.tsx`, `ResultsDashboard.tsx`, `MetricCard.tsx` |
| Video Studio `/video-studio` | Upload a video, live webcam tracking, sample inventory, job console, session results, preview frames, original vs annotated, rule evidence, scene calibration, glossary | Upload CSV/XHR; create/cancel job; WebSocket progress; live start/frame/stop; reads session, media, frames, events | `pages/VideoStudioPage.tsx`, `StudioIntake.tsx`, `JobConsole.tsx`, `LiveCameraPanel.tsx`, `SessionHistoryPanel.tsx` |
| Track Explorer `/tracks` | Fleet roster, track index, object constellation, selected object telemetry, movement intelligence, trajectory canvas, movement over time, observations table, related anomalies, frame investigation | Filter/sort/paginate tracks; read trajectory, movement, observations, frames; draws SVG paths and charts | `pages/TrackExplorerPage.tsx`, `TrackIndex.tsx`, `TrajectoryCanvas.tsx`, `MotionChart.tsx`, `TrackTelemetry.tsx`, `FrameInvestigator.tsx`, `MovementIntelligence.tsx` |
| Anomaly Center `/anomalies` | Event workbench, level playbook, severity distribution, fused-score histogram, suspicious/irregular ring, channel contributions, alert episodes panel, event table, detail/frame evidence | Filter by level/type/track/search/sort; select event; review anomaly; review grouped episode | `pages/AnomalyCenterPage.tsx`, `AnomalySummary.tsx`, `AnomalyLedger.tsx`, `AnomalyDetailPanel.tsx`, `AlertEpisodesPanel.tsx`, `AnomalyTimeline.tsx` |
| Scene Intelligence `/scene` | Calibration baseline and speed/direction summary, scene investigation, spatial scene, movement panel, zone activity, per-track deviations | Read `/sessions/{id}/scene`, zone events, trajectories; shows calibration thresholds and readiness | `pages/SceneIntelligencePage.tsx`, `SceneCalibration.tsx`, `SceneInvestigation.tsx`, `SceneMovement.tsx`, `SceneSpatial.tsx`, `lib/scene.ts` |
| Zone Control `/zones` | Configured zones table, create/edit/delete, rectangle/polygon geometry preview, type, dwell, cooldown, severity, allowed classes/roles, access rule, camera id, description | `GET/POST/PUT/DELETE /zones`; form validation and save feedback | `pages/ZonesPage.tsx`, `Field.tsx` |
| Camera Management `/cameras` | Fleet list, create/edit/delete camera, label/location/kind/credential alias/scene profile/enabled, detail shows binding, calibration, gate, active jobs, sessions, live/RTSP captures | `/cameras` CRUD; links to Scene Profiles, Video Studio | `pages/CamerasPage.tsx` |
| Scene Profiles `/scenes` | Scene templates, camera profiles, zone presets, calibration panel, calibration history, start/add samples/complete/reset/import session | `/scenes` CRUD, `/scenes/{id}/calibration/*`; camera id required; status/sufficiency/version displayed | `pages/SceneProfilesPage.tsx` |
| Evaluation & Reports `/evaluation` | Session toolbar and summary strip, views (Scoring / Run report), confusion matrix, agreement metrics, ROC curve, label studio, report exports (CSV events/tracks, Markdown report), session report, benchmark panel below main content | `/evaluation` and labels endpoints, `GET report`, exported downloads; benchmark dataset/runs endpoints; hides empty benchmark detail when no dataset configured | `pages/EvaluationPage.tsx`, `LabelStudio.tsx`, `ReportGuide.tsx`, `SessionReport.tsx`, `RunReport.tsx`, `BenchmarkPanel.tsx`, `lib/evaluation.ts` |
| System Settings `/settings` | Engine configuration sections, detector classes and model status, processing pipeline and storage, data vault, clear-all data with confirmation | `GET/PUT /config`, reset, purge endpoint; validates draft values | `pages/SettingsPage.tsx`, `lib/settings.ts` |
| System Status `/status` | Backend/API, database, model, jobs, cameras, last analysis, failures, storage, backups, operations board | `/status`, `/operations`, `/health`, `/ready`, `/system`, `/performance` | `pages/StatusPage.tsx`, `OperationsBoard.tsx` |
| Access & Audit `/access` | Account totals, accounts table, create/edit/disable/delete/revoke sessions, change own password, permission matrix, operator audit log | `/users*`, `/auth/change-password`, `/audit`; role-based UI visibility | `pages/AccessPage.tsx` |

Common shell: `Sidebar` (12 nav links, permission filtering), `TopBar` (API health, session select except on `/evaluation`, command palette trigger, user menu), `CommandRail`, `CommandPalette` (Ctrl/Cmd+K), `AmbientField`, `ErrorBoundary`, `RequireAuth`. `components/icons.tsx` holds inline SVG icons; `components/quantum.tsx` holds visual hero pieces.

For each interaction: a click/change calls a handler in the page/component, which calls `api.*` in `lib/api.ts`; `lib/api.ts` adds JSON headers/CSRF, calls `/api/v1/...`, parses error envelopes, and returns typed data; React state updates and re-renders the panel. Errors are caught and shown with `describeError`; loading and empty states replace content instead of crashing. Refresh/retry buttons re-run the fetch hooks (`useResource`, `useJobStream`).

---

# PART 6: EVERY TECHNOLOGY, FRAMEWORK, LIBRARY, TOOL AND TECHNIQUE

| Technology | Type | What / why used | Where | If removed |
|---|---|---|---|---|
| Python 3.12 | Language | Engine, API, tests | `src`, `scripts`, `tests`, `config` | Core application cannot run |
| OpenCV (`opencv-python-headless`) | CV library | Decode video, blur/HSV, contours, shapes, DNN YOLO, KNN background, drawing, video writer | `src/video`, `src/pipeline.py`, `src/ui/visualization.py` | No image/video processing or inference |
| NumPy | Numeric | Arrays, Kalman matrices, distances, percentiles | `kalman.py`, `features.py`, `calibration.py`, `object_detector.py` | Math/tracking fails |
| SciPy | Scientific | `optimize.linear_sum_assignment` Hungarian | `track_manager.py` | Tracker needs alternative assignment |
| scikit-learn | ML | `IsolationForest`, `RobustScaler` | `anomaly/isolation.py` | ML channel unavailable; rules still work |
| Pandas | Data | Session result DataFrame and summaries | `core/analysis_service.py`, `analysis/logger.py` | Tabular export/frames need rewrite |
| FastAPI | Web/API | REST routes, validation, OpenAPI, dependency/routing | `src/api/main.py`, `routes/*` | No HTTP API |
| Pydantic | Validation | Request/response models | `api/schemas.py`, `analytics_schemas.py` | Validation/serialization breaks |
| Uvicorn | ASGI server | Runs FastAPI, WebSocket | startup command, Docker | API cannot serve |
| python-multipart | Upload | Parses multipart frames/uploads | `routes/videos.py`, `routes/live.py` | Upload/live frame ingest fails |
| httpx | Testing | FastAPI test client | `tests/` | API tests need another client |
| pytest | Testing | Backend unit/integration tests | `tests/` | Backend tests cannot run |
| SQLite (stdlib `sqlite3`) | Database | Durable single-file store, zero setup | `analysis/logger.py`, `api/repository.py`, `scenes`, `zones`, `auth` | No persistence/history |
| React 19 | UI library | Component SPA | `frontend/src` | No console |
| TypeScript 5.9 | Language | Typed frontend code | `frontend/src` | Build/type safety lost |
| React Router 7 | Routing | SPA routes and protected layout | `frontend/src/App.tsx` | Navigation breaks |
| Vite 7 | Build/dev server | Fast dev server, HMR, `/api` proxy, build | `frontend/vite.config.ts`, `package.json` | No frontend build/dev |
| Vitest + jsdom + Testing Library | Testing | Component/unit tests | `frontend/src/**/*.test.*` | Frontend tests cannot run |
| Playwright (dev artifact only) | Browser QA | Used during prior QA screenshots, not runtime dependency | `qa/`, `artifacts/` | None at runtime |
| CSS custom design system | Styling | Tokens, primitives, shell, page styles | `frontend/src/styles/*.css` | UI unstyled |
| SVG charts | Charts | Dependency-free line/bar/donut/ROC/trajectory | `components/charts.tsx`, `TrajectoryCanvas.tsx` | Charts missing; no chart library used |
| Weights/config/names files | Model assets | Pretrained COCO detector | `models/` | Detector unavailable; colour fallback only |
| Docker / docker-compose | Deployment | Reproducible image; SQLite disk | `Dockerfile`, `docker-compose.yml` | Manual setup still possible |
| Render config | Deployment | Single web service + disk + env | `render.yaml`, `docs/DEPLOYMENT_GUIDE.md` | Manual deployment |
| Git/GitHub Actions | VCS/CI | History, build/publish image | `.github/`, `.git` | No versioning/CI |
| `.venv`, pip, npm | Environment | Isolated Python packages and locked JS packages | root/frontend | Imports fail |
| bcrypt/passlib-like? Actual: `hashlib` PBKDF2-SHA256 | Auth | Password hashing and verification | `src/auth/passwords.py` | Insecure/broken login. No external bcrypt package is used. |

Indirect packages: `starlette` (FastAPI dependency), `pydantic-core`, `uvicorn` extras, `websockets`, `opentelemetry-api` pinned for FastAPI compatibility, `react-dom`, `@fontsource-variable/inter`, `@fontsource-variable/jetbrains-mono`. No TensorFlow, PyTorch, Ultralytics, YOLO Python package, MediaPipe, face-recognition, EasyOCR, or chart library is used.

Practical example: `YoloObjectDetector._load` reads Darknet cfg/weights and sets OpenCV CPU backend; `TrackManager._associate` uses NumPy cost matrix and SciPy assignment; `IsolationAnomalyDetector._refit` uses RobustScaler + IsolationForest; `Recharts` is not installed because charts are plain SVG.

---

# PART 7: COMPLETE FILE AND FOLDER STRUCTURE

```text
.
├── config/config.py              Central dataclass settings + DB path resolution
├── src/
│   ├── pipeline.py               TrackingPipeline orchestration
│   ├── video/                    video_input, preprocessing, detection, object_detector, rtsp
│   ├── tracking/                 kalman.py, track_manager.py
│   ├── analysis/                 features, calibration, movement, rules? (rules in anomaly), evidence, alerts, episodes, logger, migrations, metrics, coverage, ground_truth, verdicts, snapshot_validation
│   ├── anomaly/                  rules.py, isolation.py, fusion.py
│   ├── scenes/                   scene profile model/store/calibration
│   ├── zones/                    typed zone model/events/store
│   ├── cameras/                  camera store
│   ├── evaluation/               annotations, evaluation, advanced, tracking_metrics, adapter, datasets, report
│   ├── core/analysis_service.py  run_analysis, session save/load/delete, source probing
│   ├── auth/                     passwords, permissions, store, middleware
│   ├── profiles/                 project identity and four profile catalog
│   ├── api/                      FastAPI app, routes/, jobs, live, rtsp, uploads, analytics, repository, security, settings, reports, purge, backups, retention, monitoring, middleware, origins, config_store, session_store
│   ├── ingest/                   RTSP ingest helper
│   ├── observability/            performance recorder
│   └── ui/                       OpenCV visualization and CLI report/session helpers
├── frontend/src/
│   ├── App.tsx, main.tsx         SPA entry
│   ├── app/                      AuthProvider, SessionProvider, ApiHealthProvider, RequireAuth, navigation
│   ├── pages/                    12 pages + NotFound
│   ├── components/               panels, tables, charts, live camera, labels, reports, fields, shell pieces
│   ├── lib/                      api, types, studio, live, tracks, anomalies, scene, evaluation, settings, format
│   ├── hooks/                    useResource, useJobStream
│   └── styles/                   tokens, base, shell, components, primitives, pages, quantum
├── tests/                        38 backend test modules + integration restart test
├── scripts/                      generate_samples, run_pipeline, benchmark_performance, benchmark_pipeline, evaluate_predictions, run_dataset_evaluation, backup_db, migrate_db, verify_deployment, phase inspections
├── samples/                      normal_traffic.mp4, anomaly_clip.mp4, tiny_noise.mp4
├── models/                       yolov4-tiny.cfg, yolov4-tiny.weights, coco.names
├── datasets/                     README, annotation_instructions, manifest template
├── data/                         app_data.db (+ WAL/SHM), backups
├── output/                       uploads, performance, generated artifacts
├── docs/                         scope, architecture, stage reports, QA, deployment, security, this guide
├── deliverables/                 diagrams, presentation PDF/PPTX/LaTeX, build scripts, template
├── artifacts/, qa/, tmp/         screenshots, test evidence, phase outputs (not runtime)
├── Dockerfile, docker-compose.yml, render.yaml, .env.example
├── requirements.txt, requirements-api.txt, frontend/package.json, vite.config.ts
└── README.md, CHANGELOG.md
```

Meaningful file details:

| File | Purpose / key contents | Inputs → outputs / users |
|---|---|---|
| `config/config.py` | Dataclasses for every tunable and `load_config()` singleton | Env → settings used by all modules |
| `src/pipeline.py` | `TrackingPipeline.process_frame`, `_observe_and_classify`, candidate merge, zone state | Frame → `FrameResult` entries + annotated frame; used by analysis service/live/RTSP |
| `src/video/video_input.py` | `VideoSource` context manager | path/index → frame iterator + fps |
| `src/video/preprocessing.py` | `Preprocessor.process`, `clean_mask` | BGR → blurred/HSV/gray/mask |
| `src/video/detection.py` | `HSVColorDetector`, `ShapeDetector`, `ContourDetector`, `ObjectDetection` | HSV/masks → detections |
| `src/video/object_detector.py` | `YoloObjectDetector`, shared cache | frame → COCO-filtered detections |
| `src/tracking/kalman.py` | `KalmanBox` predict/update | box → state |
| `src/tracking/track_manager.py` | `Track`, `TrackManager` | detections → tracked snapshots |
| `src/analysis/features.py` | `MovementSnapshot`, `TrackFeatureExtractor`, `TrajectoryFeatures` | track → kinematics/trajectory stats |
| `src/analysis/calibration.py` | `SceneStats`, `ScenarioCalibrator` | snapshots → baseline + scene score |
| `src/analysis/movement.py` | `TrackMovementAnalyzer` rich movement profiles | tracks → profiles |
| `src/anomaly/rules.py` | `RuleEngine`, `RuleSignal` | context → rule evidence |
| `src/anomaly/isolation.py` | `IsolationAnomalyDetector` | snapshots → ML score |
| `src/anomaly/fusion.py` | `AnomalyFusion`, `AnomalyVerdict`, `explain` | scores → level + explanation |
| `src/analysis/evidence.py` | `build_evidence` | entry → structured evidence |
| `src/analysis/logger.py` | `ResultLogger` schema v8, log/query/export | events → SQLite/CSV |
| `src/analysis/alerts.py`, `episodes.py` | `AlertTracker`, `EpisodeGrouper` | event sequence → alert episodes |
| `src/zones/*` | `Zone`, `ZoneEventTracker`, store | config/centroid → events + policy context |
| `src/scenes/*` | `SceneProfile`, `ZoneDefinition`, calibration lifecycle | profile/camera/samples → calibration versions + gate |
| `src/evaluation/evaluation.py` | `evaluate()` metrics | annotations → result dict |
| `src/evaluation/advanced.py` | mAP, per-class, event-level, ROC-AUC | GT/preds → advanced metrics |
| `src/evaluation/tracking_metrics.py` | `evaluate_tracking()` | points → IDF1/HOTA/etc |
| `src/evaluation/datasets.py` | manifest validation, benchmark runner, runs table | manifest → stored benchmark |
| `src/core/analysis_service.py` | `run_analysis`, `save_session_to_db`, `load_session_data`, `delete_session` | source → `SessionResult` + DB |
| `src/api/main.py` | FastAPI app, middleware, routers, lifespan | startup → HTTP app |
| `src/api/jobs.py` | `JobManager` queue/cancel/worker/progress | job request → job state/session |
| `src/api/live.py` | `LiveSession`, `LiveSessionManager` | posted JPEG frames → live scores + stop session |
| `src/api/rtsp.py` | `RtspSession`, `RtspManager` | RTSP camera → captured session |
| `src/api/uploads.py` | `store_upload` validation + storage | multipart → upload record |
| `src/api/analytics.py`, `repository.py` | payload builders and SQL reads | DB → API JSON |
| `src/api/routes/*` | Endpoint grouping | HTTP → service/repository |
| `src/auth/*` | PBKDF2 passwords, roles/permissions, session store, middleware | credentials/requests → auth identity |
| `frontend/src/lib/api.ts` | Typed fetch client, CSRF, upload, exports | calls → API data |
| `frontend/src/pages/*` | 12 surfaces | data → UI |
| `scripts/generate_samples.py` | draws synthetic test clips | — → samples/*.mp4 |
| `scripts/benchmark_performance.py` | measures detector/pipeline/API | produces `docs/PERFORMANCE_REPORT.md` data |
| `docs/*` | scope, baseline, QA, security, deployment, guides | reference |

---

# PART 8: COMPLETE DATABASE EXPLANATION

Technology: SQLite 3, file `data/app_data.db` (path configurable by `NEURAL_DATA_DIR`, `NEURAL_DB_PATH` or SQLite `DATABASE_URL`; PostgreSQL refused). Schema version 8 (`SCHEMA_VERSION` in `logger.py`, `PRAGMA user_version`, `schema_migrations`). Tables use `CREATE TABLE IF NOT EXISTS`; additive ALTER migrations add missing columns. No ORM; direct `sqlite3` queries in `ResultLogger`, `repository.py`, stores.

Main tables and relationships:

| Table | Key columns | Meaning / relationship |
|---|---|---|
| `run_stats` | `session` PK, source, kind, synthetic, frames, width, height, fps, wall_s, started/ended | One row per analysis session |
| `track_events` | `id` PK, session, frame_idx, track_id, level, fused/rule/ml/scene scores, speed, direction, why, camera, object_class, zone/severity/category/episode/alert ids, class_confidence/uncertain, track_state/reid_count | One observation row; child of run logically by `session` |
| `track_summaries` | `(session, track_id)` PK, color, shape, class_name, n_points, times, mean/max speed, path, straightness, directions, frames, end_reason | One summary per track |
| `track_points` | `(session, track_id, frame_idx)` PK, ts_s, x, y, level, speed, direction, box_w/box_h | Centroid trajectory; FK session → run_stats with cascade |
| `calibration_snapshots` | `session` PK, schema_version, captured_ts, payload JSON | One versioned baseline snapshot per session |
| `ground_truth` | `(session, frame_idx, track_id)` PK, label Normal/Anomaly | Human labels for evaluation |
| `zones` | `id` PK, payload JSON, timestamps | Typed zone definitions |
| `zone_events` | `id` PK, session, zone id/name, event_type, track_id, frame, ts, dwell, severity, payload | Entry/exit/dwell/repeat events |
| `anomaly_evidence` | `(session, frame_idx, track_id)` PK, payload, created_ts | Structured evidence per elevated event |
| `anomaly_reviews` | `(session, frame_idx, track_id)` PK, status, note, reviewer, updated_ts | Human review state |
| `alert_episodes` | `(session, alert_id)` PK, track/camera/event/severity/level, start/end frame/time, repeated_count, review_status, status, payload | Grouped alert incident |
| `alert_reviews` | `(session, alert_id)` PK, status, note, reviewer, updated_ts | Review of episode |
| `track_movement` | `(session, track_id)` PK, payload JSON, created_ts | Rich movement profile |
| `detection_coverage` | `session` PK, payload, created_ts | Frame/detection/tracking-loss coverage |
| `tracking_ground_truth` | `(session, track_id, frame_idx)` PK, x, y | Optional tracking GT for IDF1/HOTA |
| `scene_profiles` | `profile_id` PK, camera_id unique, scene_type, payload, timestamps | Camera-bound profile |
| `camera_calibrations` | `(profile_id, version)` PK, camera_id, status, timestamps, payload | Versioned calibration record |
| `session_scene_bindings` | `session` PK, profile_id, camera_id, calibration version/status, conclusion_gate | Links run to camera profile |
| `cameras` | camera_id PK, label, location, kind, scene_profile_id, credential_ref, enabled, timestamps | Camera registry |
| `audit_log` | id PK, ts, method, path, status, client, actor/role/action | Mutating request audit |
| `app_meta` | key PK, value, updated_ts | Small settings/state |
| `evaluation_runs` | run_id PK, dataset info, status, config_json, metrics_json, confusion_json, errors_json, paths, counts, timestamps | Benchmark run results |
| `schema_migrations` | version PK, name, applied_ts | Applied migrations |
| `users` | username PK, display_name, password_hash, role, active, timestamps | Accounts; passwords PBKDF2 hashed |
| `auth_sessions` | token_hash PK, username, csrf_token, timestamps, revoked, ip, user_agent | Opaque sessions |
| `login_attempts` | id PK, ts, ip, username, success, reason | Login rate limiting/audit |

CRUD: inserts happen in `ResultLogger.log_event`, `log_track_points`, `log_calibration`, `log_track_summary`, `log_evidence`, `log_alerts`, etc.; reads in `repository.py`, `analytics.py`, `ResultLogger.session_*`, `scenes/store.py`, `zones/store.py`; updates in review upserts and profile save; deletes in `close_session`, `clear_session_*`, `delete_session`, purge and retention.

Restart behaviour: persisted rows (`run_stats`, events, summaries, points, calibration snapshot, evidence, alerts, reviews, zones, scene profiles, users, audit) survive. In-process preview JPEGs, structured preview enrichments and live capture buffers are temporary and disappear on restart; preview frames may be unavailable after restart with an explicit availability reason while SQLite data remains readable. `/media` and preview routes report this honestly. Representative record: one `track_events` row has `session='api_...'`, `frame_idx=161`, `track_id=0`, `level='Irregular'`, scores, speed, direction and `why`; one `track_points` row is `(session, 0, 161, ts_s=5.37, x=..., y=..., level='Irregular', speed=..., direction=..., box_w=..., box_h=...)`.
---

# PART 9: COMPLETE API DOCUMENTATION

**Basics.** HTTP is the request/response protocol between browser and server. REST is the URL style: a resource such as `/sessions/{id}` is read with `GET`, created with `POST`, changed with `PUT`, and removed with `DELETE`. JSON is the text format used for request and response bodies. FastAPI validates inputs with Pydantic and returns a JSON error envelope `{"detail": {"error": code, "message": ...}}` for API errors. The versioned base is `/api/v1`; most routers also have an unversioned legacy mirror. Auth uses an HttpOnly session cookie plus a CSRF token for mutations. Typical statuses: 200 read, 201 created, 202 accepted job, 400/422 validation, 401 unauthenticated, 403 forbidden/CSRF, 404 not found, 409 duplicate, 413 too large, 429 rate/queue limit, 500 unexpected.

### System, project, config, sources
- `GET /health` liveness; `GET /ready` DB/model readiness; `GET /system` runtime/deps/model/storage; `GET /performance` measured performance/resource limits; `GET /status` operator status.
- `GET /api/v1/project`, `GET /project/profiles`, `GET /project/profiles/active`, `GET /project/profiles/{profile_id}`, `POST /project/profiles/{profile_id}/apply` — project identity, four profiles, active profile and apply preset.
- `GET /config`, `PUT /config` (deep-partial patch), `POST /config/reset` — engine configuration.
- `GET /sources`, `GET /sources/rtsp?url=rtsp://...` — sample inventory and RTSP probe (credentials redacted).

### Auth, users, audit, admin
- `GET /auth/status`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/change-password`.
- `GET /users`, `POST /users`, `GET /users/{username}`, `PUT /users/{username}`, `DELETE /users/{username}`, `POST /users/{username}/revoke-sessions`.
- `GET /audit` (operator audit), `GET /admin/audit`, `GET /admin/retention`, `POST /admin/retention/run`, `GET /admin/database`, `DELETE /admin/sessions/{session_id}`, `POST /admin/reset` (full purge).
- `GET /operations` — operations board data.

### Video, jobs, live webcam, RTSP
- `POST /videos/upload` — multipart video upload; returns upload id metadata.
- `POST /jobs` — create sample/upload analysis job (`source.kind`, `source.ref`, optional `max_frames`, `scene_profile_id`); `GET /jobs`, `GET /jobs/{job_id}`, `POST /jobs/{job_id}/cancel`; `WS /jobs/{job_id}/ws` sends progress.
- `POST /live/sessions`, `GET /live/sessions`, `GET /live/sessions/{live_id}`, `POST /live/sessions/{live_id}/frames` (multipart frame), `POST /live/sessions/{live_id}/stop` (persist session), `POST /live/sessions/{live_id}/cancel`.
- `GET /rtsp/cameras`, `GET /rtsp/sessions`, `POST /rtsp/sessions`, `GET /rtsp/sessions/{rtsp_id}`, `POST /rtsp/sessions/{rtsp_id}/stop`, `POST /rtsp/sessions/{rtsp_id}/cancel`.

### Sessions, tracks, anomalies, alerts, media, scene, evaluation
- `GET /sessions` (filters kind/synthetic/has_labels/has_anomalies/q/since/until/sort/limit/offset), `GET /sessions/{session_id}`, `GET /sessions/{session_id}/summary`.
- `GET /sessions/{session_id}/tracks`, `GET /sessions/{session_id}/tracks/{track_id}`, `GET .../movement`, `GET .../observations`, `GET .../trajectory`, `GET .../frames`.
- `GET /sessions/{session_id}/anomalies` (filters level, event type, track, search, sort, pagination), `GET /sessions/{session_id}/anomalies/{event_id}`, `POST /sessions/{session_id}/anomalies/{event_id}/review` (confirm / false_positive / needs_review / resolved with note and reviewer).
- `GET /sessions/{session_id}/alerts`, `GET /sessions/{session_id}/alerts/{alert_id}`, `POST /sessions/{session_id}/alerts/{alert_id}/review` (confirmed / false_alert / needs_review / resolved).
- `GET /sessions/{session_id}/media`, `GET /sessions/{session_id}/object-evidence`, `GET /sessions/{session_id}/crops/{track_id}`, `GET /sessions/{session_id}/frames/{frame_number}` (annotated/original preview image).
- `GET /sessions/{session_id}/scene` — calibration, speed baseline, direction/flow, deviations, zone activity, density.
- `GET /sessions/{session_id}/evaluation` — labels/scoring/ROC/confusion metrics; `POST /sessions/{session_id}/labels`, `DELETE /labels`; `GET .../tracking-evaluation`; `POST/DELETE .../tracking-ground-truth`; `GET .../coverage`; `GET .../export/csv?dataset=events|tracks`; `GET .../report?download=true|false`.
- `GET /evaluation/datasets`, `GET /evaluation/datasets/template`, `GET /evaluation/annotation-instructions`, `GET /evaluation/runs`, `GET /evaluation/runs/{run_id}`, `GET /evaluation/runs/{run_id}/report`, `POST /evaluation/runs`.

### Zones, cameras, scene profiles
- `GET /zones`, `POST /zones`, `PUT /zones/{zone_id}`, `DELETE /zones/{zone_id}`, `GET /sessions/{session_id}/zone-events`.
- `GET /cameras`, `GET /cameras/{camera_id}`, `POST /cameras`, `PUT /cameras/{camera_id}`, `DELETE /cameras/{camera_id}`.
- `GET /scenes/templates`, `GET /scenes`, `POST /scenes`, `GET /scenes/{profile_id}`, `PUT /scenes/{profile_id}`, `DELETE /scenes/{profile_id}`; calibration endpoints: `GET /scenes/{profile_id}/calibration`, `GET .../calibration/history`, `POST .../calibration/start`, `POST .../calibration/samples`, `POST .../calibration/complete`, `POST .../calibration/reset`, `POST .../calibration/import-session`.

Example — create job request:
```json
POST /api/v1/jobs
{"source": {"kind": "sample", "ref": "anomaly_clip.mp4"}, "max_frames": null}
```
Response 202:
```json
{"job": {"job_id": "job_...", "state": "queued", "stage": "queued", "progress": {"percent": null}}}
```
Typical session summary response contains `session`, `source`, `processing`, `counts`, `levels`, `shares`, `limitations`. Anomaly detail includes `structured_evidence`, `alert`, `review`, `zone_events`. Endpoints read from SQLite after a completed job; job progress uses WebSocket messages with state/stage/processed/total counters. Exact response fields are defined in `src/api/analytics_schemas.py` and `src/api/schemas.py`. Frontend components that use endpoints are mapped in Part 5 and `frontend/src/lib/api.ts`.

---

# PART 10: ALL ALGORITHMS AND MATHEMATICAL CONCEPTS

1. **Image and frame representation.** An image is a grid of pixels. OpenCV stores BGR uint8. HSV separates hue (0–179 in OpenCV), saturation (0–255) and value (0–255). A video is a sequence of frames with frame index and time.
2. **Bounding box and centroid.** Box `(x, y, w, h)` top-left plus width/height. Centroid `(cx, cy) = (x + w/2, y + h/2)`. Source: `ObjectDetection`.
3. **IoU.** Intersection area / union area of two boxes, used in NMS and tracker matching. Example: boxes overlap 20×20=400 px², areas 1000 each → IoU = 400/(1000+1000−400)=0.25. Source: `TrackManager._iou`.
4. **HSV colour thresholding.** For each configured range `(h_lo,s_lo,v_lo,h_hi,s_hi,v_hi)`, `cv2.inRange` creates a 0/255 mask; red wraps around hue 0 and is split into two ranges and OR-ed. Source: `HSVColorDetector.mask`.
5. **Contour shape classification.** `cv2.findContours`, area filter, `cv2.approxPolyDP` with epsilon = 0.02×perimeter. Circularity = `4πA/P²`; if ≥0.80 → circle; 3 vertices → triangle; 4 vertices with aspect near 1 → square else rectangle; >4 → polygon. Source: `ShapeDetector.classify`.
6. **Displacement, speed, velocity.** Displacement vector `(dx, dy) = (x2−x1, y2−y1)`; distance `d = sqrt(dx²+dy²)`; speed = d / dt in px/s; velocity components = dx/dt, dy/dt. Bearing = atan2(−dy, dx), 0° right, CCW positive (image y grows down). Example: 10 px in 1/30 s = 300 px/s.
7. **Acceleration.** `a = (v_now − v_prev)/dt` px/s². `TrackFeatureExtractor._acceleration` compares mean speed of the recent 5-frame window and previous 5-frame window to reduce noise. The rule fires at |a| ≥ 1200 px/s².
8. **Kalman filter.** State `X = [cx, cy, w, h, vx, vy]^T`; transition F adds `dt*vx` to cx and `dt*vy` to cy; `dt=1.0` per frame in this implementation. Predict: `X = F X`, `P = F P Fᵀ + Q`; Q diagonal 0.1 with velocity process noise 2.0. Measurement `Z = [cx, cy, w, h]`; H selects first four states; update `y = Z − H X`; `S = H P Hᵀ + R` (R=12 I); `K = P Hᵀ S⁻¹`; `X = X + K y`; `P = (I − K H) P`. Source: `KalmanBox`. It smooths boxes and predicts missing positions.
9. **Hungarian assignment.** Cost matrix C between tracks and detections: `C = distance − 20×IoU + 25×hist_distance` (hist_distance = L1/2 between normalised appearance histograms). `scipy.optimize.linear_sum_assignment` finds minimum-cost one-to-one matching; gate rejects pairs with centroid distance >120 px (second tier 90 px or 20 px floor). Source: `TrackManager._cost_matrix/_associate`.
10. **Track lifecycle and debounce.** A new track starts hits=1; each matched frame hits+1, misses=0; unmatched misses+1; confirmed after hits ≥ min_hits (3 file / 2 live); archived after misses > max_age (12). Appearance is 12-bin histogram (8 hue + 4 saturation). ReID requires gap ≤45 frames, distance ≤240 px, histogram distance ≤0.35, compatible class. Source: `TrackManager.update`, `_reidentify`.
11. **Trajectory statistics.** Path length `L = Σ sqrt((x_i−x_{i−1})² + (y_i−y_{i−1})²)`; net displacement `D = ||p_last − p_first||`; straightness = D/L; revisit ratio = 1 − unique_cells/total_cells on 8×8 relative grid; cumulative turn = sum of absolute heading differences; stop time = count(speed <5 px/s)/fps. Source: `TrajectoryFeatures.from_track`.
12. **Calibration statistics.** Speed p10/p50/p90 via `numpy.percentile`; mean/std via numpy; 8 octants E/NE/N/NW/W/SW/S/SE; dominant directions are octants with share ≥20% and at most top two; `flow_share = sum of dominant shares`; ready condition tracks≥2 AND observed_seconds≥12.0 AND samples≥30. Source: `ScenarioCalibrator`.
13. **Rule scoring.** Each rule emits severity `s`; rule score = `Σ s_i × 0.7^i` after sorting descending, capped at 1.0. Example severities [0.8, 0.5] → 0.8 + 0.5×0.7 = 1.15 → cap 1.0. Source: `AnomalyFusion.fuse`.
14. **Isolation Forest.** Ensemble of 80 random isolation trees; each tree recursively splits features at random; anomalous points have shorter average path length. `decision_function` gives normal >0 and anomalous <0. Global score = `clip(0.5 − df/0.4 × 0.5, 0, 1)` (maps −0.2..0.2 to 1..0). Per-track score: robust deviation `z_j = |v_j − median_j| / max(IQR_j, 1)`; max z / 4 clipped 0..1; ML score = max(global, per-track). The forest refits every 60 observations after at least 30 samples; contamination 0.08; RobustScaler standardises features. Source: `IsolationAnomalyDetector`.
15. **Scene-relative score.** Speed ratio vs p90 adds 0.4 (>1.5), 0.2 (>1.2), or slow 0.2 (<p50/4 and >1); heading beyond 70° from dominant angle adds 0.3 when flow share ≥0.30; beyond tolerance+45° adds 0.15; capped 1.0. Source: `calibrator.scene_relative`.
16. **Fusion and bands.** `S = 0.45 S_rule + 0.35 S_ml + 0.20 S_scene`. Normal if <0.40; Suspicious if ≥0.40 and <0.75; Irregular if ≥0.75. Example rule=0.9, ml=0.6, scene=0.4 → 0.405+0.21+0.08=0.695 → Suspicious. Source: `config.AnomalyConfig`, `fusion.py`.
17. **Zone geometry.** Rectangles use relative coordinates 0..1 of frame size; polygon point-in-polygon uses ray casting; `Zone.contains` scales to frame. Source: `src/zones/model.py`.
18. **Evaluation metrics.** Detection matching one-to-one per frame with IoU ≥ threshold (default 0.5), descending IoU with deterministic tie-break; TP/FP/FN; precision = TP/(TP+FP), recall = TP/(TP+FN), F1 = 2PR/(P+R), accuracy = (TP+TN)/(TP+FP+FN+TN), FPR = FP/(FP+TN), FNR = FN/(FN+TP). Anomaly positive if level Suspicious/Irregular/Anomaly. ROC-AUC computed from score/label pairs; unavailable reason if one class only. Tracking metrics: IDF1 = 2 IDTP/(2 IDTP + IDFP + IDFN); HOTA = sqrt(detection accuracy × association accuracy); identity switches between consecutive visible GT frames; fragmentation. Source: `src/evaluation/evaluation.py`, `advanced.py`, `tracking_metrics.py`.
19. **mAP.** Average precision from ranked detections per class using IoU matching, mean over classes; unavailable if GT lacks class labels. Source: `advanced.py::_mean_average_precision`.
20. **Performance metrics.** Processing FPS = frames/wall seconds; inference FPS = frames/inference time; latency; CPU% relative to one core; RSS peak MB; queue depth. Source: `observability/performance.py`, `docs/PERFORMANCE_REPORT.md`.

All distances are pixel units and speeds px/s. There is no homography, no real-world metre conversion and no camera intrinsic calibration.

---

# PART 11: COMPLETE EVALUATION AND PERFORMANCE REPORTS

**Accuracy status:** real-world detection/tracking/anomaly accuracy is **NOT YET MEASURED**. No labelled CCTV clips ship. `datasets/README.md`, `docs/EVALUATION_GUIDE.md`, API dataset status and `evaluation_runs` enforce this. Do not claim an accuracy, precision or F1 number on real footage.

**Implemented evaluation metrics:** detection precision/recall/F1/mean matched IoU; anomaly precision/recall/F1/FPR/confusion matrix; per-class category accuracy/confusion; mAP@IoU; ROC-AUC and ROC points from fused scores; event-level anomaly episodes; tracking IDF1, HOTA, detection accuracy, association accuracy, ID switches, fragmented/mostly/partly tracked tracks, mean coverage, distance; processing/fps metrics in benchmark reports. Session UI can also compute label agreement when a user labels observations manually. These are tools; without verified labels they show "NOT YET MEASURED" or an unavailable reason.

**Measured performance (Stage 13 report, 2026-12-15, 2 logical CPU cores, Python 3.12.3, OpenCV 4.14 CPU, process RSS ~624.7 MiB):**

| Workload | Input size | Model load ms | Inference FPS | ms/frame | CPU% | Peak RSS |
|---|---|---|---|---|---|---|
| 640×360 | 512 | 25.8 | 12.74 | 78.5 | 138.5 | 517.1 MiB |
| 640×360 | 416 | 16.3 | 16.52 | 60.5 | 140.5 | 517.1 MiB |
| 1280×720 | 512 | 18.4 | 12.47 | 80.2 | 141.1 | 523.4 MiB |
| 1280×720 | 416 | 6.3 | 18.34 | 54.5 | 152.9 | 523.4 MiB |

The model loads once per process and is shared with a lock because OpenCV DNN is not thread-safe. 416 is opt-in via `NEURAL_YOLO_INPUT_SIZE`; the accuracy trade-off is not measured, so 512 is default.

**File analysis measured:** `normal_traffic.mp4` 300 frames → 26.02 process FPS, 38.4 ms/frame, 11.809 s end-to-end, DB save 0.221 s, peak 2 tracks, CPU 122.4%, peak RSS 576.7 MiB. `anomaly_clip.mp4` 420 frames → 22.58 process FPS, 44.3 ms/frame, 18.96 s end-to-end, DB save 0.267 s, peak 3 tracks, CPU 112.1%, peak RSS 616.2 MiB. These synthetic clips use colour/contour detection, not YOLO.

**Queue/API measurements:** one worker queue=4: 10 submitted, 5 accepted, 5 refused, 5 completed, 0.969 s; two workers queue=4: 6 accepted, 6 completed, 0.776 s. Bounded frame queue maxsize 3 dropped 997 of 1000 puts, time 0.89 ms. HTTP latency measured on a live server: `/health` 200 mean 5.0 ms; `/api/v1/auth/status` mean 5.5 ms; `/api/v1/sessions` mean 13.0 ms; `/api/v1/performance` mean 8.4 ms; `/api/v1/cameras` mean 10.1 ms; `/api/v1/system` mean 31.5 ms.

**Not measured:** real detection accuracy, tracking accuracy on real footage, anomaly accuracy on real footage, GPU inference, physical webcam FPS, physical RTSP latency, long-run memory under multi-user load, cloud deployment latency. Suggested future metrics include MOTA/MOTP (not currently calculated), HOTA/IDF1 (calculated when tracking GT is supplied), ROC-AUC (calculated when labels/scores are available). The older slide claim "15.2 s / ~28 fps" differs from this report; use the measured report values when asked.

---

# PART 12: COMPLETE TESTING AND QUALITY ASSURANCE

Backend test modules (38) cover Phase 1 preprocessing, Phase 2 detection, Phase 3 tracking, Phase 4 extraction/calibration/repository, Phase 5 anomaly, Phase 6 pipeline E2E, Phase 8 analysis, Stages 4–16 movement, tracking, detection, profiles, live/RTSP, cameras/operations, database, auth, evaluation, performance, deployment, security/ops, alerts/evidence/zones, API console/live/phase1/phase2/phase3/project/purge, Phase 14/15 evaluation/persistence/benchmark, session engine and integration restart. Frontend has 31 test files and 216 test calls.

Final recorded baseline in `docs/FINAL_IMPLEMENTATION_BASELINE.md` and `docs/FINAL_QA_REPORT.md`: backend `.venv/bin/python -m pytest tests -q` → **477 passed, 0 failed, 1 warning in 130.24s**; frontend `npm test` → **31 files / 212 tests passed**; `npm run typecheck` exit 0; `npm run build` success; deployment verification local production mode → 22 passed; session persistence after restart → 10 passed.

Each test module follows its stage purpose: preprocessing tests check decode/blur/masks; detection tests check HSV/shape/contour; tracking tests check Kalman/Hungarian/IDs; anomaly tests check rules/forest/fusion; zone tests check events/evidence/review; database tests check schema/migrations; auth tests check login/RBAC/CSRF; evaluation tests check metrics/ROC/mAP; performance tests check caps; deployment tests check production config; security/ops tests check retention/backup; integration restart test starts/stops server and checks persisted session. Frontend tests check page rendering, loading/empty/error states, interactions, API calls, navigation and presentational contracts.

Reliability methods: Pydantic validation, error envelopes, startup migrations, transactions, bounded queues/buffers, cooperative cancellation, graceful shutdown, CSRF, RBAC, rate limiting, error monitor, audit log, retention/backups, health/readiness endpoints and explicit unavailable/null fields. Failure in a test indicates a contract break; do not weaken assertions to make it pass.

---

# PART 13: ALL PROJECT LIMITATIONS

## 13.1 Computer Vision
- Lighting/colour: HSV thresholds break under dim light, white balance or hue changes; shadows/reflections create false blobs. Present. Improve with learned detection or adaptive colour spaces.
- Motion blur/low resolution/occlusion: small/blurred objects fall below min box/area thresholds or are missed; YOLOv4-tiny has limited small-object ability. Present. Improve with larger detector, higher resolution/input, tracking prediction.
- Camera angle/distance: pixel speed changes with perspective; no homography or metric calibration. Present. Improve with camera geometry calibration.
- Dense scenes: crowded overlapping objects can merge into one contour or cause ID switches; max 40 detections cap. Present. Improve with stronger detector/NMS/ReID.
- Colour branch has no semantic class; YOLO is limited to 12 allowed COCO classes and can miss non-COCO objects. Present. Improve by expanding classes or fine-tuning on CCTV classes.

## 13.2 Tracking
- Lost tracks/ID switches under long occlusion or similar appearance. Mitigated by Kalman prediction, coasting 12 frames, appearance ReID 45 frames, but not solved. Present. Improve with learned ReID embeddings (DeepSORT/OC-SORT style).
- Similar-looking objects can swap IDs because appearance is a simple HSV histogram. Present. Future: learned ReID.
- Long-term tracking is bounded by trajectory deque 400 and DB session size; tracks archive after misses. Present. Future: persistent camera-level identity (privacy-sensitive).

## 13.3 Anomaly Detection
- False positives from unusual but legitimate running, camera panning, reflections, jitter or strict zone rules. Present; scores are review signals. Improve with labelled validation and threshold tuning.
- False negatives for anomalies outside speed/direction/acceleration rules or zone policy. Present. Improve with temporal learned models or richer features.
- Calibration dependency: before ready, scene score is 0; calibration takes 12 s/2 tracks/30 samples, so short clips cannot calibrate. Present; UI shows readiness. Improve with camera-level calibration import/reuse.
- Threshold sensitivity: many constants in `config/config.py`. Present; tunable, not optimised on real data. Improve with measured validation.
- Generalization: thresholds learned online are not validated across sites; Isolation Forest resets per run. Present. Future: persistent scene baselines/per-camera calibration.

## 13.4 Performance
- CPU YOLOv4-tiny ~12.5 FPS at 512 on measured 2-core VM; GPU not verified. Live webcam likely below real-time on weak machines. Present. Improve: 416 input, stride, GPU/CUDA/OpenVINO, smaller model.
- Memory: peak RSS ~523 MiB detector and ~617 MiB file analysis; Render free 512 MB cap caused limits (uploads 32 MB, frames max 1500, previews bounded). Present. Improve: streaming architecture, lower buffers.
- Large videos/concurrency: single job worker default, single SQLite writer, queue limit; multiple users can queue/refuse. Present. Improve: workers, PostgreSQL, object storage.

## 13.5 Application
- Formats depend on OpenCV build; upload whitelist is strict; unusual codecs fail. Present. Future: ffmpeg transcode.
- Storage: uploads TTL and retention; SQLite on persistent disk single instance; no horizontal scaling. Present. Future: object storage + PostgreSQL.
- Deployment: Docker/Render/Vercel configs exist; real cloud deployment not performed; TLS termination not tested here. Present. Future: managed deployment.
- Security: auth/RBAC/CSRF/cookies/rate limits/headers implemented, but no external penetration test; admin bootstrap file must be protected; no SSO/MFA. Present. Future: MFA/SSO, external audit.
- Network: browser API depends on network; webcam needs HTTPS/localhost. Present.

## 13.6 Research
- Dataset: no labelled real CCTV data; only synthetic samples. Present. Future: collect lawful consented footage across lighting/camera conditions.
- Ground truth: no verified test split ships; labels exist only if operator creates them or a dataset manifest is added. Present. Future: annotate and freeze test split.
- Benchmark: UCF-Crime/UCSD etc are in literature but not downloaded; no comparison numbers. Present. Future: run reproducible benchmark.
- Experimental validation: performance measured on a VM; no accuracy validation. Present. Future: independent train/val/test, ablations, cross-site generalization.
---

# PART 14: FUTURE SCOPE

Realistic next steps:
1. **Collect and annotate lawful CCTV test data** using `datasets/annotation_instructions.md`; run `scripts/run_dataset_evaluation.py`; report detection, tracking and anomaly metrics separately. Changes dataset/evaluation config, not engine logic.
2. **Complete camera-level calibration reuse**: bind each camera to a scene profile and apply its calibration gate consistently to sessions/live runs; store baseline statistics per camera. Modify `src/scenes/*`, `src/core/analysis_service.py`, `src/pipeline.py`.
3. **Improve tracking** with a learned ReID embedding or OC-SORT-style recovery; current system uses a handcrafted HSV histogram. Modify `src/tracking/track_manager.py` and add model dependency.
4. **Better object detection**: fine-tune a small YOLO model on CCTV person/vehicle classes or add YOLOv8/RT-DETR; replace/augment `YoloObjectDetector`. Needs dataset and CPU/GPU benchmarking. Keep current OpenCV path as fallback.
5. **GPU/edge acceleration**: verify CUDA/OpenCL target (env `NEURAL_YOLO_TARGET` exists), lower input size, quantisation, edge deployment. Modify detector settings and performance tests.
6. **Real-time notifications**: email/webhook/Slack alert on irregular events and zone violations. Add notification service/outbox; current system has UI alerts only.
7. **Multi-camera monitoring**: camera registry and live/RTSP capture exist, but no central multi-view fusion or cross-camera identity. Add ingest manager, cross-camera timeline and storage scaling.
8. **Scalable persistence**: PostgreSQL, migrations, object storage; current SQLite is single writer. Modify repository/stores and deployment.
9. **Deployment hardening**: real Render/Vercel/HTTPS test, backup restore drill, observability metrics, structured logging, rate-limit tuning.
10. **Advanced analytics UI**: trend comparison, evidence CSV export, review analytics, operator dashboards.

Advanced research possibilities: deep video anomaly models (autoencoders, 3D-CNN, two-stream, transformers, VLMs), explainability methods (SHAP/attention/verbalized prompts), trajectory prediction (LSTM/Transformer), pose-based anomaly detection, federated/privacy-preserving learning, edge inference, homography/world-coordinate calibration, multi-camera re-identification. None of these is implemented today.

---

# PART 15: COMPLETE DEVELOPMENT JOURNEY

From `CHANGELOG.md`, git history and docs: the project started as a Python OpenCV engine (video input, preprocessing, HSV detection, tracking). Early phases added Kalman/Hungarian tracking, movement features, self-calibration, rule engine, Isolation Forest and fusion, then the pipeline with SQLite logging and OpenCV visualization. Later stages added FastAPI and the React console, uploads/jobs, session analytics, tracks/anomalies/scene pages, media frames, exports and reports. Stages 2–6 (2026-12-09 to 12-14) added typed zones, structured evidence/review, advanced movement metrics, robust multi-object tracking, pretrained YOLOv4-tiny detection with honest classes, scene profiles/calibration gates, live webcam/RTSP capture and database persistence. Stages 7–10 added scene profiles, live/RTSP, console surfaces and migrations. Stage 11 added authentication/RBAC/privacy; Stage 12 evaluation framework and benchmark runner; Stage 13 performance measurement, caps and retries; Stages 14–18 QA, deployment architecture, security/ops and final baseline. Recent commits fixed evaluation ROC/report/UI, live detection/tracking merging, zone access rules, deep-link serving, cloud preview hosts and production limits. The current working tree has uncommitted UI/engine polish from later work (Evaluation & Reports redesign, login/form styling, alert review fields); nothing was committed or deployed during this documentation task. Git log shows the progression from the original engine through API/console, live detection, reports, ROC, zones, deployment and current baseline. This history is reconstructed from repository evidence, not invented.

---

# PART 16: MASSIVE COMPLETE PROJECT WORKFLOW DIAGRAM AND SEPARATE DIAGRAMS

```mermaid
flowchart TD
  S0[Start FastAPI + Vite] --> S1[Load config/config.py and env]
  S1 --> S2[Run SQLite migrations schema v8]
  S2 --> S3[Start JobManager and auth bootstrap]
  S3 --> S4[Browser opens React SPA]
  S4 --> S5{Signed in?}
  S5 -->|no| S6[Login page POST /auth/login]
  S6 -->|fail| S7[Show error; stay on login]
  S6 -->|success| S8[Set HttpOnly session + CSRF]
  S5 -->|yes| S8
  S8 --> U[Operator chooses workflow]
  U --> U1[Upload video or sample]
  U --> U2[Live webcam frames]
  U --> U3[RTSP capture]
  U --> U4[View stored session analytics]
  U1 --> V1{Upload valid extension MIME magic container decode size?}
  V1 -->|no| E1[4xx JSON error; no job]
  V1 -->|yes| V2[POST /jobs create job]
  V2 --> V3{Queue accepts?}
  V3 -->|no 429/409| E2[Show job error]
  V3 -->|yes| V4[Worker decodes frames]
  U2 --> L1[POST /live/sessions + frames]
  U3 --> R1[POST /rtsp/sessions]
  V4 --> P1[Preprocess frame]
  L1 --> P1
  R1 --> P1
  P1 --> D1{Detection route}
  D1 -->|synthetic sample| D2[HSV colour + contour shape]
  D1 -->|real file probe hit| D3[YOLOv4-tiny 12-class allowlist]
  D1 -->|real file no hit| D2
  D1 -->|live/RTSP| D4[YOLO + KNN motion + colour merge]
  D2 --> T1[TrackManager Kalman predict + Hungarian]
  D3 --> T1
  D4 --> T1
  T1 --> T2{Confirmed and matched?}
  T2 -->|no| T3[Coast or archive; no result row]
  T2 -->|yes| F1[Feature extraction speed heading accel]
  F1 --> F2[Trajectory and movement profiles]
  F2 --> C1[Calibrator baseline and scene score]
  C1 --> C2{Calibration ready?}
  C2 -->|no| C3[Scene score 0; ready false]
  C2 -->|yes| C4[Use p90 and dominant flow]
  C3 --> A1[RuleEngine + Isolation Forest]
  C4 --> A1
  A1 --> A2[Fusion 0.45/0.35/0.20]
  A2 --> A3{Normal / Suspicious / Irregular}
  A3 --> A4{Calibration gate limits Irregular?}
  A4 -->|yes| A5[Reduce to Suspicious calibration_limited]
  A4 -->|no| A6[Keep verdict]
  A5 --> Z1[Zone events + evidence + alert episode]
  A6 --> Z1
  A3 --> Z1
  Z1 --> V5[Annotate frame boxes trails headings badge]
  V5 --> V6{SQLite persistence ok?}
  V6 -->|no| E3[Job failed; error shown; rollback]
  V6 -->|yes| V7[Store session rows and previews]
  V7 --> V8[API returns summary/tracks/anomalies/scene/media/evaluation]
  V8 --> V9[React renders tables charts trajectories report]
  V9 --> V10[Operator reviews labels/alerts and exports CSV/Markdown]
```

### Separate diagrams (actual implementation)

**1. System architecture:** see Part 3 Mermaid. Browser → FastAPI → engine/DB; read endpoints use repository/analytics; missing model falls back to colour.

**2. Object detection:** frame → BGR blur → real path: YOLO blob 512 → DNN forward → confidence/class allow-list/size filter → NMS → boxes; synthetic/fallback path: HSV mask → clean mask → contours → area filter → bbox/centroid/colour/shape; live path: union YOLO + KNN motion + colour and deduplicate by IoU >0.30/centroid inside box, max 16 fallback candidates.

**3. Object tracking:** detections split high/low tier → Kalman predict all tracks → Hungarian high assignment cost distance−20·IoU+appearance → gate 120 px → unmatched tracks matched low tier gate 90 px → misses increment/archive after 12 → unmatched high try ReID dead tracks (gap ≤45, distance ≤240, hist ≤0.35) → duplicate suppression IoU >0.35 → new tentative ID → confirm after hits ≥3/2 → snapshot.

**4. Movement and trajectory:** track positions → dt from timestamps/fps → speed displacement/dt → bearing atan2(−dy,dx) → acceleration window difference → heading change → trajectory aggregates path/net/straightness/revisit/turns/stops → `TrackMovementAnalyzer` stops, repeated paths, back-forth, circle, loitering, proximity, groups, disappearance.

**5. Scene calibration:** collect snapshots → require ≥2 tracks, ≥12 s, ≥30 samples → p10/p50/p90/mean/std, 8-octant histogram, dominant directions share ≥20%, flow share → scene_relative score → save snapshot; optional scene profile calibration start/samples/complete/gate/import-session.

**6. Anomaly detection:** rules + Isolation Forest + scene score → rule sum severity×0.7^i → weighted fusion → thresholds 0.40/0.75 → explanation top rules/ML/scene → optional camera gate caps Irregular to Suspicious → evidence + episode + review.

**7. Database persistence:** session result → one DB transaction → run_stats/track_events/track_summaries/track_points/calibration_snapshots/movement/coverage/evidence/alerts/zone events → commit; read APIs query rows; temporary previews live in bounded process memory and expire.

**8. API communication:** React `api.*` → fetch/XHR `/api/v1/...` with credentials + CSRF → FastAPI middleware (CORS, auth, rate/body limits, error monitor) → route validation → service/repository → JSON/CSV/MD/image or WebSocket progress.

**9. Frontend rendering:** route → page → `useResource`/state → API payload → loading/empty/error/content → panels/metrics/SVG charts/tables/trajectory canvas; forms send mutations and refresh; errors use `describeError`.

**10. Error handling:** invalid upload/job → 4xx envelope → UI error panel; model missing → detector unavailable → colour fallback; calibration not ready → scene score 0 and readiness false; calibration insufficient with camera profile → verdict capped Suspicious; DB/worker failure → job failed + error; API down → offline banner; missing data → null + reason.

---

# PART 17: EXPLAIN THE PROJECT AS IF TEACHING A SCHOOL STUDENT

**Level 1 — simple.** Imagine a school CCTV camera. Our program watches the video like a careful prefect. It draws a box around each moving or brightly coloured object and gives it a roll number. It joins the box positions into a path. It learns how fast and which way things usually move in that camera. If one object moves much faster, goes the wrong way, or stays in a restricted area too long, the program marks it suspicious or irregular and writes down why. A human then checks it. The program does not decide guilt.

**Level 2 — beginner technical.** A video is many photos (frames) shown quickly. OpenCV reads each frame. A pretrained neural network called YOLOv4-tiny looks at a frame and says "person", "car" etc. with a confidence. For simple drawn videos we use colour masks and shape rules instead. A tracker compares new boxes with predicted boxes from the previous frame and links them with a number. Speed = distance divided by time; direction = an angle. The scene calibrator records typical speeds and directions. Rules, an Isolation Forest and the scene baseline produce three scores, combined with weights 0.45, 0.35 and 0.20. Results are saved in SQLite and shown in a React website.

**Level 3 — intermediate.** The system is a layered pipeline. `VideoSource` decodes frames; `Preprocessor` blurs and converts to HSV/grayscale; detection has three routes (YOLO COCO DNN, HSV contour, KNN motion). Each detection gets bbox, centroid, class/confidence or colour/shape, and an HSV appearance histogram. `TrackManager` predicts with a 6-state Kalman filter, matches with Hungarian assignment on distance/IoU/appearance, confirms after min_hits, coasts for max_age and tries appearance ReID. Features compute speed, bearing, acceleration, heading change, trajectory stats and rich movement patterns. Calibration learns speed percentiles and 8-octant flow; rules, Isolation Forest and scene score fuse into Normal/Suspicious/Irregular. Zones add typed policy events. Evidence, alerts and reviews are stored in SQLite schema v8; FastAPI exposes REST and WebSocket APIs; React pages render analytics and downloads.

**Level 4 — advanced technical.** The implementation is a streaming, stateful CV analytics engine with per-run calibration and deterministic fusion. YOLOv4-tiny (Darknet cfg/weights, COCO names) runs through OpenCV DNN at 512×512, confidence floor 0.15/class threshold 0.25, NMS 0.45, allow-listed 12 classes. Synthetic fallback uses HSV high-saturation masks, morphological opening, connected-component cleanup, contour area filtering and `approxPolyDP` shape classification. Live/RTSP adds KNN background subtraction with mask accumulation/dilation and candidate merging. Tracking uses a constant-velocity Kalman filter with state `[cx,cy,w,h,vx,vy]` and `linear_sum_assignment` on a cost combining centroid distance, IoU and HSV histogram distance, two-tier confidence association, coast/archive and appearance ReID. Movement combines `TrackFeatureExtractor` and `TrackMovementAnalyzer` with timestamp-based EMA smoothing. Online calibration computes empirical percentiles and octant flow; scene score, rules and an online Isolation Forest (`RobustScaler`, 80 trees, contamination 0.08, refit every 60 obs) are fused linearly. The verdict bands and camera calibration gate are explicit. Zone geometry is relative-coordinate rectangle/polygon with ray casting. Evaluation implements per-frame greedy IoU matching, anomaly PR/F1, ROC-AUC from scores, per-class mAP and HOTA/IDF1 tracking metrics. No custom model is trained; accuracy on real footage is unmeasured. Performance is bounded by CPU inference and SQLite single-writer architecture; scalability requires GPU and PostgreSQL/object storage.
---

# PART 18: PROJECT VIVA QUESTIONS AND ANSWERS

## A. Basic project questions (1–10)
1. **What is the project title?** Intelligent Irregular Object Tracking and Scene-Aware Anomaly Detection Using Computer Vision.
2. **What is the product name?** NEURAL COMMAND.
3. **What does the system do in one line?** It detects and tracks objects in video, learns the scene's normal motion, scores unusual movement with explanations, and shows/stores the evidence.
4. **What domain is it for?** CCTV surveillance and security video analysis in four profiles: banking, college campus, restricted area and general building security.
5. **Is it only a traffic project?** No. `normal_traffic.mp4` is a sample clip; the system handles people/objects/CCTV scenes.
6. **What is the main input?** Recorded video file/sample, browser webcam frames or RTSP frames.
7. **What is the output?** Annotated frames, sessions, tracks, trajectories, anomaly events, zone events, calibration statistics, evaluation data and CSV/Markdown exports.
8. **Where is data stored?** SQLite `data/app_data.db`, schema version 8.
9. **What is the frontend?** React 19 + TypeScript + Vite console.
10. **What is the backend?** FastAPI service with a Python OpenCV/scikit-learn engine.

## B. Problem statement and objectives (11–18)
11. **Why do we need this project?** Human CCTV monitoring is tiring and inconsistent; fixed thresholds do not adapt to scenes; scores without reasons are hard to trust.
12. **What is the research problem?** Learn normal movement from the scene itself, compare individual and surrounding movement, and produce an explainable verdict without labelled anomaly training data.
13. **What are the main objectives?** Detect, track, measure movement, learn scene baseline, detect anomalies, explain results, persist and expose them, and evaluate.
14. **Does it use labelled anomaly data?** No for detection/scoring; labels are optional for evaluation.
15. **What is the expected result?** A working end-to-end pipeline with explainable outputs; accuracy remains unmeasured until labelled real clips are added.
16. **What is the main contribution?** Integration of pretrained object naming, classical CV fallback, multi-object tracking, online scene calibration, three-channel explainable scoring, zones/evidence/review, API/console and evaluation.
17. **Is it first of its kind?** No. Do not claim that.
18. **What is the system's scope limit?** It is decision support; flagged events need human review and do not prove crime or intent.

## C. Computer Vision (19–26)
19. **What is a pixel?** One small colour value in an image grid.
20. **What is a frame?** One image in a video sequence.
21. **What colour format does OpenCV use?** BGR, with HSV and grayscale converted by functions.
22. **What is HSV?** Hue (colour), Saturation (colour strength), Value (brightness).
23. **What preprocessing is done?** Gaussian blur kernel 5, HSV and grayscale conversion, morphological opening and small-blob removal.
24. **What is a contour?** A curve joining boundary points of a shape in a mask.
25. **What is morphological opening?** Erosion followed by dilation; it removes small noise from a binary mask.
26. **What is perspective limitation?** The same real object far from the camera moves fewer pixels, so speeds are in px/s not metres per second.

## D. Object detection (27–38)
27. **Which object detector is used?** Pretrained YOLOv4-tiny COCO through OpenCV DNN.
28. **Was this detector trained by you?** No. It is a pretrained model; we did not train or fine-tune it.
29. **Where are model weights?** `models/yolov4-tiny.weights`, `yolov4-tiny.cfg`, `coco.names`.
30. **What input size is used?** 512×512 by default; 416 is opt-in via env.
31. **What is confidence threshold?** 0.25 for a named class; 0.15 floor for uncertain observations.
32. **What is NMS?** Non-maximum suppression removes overlapping duplicate boxes above IoU 0.45.
33. **What classes are allowed?** 12: person, backpack, handbag, suitcase, umbrella, chair, bench, car, truck, bus, motorbike, bicycle.
34. **What is the colour/contour detector?** It thresholds HSV colour ranges and names shapes by vertices/circularity; used for synthetic samples and fallback.
35. **What does the colour detector report?** Colour and shape only, not a semantic class.
36. **What is KNN motion detection?** OpenCV background subtractor that models moving foreground on live/RTSP frames to find dark/grey moving objects.
37. **What happens if model files are missing?** Detector sets unavailable and pipeline falls back to colour/contour; it does not crash.
38. **Does YOLO detect every object?** No. It only knows COCO classes and may miss small, blurry or occluded objects.

## E. Object tracking (39–50)
39. **What tracking algorithm is used?** Kalman filter + Hungarian assignment, a custom multi-object tracker in `src/tracking/`.
40. **What is the Kalman state?** `[cx, cy, w, h, vx, vy]`.
41. **What is the measurement?** `[cx, cy, w, h]`.
42. **What is the cost for matching?** Centroid distance − 20×IoU + appearance histogram distance weight.
43. **What is the position gate?** 120 px for high-confidence matching; 90 px (min 20) for weak tier.
44. **How is a new ID assigned?** An incrementing integer `_next_id` when an unmatched high-tier detection starts a track.
45. **When is a track confirmed?** After `min_hits`: 3 file runs, 2 live.
46. **How long can a missing track coast?** `max_age=12` frames (live uses same config).
47. **What is the two-tier association?** Confident detections match first; remaining tracks then try weak detections; weak detections cannot start tracks.
48. **What is appearance re-identification?** Recently dead tracks are recovered by HSV histogram similarity plus position and class compatibility (gap ≤45, distance ≤240, hist ≤0.35).
49. **What is appended to a track trajectory?** `(frame_idx, cx, cy)` positions, maximum 400 in memory.
50. **How are two duplicate detections prevented?** New tracks skip detections with IoU >0.35 against matched/created detections.

## F. Trajectory and movement analysis (51–60)
51. **What is a trajectory?** Ordered list of track centroid positions over frames.
52. **How is speed calculated?** Euclidean displacement between positions divided by time in seconds (px/s).
53. **How is direction calculated?** `atan2(-dy, dx)`, 0° right, counter-clockwise positive.
54. **What is heading change?** Smallest absolute angle difference between consecutive movement bearings.
55. **How is acceleration calculated?** Change in speed over time; after history, two 5-frame windows compare recent vs previous speed.
56. **What is straightness?** Net displacement / path length; 1.0 is a straight line.
57. **What is revisit ratio?** Share of positions that fall in already-visited cells of an 8×8 grid over the track's extent.
58. **What is loitering here?** Staying within about 1.5× object size for 3 seconds with mean speed <25 px/s.
59. **What is cumulative turn?** Sum of absolute heading changes; ≥540° with low straightness suggests circular motion.
60. **What is movement profile storage?** Rich per-track JSON in `track_movement`; API exposes it via `/tracks/{id}/movement`.

## G. Scene awareness and calibration (61–70)
61. **What is scene awareness?** Using scene-specific speed baseline, flow direction, zones and calibration status in judgement.
62. **How does online calibration start?** Automatically, as frames are processed.
63. **When is calibration ready?** ≥2 distinct tracks, ≥12 observed seconds, ≥30 movement samples.
64. **What baseline statistics are learned?** Speed p10, p50, p90, mean, std; direction histogram in 8 octants; dominant directions and flow share; moving fraction.
65. **What is flow share?** Share of movement in the top dominant directions (each share ≥20%, at most two octants).
66. **Where is calibration saved?** `calibration_snapshots` as versioned JSON; scene profile calibration stored in `camera_calibrations`.
67. **What happens if calibration is not ready?** Scene score is 0 and calibration readiness is false; rules/ML still run.
68. **What is a scene profile?** Camera-bound configuration with scene type, zone defaults, calibration requirements and versioned calibration.
69. **What is the conclusion gate?** If a camera profile calibration is insufficient, Irregular is capped to Suspicious with `calibration_limited` true.
70. **Does the system learn across sessions?** The run calibrator starts fresh per run; camera scene profiles can store calibration and import from a session, but per-camera reuse is partial.

## H. Anomaly detection (71–83)
71. **What are the three scoring channels?** Rules (0.45), Isolation Forest (0.35), scene-relative (0.20).
72. **What levels exist?** Normal, Suspicious, Irregular.
73. **What are the thresholds?** Normal <0.40; Suspicious 0.40–0.75; Irregular ≥0.75.
74. **Name important rules.** Excessive speed, direction against flow, erratic heading, sudden acceleration, sudden stop, loitering, repeated passage, circular motion, close proximity, zone violation, zone policy rules, zone unusual movement.
75. **How is rule severity combined?** Sorted descending; sum severity×0.7^i, capped 1.0.
76. **What features feed Isolation Forest?** Speed, heading change, acceleration.
77. **What is Isolation Forest configuration?** 80 trees, contamination 0.08, refit every 60 observations after ≥30 samples, RobustScaler.
78. **How is ML score calculated?** Max of global decision-function-mapped score and per-track robust z-score/4 clipped 0..1.
79. **How is scene score calculated?** Speed compared with p90 and direction compared with dominant flow, returning 0..1.
80. **What is the ML per-track window?** 40 observations (config `per_object_window=40`).
81. **Are anomaly scores probabilities?** No. They are bounded anomaly scores, not probabilities.
82. **Can a single noisy frame turn red?** Usually no; fusion and calibration require combined evidence; however strong rules can still fire on one observation.
83. **Does the system automatically declare a person criminal?** No. It flags unusual behaviour for human review only.

## I. Technologies and libraries (84–90)
84. **Backend language/framework?** Python 3.12 with FastAPI and Uvicorn.
85. **Frontend stack?** React 19, TypeScript, Vite, React Router 7, plain CSS design system, SVG charts.
86. **Computer vision libraries?** OpenCV (video, contours, DNN, KNN background, drawing).
87. **Data/ML libraries?** NumPy, SciPy, Pandas, scikit-learn.
88. **Database?** SQLite through Python `sqlite3`; PostgreSQL intentionally refused.
89. **Testing tools?** pytest, httpx, Vitest, jsdom, React Testing Library, TypeScript compiler.
90. **Is there a charting library?** No; charts are custom SVG components.

## J. Database and APIs (91–100)
91. **What is API base path?** `/api/v1` with unversioned legacy mirror for most routes.
92. **How does frontend talk to backend?** `frontend/src/lib/api.ts` uses `/api/v1`; Vite proxies `/api` to port 8000 in dev.
93. **What is stored per observation?** Track/frame id, level, fused/rule/ML/scene scores, speed, direction, zone/class info and why text.
94. **What are the main tables?** run_stats, track_events, track_summaries, track_points, calibration_snapshots, ground_truth, zones, zone_events, anomaly_evidence, anomaly_reviews, alert_episodes, alert_reviews, track_movement, coverage, scene profiles, cameras, users, auth_sessions, audit_log, evaluation_runs.
95. **How are jobs queued?** `JobManager` uses a bounded queue and ThreadPoolExecutor; default one worker; extra jobs rejected with 429 when full; duplicates rejected 409.
96. **How does progress reach the UI?** WebSocket `/api/v1/jobs/{job_id}/ws`.
97. **What happens after restart?** SQLite rows persist; preview images in process memory expire and are reported unavailable.
98. **How are uploads validated?** Extension, MIME, magic bytes/container family, real OpenCV decode, size and empty checks.
99. **What is stored in audit_log?** Mutating request method, path, status, client, actor/role/action and time.
100. **How are exports done?** `GET /sessions/{id}/export/csv?dataset=events|tracks` and `GET /sessions/{id}/report`.

## K. Architecture, evaluation, limitations, future (101–110)
101. **What is the entry point for video analysis?** `src/core/analysis_service.py::run_analysis`; live path uses `LiveSession`; CLI uses `scripts/run_pipeline.py`.
102. **What is the core pipeline class?** `TrackingPipeline` in `src/pipeline.py`.
103. **What is the difference between file and live detection?** File uses synthetic colour or YOLO based on probe; live uses YOLO + KNN motion + colour merge and min_hits 2, with candidate reporting.
104. **What is the evaluation matching rule?** Per-video, per-frame greedy one-to-one matching at IoU ≥0.5 by default, descending IoU tie-broken deterministically.
105. **Is real accuracy measured?** No. API says `accuracy_status: NOT YET MEASURED`.
106. **What metrics are ready for real data?** Precision, recall, F1, confusion, FPR, ROC-AUC, mAP, tracking IDF1/HOTA/ID switches/coverage, anomaly P/R/F1.
107. **What is the biggest limitation?** No labelled real CCTV accuracy validation; CPU detector speed and tracking/ReID are basic.
108. **What is the biggest security strength?** Backend RBAC, opaque hashed sessions, CSRF, rate limits, audit log, secure headers and deployment checks. No system is fully secure without external audit.
109. **What is one realistic future step?** Collect/annotate a lawful CCTV test split and measure the pipeline; then improve detector/ReID.
110. **How do you answer "is it AI or just rules?"** It uses both: pretrained YOLO is a neural network for detection, Isolation Forest is traditional ML for online anomaly scoring, and many checks are transparent rules/statistics. It does not use a trained anomaly-generation deep model.

## L. Additional questions specifically about dataset, training and detection (111–132)

111. **Which dataset did you use?** No custom dataset was collected. The detector uses pretrained YOLOv4-tiny weights trained on COCO; three local synthetic clips are demo/test inputs only.
112. **Why did you select that dataset?** COCO provides a widely used pretrained detector that runs on CPU through OpenCV DNN and recognises people/vehicles commonly seen in surveillance. It is not a CCTV-specific training set.
113. **Did you train your own model?** No. There is no training script, loss, optimizer, epoch loop or split.
114. **Why did you use a pretrained model?** Limited time, hardware and labelled CCTV data; a pretrained model gives practical object naming without training cost.
115. **What is the difference between pretrained and custom-trained?** Pretrained weights were learned by someone else on another dataset (COCO). Custom-trained means we train weights on our own labelled data; we did not do that.
116. **If no model was trained, how do you detect objects?** Pretrained YOLOv4-tiny DNN for real footage, HSV colour + contour shape rules for synthetic/fallback, and KNN motion on live/RTSP.
117. **Which computer vision techniques are used?** Gaussian blur, HSV thresholding, contours, `approxPolyDP`, connected components, background subtraction, OpenCV DNN inference, NMS, drawing.
118. **Which algorithm tracks objects?** Constant-velocity Kalman filter with Hungarian assignment and appearance re-identification.
119. **How are track IDs generated?** An incrementing integer in `TrackManager._next_id`; recovered dead tracks keep their original ID.
120. **How are trajectories calculated?** Each matched detection appends `(frame_idx, centroid_x, centroid_y)` to track positions; points are persisted in `track_points`.
121. **How does the system identify abnormal movement?** Rules + Isolation Forest + scene-relative score, fused 0.45/0.35/0.20 into three bands.
122. **Does it learn normal behaviour?** Yes, statistically during a run: speed percentiles and 8-octant flow. It does not train a neural network. Camera profiles can store calibration.
123. **What is scene calibration for?** To compare speed/heading with the current scene's own distribution, reduce fixed-threshold dependence and show when baseline evidence is insufficient.
124. **Does it compare against previously trained data?** No. Scene score compares against this run's learned baseline; Isolation Forest fits current-run motion features; pretrained YOLO only names objects.
125. **Are results from frame-by-frame analysis?** Yes, recorded frames are decoded sequentially and every reported track observation is scored.
126. **Does it support live CCTV?** It supports browser webcam and RTSP capture paths, but physical hardware was not verified in this environment. Recorded upload processing is not live CCTV.
127. **Is the app real-time?** It is streaming-capable. Measured CPU detector speed was about 12.5 FPS at 512 on a 2-core VM; do not claim guaranteed real-time on all machines.
128. **What happens when a new video is uploaded?** Frontend validates and XHR-uploads; backend validates/decodes, creates upload id, job worker runs `run_analysis`, saves session, UI polls/streams progress and loads results.
129. **Difference between traditional CV and deep learning?** Traditional CV uses hand-designed rules/features (colour masks, contours, thresholds); deep learning learns features/weights from data (YOLOv4 is deep). This project uses both plus traditional ML.
130. **What is the actual technical contribution?** An integrated explainable CPU pipeline with online scene calibration, tracking, fused scoring, zones/evidence/review, persistent API/console and evaluation tooling. Not a new deep model or first-of-kind claim.
131. **What happens if the detector misses a frame?** The Kalman track coasts using prediction; if misses exceed 12, it is archived. ReID may recover it within 45 frames using appearance.
132. **If the examiner asks for accuracy, what do you say?** Say clearly: real-world accuracy is NOT YET MEASURED because no labelled CCTV test split ships. We have software tests and CPU performance measurements only; the evaluation framework is ready.

---

# PART 19: COMPLETE PROJECT PRESENTATION AND DEFENSE PREPARATION

## 30-second introduction
"NEURAL COMMAND is an intelligent CCTV video-analysis system. It detects people and objects using a pretrained YOLOv4-tiny detector or classical OpenCV methods, tracks each object with a Kalman filter and Hungarian assignment, learns the normal speed and flow of the scene, and scores unusual movement using rules, Isolation Forest and scene comparison. Every flag has a written reason and evidence. We built the engine, SQLite persistence, FastAPI service and React console. We did not train a custom model, and real CCTV accuracy is not yet measured."

## 1-minute explanation
"Our project solves a practical surveillance problem: fixed thresholds do not adapt to different cameras, and an anomaly score without a reason is hard to review. The pipeline reads recorded, uploaded, webcam or RTSP frames, preprocesses them, detects objects with a pretrained COCO detector plus colour/contour/motion fallbacks, and tracks them with unique IDs and trajectories. It measures speed, direction, acceleration, stops, turns and dwell. During the run it calibrates the scene using speed percentiles and 8-octant flow. Rules, an Isolation Forest and scene-relative scoring are fused with weights 0.45, 0.35 and 0.20 into Normal, Suspicious and Irregular. Typed zones add entry, dwell and policy events. The evidence is stored in SQLite and shown in a React dashboard with exports, evaluation and human review. Our claim is explainable, CPU-friendly integration; not trained deep anomaly detection."

## 3-minute explanation
Add the following to the 1-minute version: describe the three detection routes; the Kalman state and matching cost; calibration readiness (2 tracks, 12 s, 30 samples); all three anomaly channels with thresholds 0.40/0.75; the evidence and alert episode workflow; API/job queue and WebSocket; SQLite schema v8; authentication/RBAC and evaluation framework; measured CPU performance (~12.5 YOLO FPS at 512 on 2 cores, ~22.6 FPS for synthetic colour clip); and explicit limitations (no labelled CCTV accuracy, no custom training, basic ReID, single SQLite writer).

## 5-minute explanation
Structure: problem → limitations of existing systems → architecture and workflow → detection/tracking details → calibration/anomaly fusion → zones/evidence/review → app/API/DB → evaluation/performance → honest limitations/future scope. Use the verified table from the critical addendum and one Mermaid diagram. State the recorded sample result only as a historical measured run from project docs, not as real-world accuracy. Explain that pretrained YOLO only names allowed classes and no custom model is trained.

## 10-minute technical explanation
Use all 20 parts in order, with emphasis on: `TrackingPipeline.process_frame` call order; YOLO DNN input/filtering; colour/contour fallback; Kalman/Hungarian cost and gates; calibration math; Isolation Forest math; fusion formula; zone lifecycle and conclusion gate; SQLite tables and durability; API/CSRF/RBAC; React pages; evaluation metrics; performance numbers; limitations and future work. Mention exact files and functions from the tables in this document.

## Ready-to-use written sections

**Abstract.** NEURAL COMMAND is an intelligent CCTV surveillance and video-analysis system that detects and tracks objects, measures their movement, learns scene-specific normal speed and flow, and identifies suspicious or irregular behaviour with measurable evidence. It combines a pretrained YOLOv4-tiny COCO detector, OpenCV colour/contour and background-subtraction methods, a Kalman/Hungarian tracker with appearance re-identification, online scene calibration, and a fusion of rule-based, Isolation Forest and scene-relative anomaly scores. Results are persisted in SQLite and served through a FastAPI service to a React console with track exploration, anomaly review, scene calibration, zone control, evaluation and report exports. The system is CPU-oriented, explainable and honest about uncertainty. Real-world accuracy on labelled CCTV footage has not yet been measured; the evaluation framework and annotation workflow are ready for that validation.

**Introduction.** CCTV is widely deployed, but human monitoring does not scale and fixed analytics rules do not transfer across scenes. This project builds an end-to-end pipeline that turns video frames into tracked objects, measurable trajectories, scene-calibrated anomaly judgements and reviewable evidence. It is intended for banking, campus, restricted-area and general building security contexts.

**Problem statement.** Existing surveillance automation struggles with scene variation, fixed thresholds, black-box scores and scarcity of labelled anomaly data. The project asks how to learn normal movement online, compare an object both with its own motion history and the surrounding flow, and explain every elevated decision.

**Objectives.** Detect visible objects; track identities; measure movement and trajectories; calibrate the scene online; fuse rules, Isolation Forest and scene-relative scores; generate structured evidence and review workflows; persist results; expose APIs and a React console; evaluate with metrics when labelled data exists.

**Existing system.** Typical systems use either manual CCTV, simple motion detection, fixed rule thresholds, or heavy deep-learning anomaly models requiring labelled datasets and GPUs. Many do not expose per-object measured evidence or scene calibration. See Part 2 for verified references.

**Proposed system.** A Python engine with OpenCV/scikit-learn, YOLOv4-tiny pretrained detection, colour/contour and KNN motion fallbacks, Kalman/Hungarian tracking, movement features, online calibration, three-channel anomaly fusion, zones/evidence/review, SQLite persistence, FastAPI and React console.

**Literature survey summary.** Classical works cover background subtraction (Stauffer–Grimson 1999), boosting cascades (Viola–Jones 2001), Isolation Forest (Liu et al. 2008), DeepSORT (Wojke et al. 2017) and deep MIL anomaly detection (Sultani et al. 2018). Recent papers cover granular anomalous-object tracking (2025), neighbour comparison (2025), verbalized VLM explanations (2025), cross-trajectory crowd anomaly (2025), cross-attention networks (2024), appearance-motion networks (2024) and human-centric VAE/trajectory prediction (2024). The project adopts only the ideas actually coded: background motion, Kalman/Hungarian tracking, Isolation Forest, scene-relative statistics and rules. It does not implement the deep architectures or VLMs.

**Methodology.** See Parts 3, 4, 10 and the critical addendum. State clearly: no custom model training; pretrained YOLOv4-tiny COCO for detection; colour/contour fallback; KNN motion on live; Kalman + Hungarian tracking; statistical calibration; rule + Isolation Forest + scene-relative fusion; zone/evidence/review; persistence and UI.

**Architecture.** Browser React console → FastAPI routes/middleware/jobs/live/RTSP → Python engine modules → SQLite and bounded preview store. Include Part 3 Mermaid.

**Implementation.** Mention `src/pipeline.py::TrackingPipeline`, `src/video/object_detector.py::YoloObjectDetector`, `src/tracking/track_manager.py::TrackManager`, `src/analysis/calibration.py::ScenarioCalibrator`, `src/anomaly/rules.py::RuleEngine`, `isolation.py::IsolationAnomalyDetector`, `fusion.py::AnomalyFusion`, `src/analysis/logger.py::ResultLogger`, `src/api/main.py`, and React pages.

**Results.** Report measured Stage 13 CPU performance and explain the older session example from project docs. Do not claim real-world accuracy. Say `accuracy_status: NOT YET MEASURED`; evaluation metrics are implemented but need labelled test data.

**Advantages.** CPU-friendly; multiple input modes; scene-specific calibration; explainable multi-channel evidence; privacy-conscious (no face/identity); persistent sessions; typed zones and human review; evaluation/reporting tools; honest uncertainty reporting.

**Limitations.** No real labelled CCTV accuracy result; no custom trained deep model; basic handcrafted ReID; pixel units only; occlusion/dense scenes; calibration requires warm-up; CPU speed limited; SQLite single writer; single instance; live hardware not verified; role access remains unverified without role source.

**Future scope.** Labelled CCTV dataset and accuracy measurement; camera calibration reuse; stronger detector/ReID; GPU/edge; notifications; multi-camera; PostgreSQL/object storage; deployment hardening; deep anomaly models and explainable AI research.

**Conclusion.** NEURAL COMMAND demonstrates a complete, explainable and testable surveillance analytics pipeline. It detects and tracks objects, learns scene motion, fuses evidence-based anomaly signals, stores results and presents them to operators. Its honest next step is measurement on real labelled CCTV footage and improvement of detector/tracking components.

---

# PART 20: COMPLETE PROJECT LEARNING ROADMAP AND KNOWLEDGE CHECKLIST

Study in this order:
1. **Project basics:** read Parts 1, 17 and the critical addendum. Be able to say in one sentence what is trained vs pretrained vs rule-based.
2. **Problem and scope:** read `docs/PROJECT_SCOPE.md` and Parts 1.2–1.7. Learn the four profiles and the honesty rules.
3. **Literature:** read Part 2. Learn 5 foundational papers and 3 recent papers with method + limitation. Never cite anything not verified.
4. **Architecture and workflow:** read Parts 3 and 4. Trace one frame from upload to DB to UI using file names.
5. **Detection:** read `src/video/object_detector.py`, `src/video/detection.py`, `src/pipeline.py` (candidate merge). Know YOLO thresholds, 12 classes, colour/shape rules, live KNN merge.
6. **Tracking:** read `src/tracking/kalman.py` and `track_manager.py`. Learn state, cost, gate, hits/misses, ReID.
7. **Movement and math:** read `src/analysis/features.py` and Part 10 formulas. Practice speed/bearing/IoU/fusion numerical examples.
8. **Calibration and anomaly:** read `calibration.py`, `rules.py`, `isolation.py`, `fusion.py`. Know 2 tracks/12 s/30 samples, 0.40/0.75 bands, 0.45/0.35/0.20 weights.
9. **Zones/evidence/review:** read `src/zones/*`, `src/analysis/evidence.py`, `alerts.py`, `episodes.py`. Know zone types and review statuses.
10. **Database/API:** read Part 8, Part 9, `src/analysis/logger.py`, `src/api/main.py`, `routes/*`, `src/lib/api.ts`.
11. **Frontend:** read Part 5, `frontend/src/App.tsx`, `app/navigation.ts`, pages and key components. Know all 12 routes and what each shows.
12. **Evaluation/testing:** read Parts 11–12, `docs/EVALUATION_GUIDE.md`, `docs/FINAL_QA_REPORT.md`. Know what is measured, what is NOT measured.
13. **Limitations/future:** read Parts 13–14. Prepare honest answers.
14. **Viva practice:** cover answers in Part 18 and the critical addendum, then explain every Mermaid diagram aloud.
15. **Presentation:** rehearse 30 s, 1 min, 3 min and 5 min versions in Part 19. Use the updated slide deck.

### Final knowledge checklist
- [ ] I can define detection, tracking, trajectory, calibration, anomaly detection, scene awareness.
- [ ] I can state the exact title, product name and four profiles.
- [ ] I can state that no custom model was trained; YOLOv4-tiny COCO is pretrained; Isolation Forest fits online; rules/statistics handle anomalies.
- [ ] I can explain the three detection routes and when each is used.
- [ ] I can draw the Kalman state and explain Hungarian matching cost/gate.
- [ ] I can calculate speed, bearing and fusion score with numbers.
- [ ] I can explain calibration readiness, p10/p50/p90, 8 octants and flow share.
- [ ] I can list the main rules and the three fusion channels and thresholds.
- [ ] I can explain zones, evidence, alert episodes, review and conclusion gate.
- [ ] I can name the main SQLite tables and what persists after restart.
- [ ] I can name all API groups and 12 frontend routes.
- [ ] I can explain job queue/WebSocket, upload validation, live/RTSP paths.
- [ ] I can explain evaluation metrics and why accuracy is NOT YET MEASURED.
- [ ] I can state measured CPU performance and hardware conditions.
- [ ] I can list limitations and realistic future work.
- [ ] I can cite verified papers and never claim unsupported accuracy or deep learning.

### Most important concepts before external evaluation
1. The project is **not** a custom-trained deep anomaly detector. It combines pretrained YOLO detection, classical CV fallback, Kalman/Hungarian tracking, online statistical calibration, rules + Isolation Forest + scene-relative fusion, and evidence storage.
2. The strongest honest differentiator is **explainable scene-aware fusion with measured evidence and human review**, not state-of-the-art accuracy.
3. The strongest limitation is **no labelled real CCTV accuracy measurement**, followed by CPU speed, basic ReID and single-node SQLite design.
4. Know every file/function named in the critical addendum and Parts 3, 4, 8, 9. Be ready to open the code and point to `src/pipeline.py`, `object_detector.py`, `detection.py`, `track_manager.py`, `calibration.py`, `isolation.py`, `fusion.py`, `logger.py`, `api/main.py`, `frontend/App.tsx`.


---

## Appendix — Presentation update log

Updated file: `deliverables/presentation_v3/NEURAL_COMMAND_Review1.pptx` (existing template and slide theme preserved; 16 slides now).

- Added dedicated slide 10: **DATASET, MODEL TRAINING & DETECTION APPROACH**, placed inside the proposed-methodology/architecture part after slide 9. It states pretrained YOLOv4-tiny COCO, no custom training or fine-tuning, colour/contour and KNN live fallback, tracking/calibration/fusion parameters, result generation and "NOT YET MEASURED" accuracy.
- Updated slide 2: removed "real-time" overclaim; corrected detection and scoring wording.
- Updated slide 8: clarified Isolation Forest runs on recent scene motion and each track's window.
- Updated slide 9: clarified YOLO is for real footage and colour/shape is synthetic/fallback.
- Updated slide 10 (now 11): SQLite schema v8; 70 test files (38 backend test modules and 31 frontend test files plus the integration helper).
- Updated slide 11 (now 12): 12 rule checks instead of 6; corrected fusion explanation.
- Updated slides 12–13 (now 13–14): replaced CPU performance claim with measured Stage 13 values (22.6 process FPS, 18.96 s end-to-end on synthetic clip) and corrected future-scope items already partially implemented (OC-SORT/learned ReID; external notifications).
- Renumbered footer page numbers after slide 10.
- No other slide text, layout, images or template assets were changed. Rendering was not converted to PDF/PNG in this environment; the PPTX archive opens cleanly in python-pptx and passes `unzip -t`.
