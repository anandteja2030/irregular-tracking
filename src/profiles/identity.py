"""Canonical identity and scope of the NEURAL COMMAND project.

This module is the single source of the project's name, domain, purpose and
analytical chain. The API document (`GET /api/v1/project`), the profile catalog
and the tests read these constants, so the repository states what it is - and
what it refuses to become - in exactly one place.

No claim in this file describes a capability the code does not have. The
`ANALYSIS_CHAIN` entries carry a real `state` and the module that implements
the step, including the steps that are still partial.
"""
from __future__ import annotations

PROJECT_NAME = "NEURAL COMMAND"
PROJECT_SUBTITLE = ("Intelligent Irregular Object Tracking and "
                    "Scene-Aware Anomaly Detection")
PROJECT_TITLE = f"{PROJECT_NAME} — {PROJECT_SUBTITLE}"

DOMAIN = ("Intelligent CCTV surveillance and security-focused video "
          "analysis")

APPLICATION_PROFILES = ("banking", "college_campus", "restricted_area",
                        "general_security")

PURPOSE = (
    "Identify the visible objects in a camera view.",
    "Track each object across video frames with a stable identifier.",
    "Understand how each object moves: speed, heading, acceleration, "
    "stops, turns and dwell.",
    "Learn the normal behaviour of one particular CCTV scene instead of "
    "applying fixed thresholds.",
    "Identify unusual movement and violations of configured zones.",
    "Explain why an observation was classified as normal, suspicious or "
    "irregular.",
    "Provide supporting evidence so a human security operator can review "
    "the result.",
)

# (step, name, modules, state, detail). The order is the analytical contract:
# detection to evaluation report. "partial" is deliberate where work remains,
# so the chain cannot be mistaken for a claim of completeness.
ANALYSIS_CHAIN = (
    {
        "step": 1,
        "stage": "object_detection",
        "name": "Object detection",
        "modules": ("src/video/object_detector.py", "src/video/detection.py"),
        "state": "implemented",
        "detail": "YOLOv4-tiny through OpenCV DNN for file and live frames; "
                  "an HSV colour/contour detector remains the fallback for "
                  "the synthetic sample clips.",
    },
    {
        "step": 2,
        "stage": "object_classification",
        "name": "Object classification",
        "modules": ("src/video/object_detector.py", "config/config.py"),
        "state": "partial",
        "detail": "The COCO detector names an allow-listed surveillance class. "
                  "Colour/contour detections carry no semantic class and are "
                  "reported by colour and shape, not by a guessed name.",
    },
    {
        "step": 3,
        "stage": "object_tracking",
        "name": "Object tracking",
        "modules": ("src/tracking/kalman.py", "src/tracking/track_manager.py"),
        "state": "implemented",
        "detail": "Constant-velocity Kalman filter, Hungarian assignment, "
                  "position gate, confirmation debounce and coasting through "
                  "missed detections.",
    },
    {
        "step": 4,
        "stage": "movement_analysis",
        "name": "Movement analysis",
        "modules": ("src/analysis/features.py",),
        "state": "implemented",
        "detail": "Speed, heading, acceleration, turn rate, straightness, "
                  "net displacement and dwell in pixels and pixels/second.",
    },
    {
        "step": 5,
        "stage": "scene_understanding",
        "name": "Scene understanding",
        "modules": ("src/analysis/calibration.py", "config/config.py"),
        "state": "implemented",
        "detail": "Per-run speed percentiles and an 8-octant direction "
                  "histogram. Typed rectangle and polygon zones with per-zone "
                  "dwell, severity and allowed classes are implemented; "
                  "per-camera calibration reuse is not.",
    },
    {
        "step": 6,
        "stage": "anomaly_detection",
        "name": "Anomaly detection",
        "modules": ("src/anomaly/rules.py", "src/anomaly/isolation.py",
                    "src/anomaly/fusion.py"),
        "state": "implemented",
        "detail": "Calibrated rules, Isolation Forest and a scene-relative "
                  "score fused into Normal / Suspicious / Irregular.",
    },
    {
        "step": 7,
        "stage": "evidence_generation",
        "name": "Evidence generation",
        "modules": ("src/anomaly/fusion.py", "src/analysis/logger.py"),
        "state": "implemented",
        "detail": "Each elevated observation stores a structured record with "
                  "object, camera, frame, observed and expected values, "
                  "measurements with units, severity and a recommended "
                  "action. Unmeasured values stay null.",
    },
    {
        "step": 8,
        "stage": "alert",
        "name": "Alert",
        "modules": ("src/analysis/logger.py", "src/api/repository.py"),
        "state": "implemented",
        "detail": "Elevated observations are persisted with an episode id, so "
                  "consecutive rows on one track group into one alert.",
    },
    {
        "step": 9,
        "stage": "human_review",
        "name": "Human review",
        "modules": ("src/api/routes/evaluation.py",),
        "state": "implemented",
        "detail": "Per-track Normal / Anomaly labels exist, and each event "
                  "has a review status: confirm, false positive or needs "
                  "further review, with a note and reviewer.",
    },
    {
        "step": 10,
        "stage": "evaluation_report",
        "name": "Evaluation report",
        "modules": ("src/evaluation/", "scripts/benchmark_pipeline.py"),
        "state": "implemented",
        "detail": "Detection, tracking and anomaly metrics against validated "
                  "ground truth, with a reproducibility manifest. No labelled "
                  "real footage ships with the repository, so no accuracy "
                  "number is claimed.",
    },
)

SCOPE_GUARDRAILS = (
    "Surveillance only: banking, college campus, restricted-area and "
    "general building security CCTV.",
    "Not a traffic-only application. The bundled normal_traffic.mp4 clip is "
    "sample footage, not the product's subject.",
    "Not a generic object-detection demonstration: every detection must "
    "serve tracking, movement analysis or a configured security rule.",
    "Not an industrial monitoring platform.",
    "Not an unrelated AI product.",
)

NON_GOALS = (
    "Face recognition, identity matching or biometric identification.",
    "Weapon detection or any claim of intent, threat or guilt.",
    "Real-world speed or distance without a calibrated homography.",
    "Claims of accuracy, mAP, recall or false-positive rate on footage that "
    "has not been labelled and measured.",
)

HONESTY = {
    "detection_claim": "The system never claims that every object or every "
                       "movement is detected.",
    "coverage": "Detection coverage is improved and measured, not assumed. "
                "The detector names only the allow-listed classes it was "
                "built for; other objects are not tracked as those classes.",
    "missed_detections": "Missed detections are counted where labelled ground "
                         "truth exists (false negatives in the evaluation "
                         "surface). Without labels, the system reports "
                         "uncertainty instead of a coverage figure.",
    "uncertainty": "Each observation reports the measured signal strengths, "
                   "the triggered rules and null for any value that was "
                   "never measured. Missing data is never drawn as zero.",
    "prohibited_claims": ("identity", "face", "weapon", "intent",
                          "guaranteed_detection"),
}
