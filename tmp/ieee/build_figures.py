"""Build the IEEE figures for NEURAL COMMAND from verified project data.

Diagrams are drawn from the implemented module flow; plots use the measured
values in docs/PERFORMANCE_REPORT.md and the SQLite database data/app_data.db.
Screenshots are copied from existing project captures (see screenshot inventory).
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "NEURAL_COMMAND_IEEE_Figures"
EVID = ROOT / "NEURAL_COMMAND_IEEE_Research_Evidence"
OUT.mkdir(exist_ok=True)
EVID.mkdir(exist_ok=True)

plt.rcParams.update({
    "font.family": "STIXGeneral",
    "font.serif": ["STIXGeneral"],
    "mathtext.fontset": "stix",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
    "font.size": 8,
    "axes.labelsize": 8,
    "axes.titlesize": 8.5,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "legend.fontsize": 7,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#374151",
    "axes.linewidth": 0.7,
    "xtick.color": "#374151",
    "ytick.color": "#374151",
    "axes.labelcolor": "#111827",
    "text.color": "#111827",
    "figure.dpi": 300,
    "savefig.dpi": 600,
    "savefig.bbox": "tight",
})
DPI = 600
C_BLUE = "#1F3A5F"
C_TEAL = "#266F6B"
C_ORANGE = "#A65E24"
C_RED = "#8B3A32"
C_GRAY = "#5B6573"
C_LIGHT = "#F3F4F6"
C_BG = "#ffffff"

# ---------------------------------------------------------------- helpers
def canvas(w=3.5, h=5.0):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    return fig, ax


def box(ax, x, y, w, h, text, fc="#eef2f7", ec=C_BLUE, fs=6.4, bold=False,
        color="#0f172a", lw=0.8, radius=0.012):
    p = FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0.004,rounding_size={radius}",
                       linewidth=lw, edgecolor=ec, facecolor=fc, zorder=2)
    ax.add_patch(p)
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
            fontweight="bold" if bold else "normal", color=color, zorder=3,
            linespacing=1.12)
    return p


def arrow(ax, p1, p2, color=C_GRAY, lw=0.9, style="-|>", ls="-", rad=0.0, ms=6):
    a = FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=ms,
                        linewidth=lw, color=color, linestyle=ls,
                        connectionstyle=f"arc3,rad={rad}", zorder=1,
                        shrinkA=0, shrinkB=0)
    ax.add_patch(a)


def vflow(ax, items, x=0.06, w=0.88, top=0.96, bottom=0.04, gap=0.012,
          fs=6.3, colors=None):
    """Draw a vertical stack of boxes joined by downward arrows."""
    n = len(items)
    total_gap = gap * (n - 1)
    h = (top - bottom - total_gap) / n
    y = top
    rects = []
    for i, item in enumerate(items):
        yy = y - h
        if isinstance(item, tuple):
            txt, fc, ec = item
        else:
            txt = item
            fc, ec = (colors[i] if colors else (C_LIGHT, C_BLUE))
        box(ax, x, yy, w, h, txt, fc=fc, ec=ec, fs=fs)
        rects.append((x + w / 2, yy, x + w / 2, yy + h))
        if i < n - 1:
            arrow(ax, (x + w / 2, yy), (x + w / 2, yy - gap))
        y = yy - gap
    return rects


def save(fig, name):
    stem = name.replace(".png", "")
    fig.savefig(OUT / (stem + ".png"), dpi=DPI, facecolor=C_BG)
    fig.savefig(OUT / (stem + ".pdf"), facecolor=C_BG)
    fig.savefig(OUT / (stem + ".svg"), facecolor=C_BG)
    plt.close(fig)
    print("wrote", stem, "(png/pdf/svg)")


# ---------------------------------------------------------------- diagrams
def fig01_architecture():
    fig, ax = canvas(3.6, 5.2)
    ax.text(0.5, 0.985, "Video inputs", ha="center", va="top", fontsize=6.3,
            fontweight="bold", color=C_BLUE)
    xs = [0.02, 0.35, 0.68]
    labels = ["Sample /\nuploaded\nvideo", "Browser\nwebcam", "RTSP\ncapture"]
    for i, lab in enumerate(labels):
        box(ax, xs[i], 0.895, 0.30, 0.070, lab, fs=5.6)
    arrow(ax, (0.17, 0.895), (0.5, 0.855), rad=0.0)
    arrow(ax, (0.50, 0.895), (0.5, 0.855))
    arrow(ax, (0.83, 0.895), (0.5, 0.855))

    steps = [
        ("Decode + preprocess\nGaussian blur, HSV/gray, morphology", C_LIGHT, C_BLUE),
        ("Detection router\nYOLOv4-tiny (real) | HSV + contour (synthetic/fallback)\n| KNN motion candidates (live/RTSP)", "#e0f2fe", C_TEAL),
        ("Track manager\nKalman filter + Hungarian assignment\n+ 12-bin HSV appearance Re-ID", "#ecfdf5", C_TEAL),
        ("Movement features\nspeed, bearing, acceleration, heading change;\ntrajectory statistics", C_LIGHT, C_BLUE),
        ("Scene calibration\nspeed percentiles, 8-octant flow, dominant heading", "#fff7ed", C_ORANGE),
        ("Anomaly channels\nrules | Isolation Forest | scene-relative", "#fef2f2", C_RED),
        ("Weighted fusion\n0.45 rule + 0.35 ML + 0.20 scene", "#fef2f2", C_RED),
        ("Zones + evidence\nentry/exit/dwell/repeat, structured evidence", C_LIGHT, C_BLUE),
        ("SQLite persistence\nsessions, tracks, points, evidence, alerts", C_LIGHT, C_BLUE),
        ("FastAPI service  ->  React console\ndashboards, reports, review", "#eff6ff", C_BLUE),
    ]
    y = 0.855
    gap = 0.011
    hs = [0.052, 0.070, 0.062, 0.064, 0.056, 0.050, 0.050, 0.056, 0.050, 0.050]
    for (txt, fc, ec), h in zip(steps, hs):
        yy = y - h
        box(ax, 0.05, yy, 0.90, h, txt, fc=fc, ec=ec, fs=5.8)
        if txt is not steps[-1][0]:
            arrow(ax, (0.50, yy), (0.50, yy - gap))
        y = yy - gap
    ax.text(0.5, 0.005, "Frames are scored before the current frame updates calibration.",
            ha="center", va="bottom", fontsize=5.4, color=C_GRAY, style="italic")
    save(fig, "fig01_system_architecture.png")


def fig02_acquisition():
    fig, ax = canvas(3.5, 4.0)
    ax.text(0.5, 0.985, "A. Input routes", ha="center", va="top", fontsize=6.8,
            fontweight="bold", color=C_BLUE)
    routes = [
        ("Sample / uploaded video", "extension, MIME, magic bytes,\ncontainer match, real decode"),
        ("Browser webcam", "getUserMedia frames posted\nto the API (HTTPS/localhost)"),
        ("RTSP capture", "OpenCV capture frames;\nseparate from job sources"),
    ]
    y = 0.87
    for name, note in routes:
        box(ax, 0.04, y, 0.92, 0.08, f"{name}\n{note}", fs=5.8)
        arrow(ax, (0.50, y), (0.50, y - 0.03))
        y -= 0.12
    ax.text(0.5, 0.495, "B. Shared preprocessing", ha="center", va="center",
            fontsize=6.8, fontweight="bold", color=C_BLUE)
    # fix duplicate kw
    steps = [
        "OpenCV frame decode (BGR uint8)",
        "Gaussian blur (kernel 5)",
        "HSV conversion + grayscale conversion",
        "Colour masks: morphology + small-blob cleanup\n(fill blobs < 150 px; kernel 3)",
        "Detector-specific branch: YOLO blob 512 x 512 RGB,\nor HSV thresholds, or KNN foreground",
    ]
    vflow(ax, steps, x=0.05, w=0.90, top=0.445, bottom=0.035, gap=0.014, fs=5.6)
    save(fig, "fig02_acquisition_preprocessing.png")


def fig03_detection():
    fig, ax = canvas(3.5, 4.6)
    ax.text(0.5, 0.985, "Detection route selection", ha="center", va="top",
            fontsize=6.6, fontweight="bold", color=C_BLUE)
    box(ax, 0.12, 0.885, 0.76, 0.06, "Source type and first-frame probe", fs=6.2, bold=True)
    arrow(ax, (0.5, 0.885), (0.5, 0.845))

    box(ax, 0.02, 0.70, 0.30, 0.135,
        "Synthetic sample\n(inside samples/)", fc="#e0f2fe", ec=C_TEAL, fs=5.8)
    box(ax, 0.35, 0.70, 0.30, 0.135,
        "Non-synthetic video\nYOLO probe on 12 frames", fc="#ecfdf5", ec=C_TEAL, fs=5.8)
    box(ax, 0.68, 0.70, 0.30, 0.135,
        "Live webcam / RTSP\nKNN foreground", fc="#fff7ed", ec=C_ORANGE, fs=5.8)
    arrow(ax, (0.5, 0.845), (0.17, 0.835)); arrow(ax, (0.5, 0.845), (0.50, 0.835)); arrow(ax, (0.5, 0.845), (0.83, 0.835))

    box(ax, 0.02, 0.47, 0.30, 0.17,
        "HSV colour +\ncontour shapes\n(6 colour ranges;\narea 120-120000 px)", fs=5.6)
    box(ax, 0.35, 0.47, 0.30, 0.17,
        "Allowed object found?\nYes -> YOLOv4-tiny\nNo -> HSV/contour fallback\n(12-class allow-list)", fs=5.6)
    box(ax, 0.68, 0.47, 0.30, 0.17,
        "KNN motion boxes\nmerged with YOLO or\ncolour candidates", fs=5.6)
    arrow(ax, (0.17, 0.70), (0.17, 0.64)); arrow(ax, (0.50, 0.70), (0.50, 0.64)); arrow(ax, (0.83, 0.70), (0.83, 0.64))

    box(ax, 0.05, 0.27, 0.90, 0.12,
        "YOLOv4-tiny (COCO, OpenCV DNN, CPU)\ninput 512; confident >= 0.25; uncertain 0.15-0.25;\nNMS IoU 0.45; min box 16 px; max 40 boxes",
        fc="#f1f5f9", ec=C_BLUE, fs=5.7)
    box(ax, 0.05, 0.09, 0.90, 0.13,
        "Detection object\nbbox, centroid, colour, shape, optional class, confidence,\n12-bin HSV appearance histogram (8 hue + 4 saturation)",
        fc="#e0f2fe", ec=C_TEAL, fs=5.7)
    arrow(ax, (0.5, 0.47), (0.5, 0.39)); arrow(ax, (0.5, 0.27), (0.5, 0.22))
    save(fig, "fig03_object_detection.png")


def fig04_tracking():
    fig, ax = canvas(3.5, 5.0)
    ax.text(0.5, 0.985, "Per-frame tracking cycle", ha="center", va="top",
            fontsize=6.6, fontweight="bold", color=C_BLUE)
    steps = [
        ("Kalman predict for every live track\nstate [cx, cy, w, h, vx, vy]^T; constant velocity", C_LIGHT, C_BLUE),
        ("Two-stage association\nStage 1: confident detections (>= 0.45); gate 120 px\nStage 2: weak detections (>= 0.15); gate 90 px", "#e0f2fe", C_TEAL),
        ("Hungarian assignment (scipy)\ncost = distance - 20 x IoU\n+ 25 x HSV-histogram distance", "#ecfdf5", C_TEAL),
        ("Apply matched detections\nKalman update; class majority vote;\nappearance refresh; hits + 1; misses = 0", C_LIGHT, C_BLUE),
        ("Unmatched tracks age\nmisses + 1; coast up to 12 frames;\narchive after 12 missed frames", "#fff7ed", C_ORANGE),
        ("Appearance Re-ID\nfor dead tracks: gap <= 45 frames,\ndistance <= 240 px, hist <= 0.35, compatible class", "#fff7ed", C_ORANGE),
        ("New tentative track\nunmatched confident detection;\nduplicate-box guard at IoU > 0.35", C_LIGHT, C_BLUE),
        ("Confirmed track output\n3 consecutive hits (2 in live);\ntrajectory keeps up to 400 positions", "#fef2f2", C_RED),
    ]
    vflow(ax, steps, x=0.04, w=0.92, top=0.955, bottom=0.035, gap=0.015, fs=5.55)
    save(fig, "fig04_tracking.png")


def fig05_features():
    fig, ax = canvas(3.5, 4.5)
    ax.text(0.5, 0.985, "Two feature levels", ha="center", va="top",
            fontsize=6.8, fontweight="bold", color=C_BLUE)
    box(ax, 0.04, 0.755, 0.92, 0.19,
        "Per-observation snapshot (each frame)\n"
        "speed = displacement / dt  (px/s)\n"
        "bearing = atan2(-dy, dx)  (0 deg = right, CCW)\n"
        "acceleration = two-window mean speed change\n"
        "heading change = |bearing_t - bearing_t-1|\n"
        "bounding-box size (w, h)",
        fc="#e0f2fe", ec=C_TEAL, fs=5.9)
    box(ax, 0.04, 0.44, 0.92, 0.24,
        "Trajectory summary (per track)\n"
        "path length, net displacement, straightness = net / path\n"
        "dwell time, stop time, revisit ratio on 8 x 8 grid\n"
        "cumulative turn angle, direction histogram\n"
        "smoothed speed/heading, stops, turns\n"
        "repeated paths, back-and-forth, circular motion,\n"
        "loitering, proximity, group movement, end reason",
        fc="#ecfdf5", ec=C_TEAL, fs=5.6)
    box(ax, 0.04, 0.15, 0.92, 0.22,
        "Behaviour signals used downstream\n"
        "rules: excessive speed, against flow, erratic heading,\n"
        "sudden acceleration, loitering, sudden stop, repeated\n"
        "passage, circular motion, close proximity, zone rules\n"
        "Isolation Forest: speed, heading change, acceleration",
        fc="#fef2f2", ec=C_RED, fs=5.6)
    arrow(ax, (0.5, 0.755), (0.5, 0.69))
    arrow(ax, (0.5, 0.44), (0.5, 0.375))
    save(fig, "fig05_movement_features.png")


def fig06_calibration():
    fig, ax = canvas(3.5, 4.5)
    ax.text(0.5, 0.985, "Online scene calibration", ha="center", va="top",
            fontsize=6.8, fontweight="bold", color=C_BLUE)
    steps = [
        ("Observe each frame\nspeed samples (px/s), headings (deg),\ndistinct track IDs, observed seconds", C_LIGHT, C_BLUE),
        ("Accumulate bounded buffers\nspeed deque max 6000; direction counts", C_LIGHT, C_BLUE),
        ("Readiness gate\n>= 2 distinct tracks AND >= 12.0 s\nAND >= 30 movement samples", "#fff7ed", C_ORANGE),
        ("Compute SceneStats\np10 / p50 / p90, mean, std;\n8-octant histogram (E, NE, N, NW, W, SW, S, SE);\ndominant directions (share >= 20%, max 2);\nmoving fraction; flow share", "#ecfdf5", C_TEAL),
        ("Persist versioned JSON snapshot\ncalibration_snapshots", C_LIGHT, C_BLUE),
        ("Scene-relative score per observation\nspeed > 1.5 x p90: +0.4; > 1.2 x p90: +0.2;\nspeed < p50 / 4: +0.2;\nheading > 70 deg off dominant flow: +0.3;\nheading > 115 deg off: +0.15; clamp to 1.0", "#fef2f2", C_RED),
    ]
    vflow(ax, steps, x=0.04, w=0.92, top=0.955, bottom=0.035, gap=0.017, fs=5.6)
    save(fig, "fig06_scene_calibration.png")


def fig07_channels():
    fig, ax = canvas(3.5, 3.4)
    ax.text(0.5, 0.985, "Three independent evidence channels", ha="center", va="top",
            fontsize=6.5, fontweight="bold", color=C_BLUE)
    cols = [
        ("Rule engine", "#e0f2fe", C_TEAL,
         "Interpretable\nthresholds:\n- excessive speed\n- direction against flow\n- erratic heading\n- sudden acceleration\n- loitering, sudden stop\n- repeated passage\n- circular motion\n- close proximity\n- zone access/dwell"),
        ("Isolation Forest", "#fff7ed", C_ORANGE,
         "Features: speed,\nheading change,\nacceleration\nRobustScaler fit;\n80 trees;\ncontamination 0.08;\nglobal deque 2000;\nrefit every 60 obs;\nper-track window 40;\nmax(global, per-track z/4)"),
        ("Scene-relative", "#ecfdf5", C_TEAL,
         "Compare with\nlearned baseline:\nspeed ratio to p90;\nslow vs p50/4;\nheading off dominant\nflow (70 deg tol.);\nflow share >= 0.30;\nclamp to [0, 1]"),
    ]
    xs = [0.03, 0.35, 0.67]
    for x, (title, fc, ec, body) in zip(xs, cols):
        box(ax, x, 0.80, 0.30, 0.10, title, fc=fc, ec=ec, fs=6.2, bold=True)
        box(ax, x, 0.35, 0.30, 0.42, body, fc="#ffffff", ec=ec, fs=4.6)
        arrow(ax, (x + 0.15, 0.80), (x + 0.15, 0.77))
    box(ax, 0.05, 0.08, 0.90, 0.14,
        "Evidence records and explanations\nrule signals and descriptions; ML deviation note; scene note;\nper-track and event-level review",
        fc=C_LIGHT, ec=C_BLUE, fs=4.9)
    arrow(ax, (0.18, 0.35), (0.35, 0.22)); arrow(ax, (0.50, 0.35), (0.50, 0.22)); arrow(ax, (0.82, 0.35), (0.65, 0.22))
    save(fig, "fig07_anomaly_channels.png")


def fig08_fusion():
    fig, ax = canvas(3.5, 3.4)
    ax.text(0.5, 0.985, "Weighted anomaly fusion", ha="center", va="top",
            fontsize=6.8, fontweight="bold", color=C_BLUE)
    box(ax, 0.03, 0.80, 0.29, 0.12, "Rule score\nS_rule (0..1)", fc="#e0f2fe", ec=C_TEAL, fs=6.0)
    box(ax, 0.355, 0.80, 0.29, 0.12, "ML score\nS_ML (0..1)", fc="#fff7ed", ec=C_ORANGE, fs=6.0)
    box(ax, 0.68, 0.80, 0.29, 0.12, "Scene score\nS_scene (0..1)", fc="#ecfdf5", ec=C_TEAL, fs=6.0)
    box(ax, 0.10, 0.58, 0.80, 0.11,
        "S_fused = 0.45 S_rule + 0.35 S_ML + 0.20 S_scene",
        fc="#fef2f2", ec=C_RED, fs=5.9, bold=True)
    for x in (0.175, 0.50, 0.825):
        arrow(ax, (x, 0.80), (x, 0.69))
    # bands
    box(ax, 0.02, 0.34, 0.29, 0.14,
        "Normal\nS_fused < 0.40", fc="#ecfdf5", ec="#15803d", fs=5.6, bold=True)
    box(ax, 0.34, 0.34, 0.32, 0.14,
        "Suspicious\n0.40 to < 0.75", fc="#fffbeb", ec="#b45309", fs=5.4, bold=True)
    box(ax, 0.69, 0.34, 0.29, 0.14,
        "Irregular\nS_fused >= 0.75", fc="#fef2f2", ec=C_RED, fs=5.2, bold=True)
    arrow(ax, (0.50, 0.58), (0.50, 0.48))
    ax.text(0.5, 0.26,
            "Illustrative example: rule 0.90, ML 0.20, scene 0.40\n"
            "S_fused = 0.405 + 0.070 + 0.080 = 0.555 (Suspicious)",
            ha="center", va="center", fontsize=6.1, color="#0f172a",
            bbox=dict(boxstyle="round,pad=0.35", fc="#f8fafc", ec="#cbd5e1", lw=0.7))
    ax.text(0.5, 0.06,
            "Scores are bounded anomaly indicators, not probabilities of crime or intent.\n"
            "Rule aggregate: sum of sorted severities with 0.7^i decay, capped at 1.0.",
            ha="center", va="center", fontsize=5.5, color=C_GRAY, style="italic")
    arrow(ax, (0.50, 0.34), (0.50, 0.29))
    save(fig, "fig08_fusion.png")


def fig09_end_to_end():
    fig, ax = canvas(3.5, 5.0)
    ax.text(0.5, 0.995, "End-to-end application workflow", ha="center", va="top",
            fontsize=6.4, fontweight="bold", color=C_BLUE)
    steps = [
        ("1. Input\nsample | upload | webcam | RTSP", C_LIGHT, C_BLUE),
        ("2. Upload / source validation\nAPI auth, CSRF, extension/MIME/magic,\ncontainer match, real decode", C_LIGHT, C_BLUE),
        ("3. Job or live session\nbounded job queue; progress over WebSocket", C_LIGHT, C_BLUE),
        ("4. Frame pipeline (TrackingPipeline.process_frame)\npreprocess -> detect -> track -> features ->\ncalibrate -> score -> zones -> annotate", "#e0f2fe", C_TEAL),
        ("5. Session persistence (single transaction)\nSQLite: run_stats, track_summaries, track_points,\ntrack_movement, calibration_snapshots,\nanomaly_evidence, alert_episodes, zone_events", "#ecfdf5", C_TEAL),
        ("6. FastAPI query layer\nsessions, tracks, anomalies, scene, evaluation,\nmedia, reports, live, benchmarks", C_LIGHT, C_BLUE),
        ("7. React surveillance console\nCommand Overview, Video Studio, Track Explorer,\nAnomaly Center, Scene Intelligence, Zones,\nCameras, Evaluation & Reports", "#fef2f2", C_RED),
    ]
    vflow(ax, steps, x=0.04, w=0.92, top=0.935, bottom=0.035, gap=0.016, fs=5.5)
    save(fig, "fig09_end_to_end.png")


def fig10_integration():
    fig, ax = canvas(3.5, 4.0)
    ax.text(0.5, 0.985, "Storage, API and console integration", ha="center", va="top",
            fontsize=6.4, fontweight="bold", color=C_BLUE)
    box(ax, 0.02, 0.82, 0.28, 0.10, "React console", fc="#e0f2fe", ec=C_TEAL, fs=6.0, bold=True)
    box(ax, 0.36, 0.82, 0.28, 0.10, "FastAPI backend", fc="#ecfdf5", ec=C_TEAL, fs=6.0, bold=True)
    box(ax, 0.70, 0.82, 0.28, 0.10, "Engine services", fc="#fff7ed", ec=C_ORANGE, fs=6.0, bold=True)
    arrow(ax, (0.30, 0.87), (0.36, 0.87), style="<|-|>")
    arrow(ax, (0.64, 0.87), (0.70, 0.87), style="<|-|>")
    ax.text(0.33, 0.795, "HTTPS", ha="center", fontsize=4.4, color=C_GRAY)
    ax.text(0.67, 0.795, "in-process", ha="center", fontsize=4.4, color=C_GRAY)
    box(ax, 0.04, 0.62, 0.92, 0.13,
        "Console: Command Overview, Video Studio, Track Explorer, Anomaly Center,\nScene Intelligence, Zones, Cameras, Evaluation & Reports\nAPI: /auth /sessions /tracks /anomalies /scene /zones /evaluation /live /reports",
        fc="#f8fafc", ec=C_BLUE, fs=4.5)
    arrow(ax, (0.50, 0.82), (0.50, 0.75), style="<|-|>")
    box(ax, 0.04, 0.33, 0.92, 0.21,
        "SQLite database (schema version 8, single writer)\nusers, auth_sessions, cameras, scene_profiles, zones\nrun_stats, track_summaries, track_points, track_movement\ncalibration_snapshots, anomaly_evidence, anomaly_reviews\nzone_events, alert_episodes, alert_reviews, evaluation_runs, audit_log",
        fc=C_LIGHT, ec=C_BLUE, fs=4.9)
    arrow(ax, (0.50, 0.62), (0.50, 0.54), style="<|-|>")
    ax.text(0.5, 0.575, "read/write repositories", ha="center", fontsize=4.6, color=C_GRAY)
    box(ax, 0.04, 0.07, 0.92, 0.16,
        "Security and operations layer\nsession cookies, CSRF, RBAC (admin / analyst / viewer)\nrate limiting, audit log, retention, backups\nhealth/readiness, error monitor",
        fc="#fef2f2", ec=C_RED, fs=4.9)
    arrow(ax, (0.50, 0.33), (0.50, 0.23), style="<|-|>")
    save(fig, "fig10_integration.png")


# ---------------------------------------------------------------- plots
PERF = {
    "yolo": [
        {"frame": "640x360", "input": 512, "fps": 12.74, "ms": 78.5, "cpu": 138.5, "rss": 517.1},
        {"frame": "640x360", "input": 416, "fps": 16.52, "ms": 60.5, "cpu": 140.5, "rss": 517.1},
        {"frame": "1280x720", "input": 512, "fps": 12.47, "ms": 80.2, "cpu": 141.1, "rss": 523.4},
        {"frame": "1280x720", "input": 416, "fps": 18.34, "ms": 54.5, "cpu": 152.9, "rss": 523.4},
    ],
    "video": [
        {"clip": "normal_traffic.mp4", "frames": 300, "fps": 26.02, "ms": 38.4, "e2e": 11.809, "db": 0.221, "tracks": 2, "cpu": 122.4, "rss": 576.7},
        {"clip": "anomaly_clip.mp4", "frames": 420, "fps": 22.58, "ms": 44.3, "e2e": 18.96, "db": 0.267, "tracks": 3, "cpu": 112.1, "rss": 616.2},
    ],
    "http": [
        {"endpoint": "/health", "mean": 5.0, "p50": 1.7, "p95": 32.3, "max": 34.3},
        {"endpoint": "/api/v1/auth/status", "mean": 5.5, "p50": 4.0, "p95": 5.1, "max": 38.1},
        {"endpoint": "/api/v1/sessions", "mean": 13.0, "p50": 10.6, "p95": 27.0, "max": 45.0},
        {"endpoint": "/api/v1/performance", "mean": 8.4, "p50": 6.8, "p95": 23.5, "max": 26.9},
        {"endpoint": "/api/v1/cameras", "mean": 10.1, "p50": 8.1, "p95": 25.8, "max": 30.9},
        {"endpoint": "/api/v1/system", "mean": 31.5, "p50": 27.6, "p95": 43.5, "max": 77.3},
    ],
}


def fig21_throughput():
    fig, ax = plt.subplots(figsize=(3.4, 2.2))
    clips = [v["clip"].replace("_", " ") for v in PERF["video"]]
    fps = [v["fps"] for v in PERF["video"]]
    bars = ax.bar(clips, fps, color=[C_BLUE, C_ORANGE], width=0.55)
    for b, v, ms in zip(bars, fps, [v["ms"] for v in PERF["video"]]):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.6, f"{v:.2f} FPS\n({ms:.1f} ms/frame)",
                ha="center", va="bottom", fontsize=6.6)
    ax.set_ylabel("Processed frames per second")
    ax.set_ylim(0, 33)
    ax.grid(axis="y", ls=":", lw=0.5, alpha=0.6)
    ax.set_axisbelow(True)
    save(fig, "fig21_throughput.png")


def fig22_yolo():
    fig, axes = plt.subplots(2, 1, figsize=(3.4, 4.3))
    labels = [f"{v['frame']}\ninput {v['input']}" for v in PERF["yolo"]]
    x = np.arange(len(labels))
    fps = [v["fps"] for v in PERF["yolo"]]
    ms = [v["ms"] for v in PERF["yolo"]]
    colors = [C_BLUE, C_TEAL, C_BLUE, C_TEAL]
    axes[0].bar(x, fps, color=colors, width=0.6)
    for i, v in enumerate(fps):
        axes[0].text(i, v + 0.3, f"{v:.2f}", ha="center", fontsize=6.5)
    axes[0].set_xticks(x, labels, fontsize=6.2)
    axes[0].set_ylabel("Inference FPS")
    axes[0].set_ylim(0, 21.5)
    axes[0].set_title("(a) Inference throughput", fontsize=8)
    axes[1].bar(x, ms, color=colors, width=0.6)
    for i, v in enumerate(ms):
        axes[1].text(i, v + 1.5, f"{v:.1f}", ha="center", fontsize=6.5)
    axes[1].set_xticks(x, labels, fontsize=6.2)
    axes[1].set_ylabel("Milliseconds per frame")
    axes[1].set_ylim(0, 95)
    axes[1].set_title("(b) Frame latency", fontsize=8)
    for a in axes:
        a.grid(axis="y", ls=":", lw=0.5, alpha=0.6); a.set_axisbelow(True)
    fig.tight_layout(h_pad=1.4)
    save(fig, "fig22_yolo_performance.png")


def fig23_resources():
    fig, axes = plt.subplots(2, 1, figsize=(3.4, 4.3))
    labels = ["normal\nclip", "anomaly\nclip", "YOLO\n640/512", "YOLO\n640/416", "YOLO\n720/512", "YOLO\n720/416"]
    cpu = [v["cpu"] for v in PERF["video"]] + [v["cpu"] for v in PERF["yolo"]]
    rss = [v["rss"] for v in PERF["video"]] + [v["rss"] for v in PERF["yolo"]]
    x = np.arange(len(labels))
    axes[0].bar(x, cpu, color=[C_TEAL, C_TEAL, C_BLUE, C_BLUE, C_BLUE, C_BLUE], width=0.62)
    axes[0].axhline(100, color=C_RED, lw=0.7, ls="--")
    axes[0].text(5.35, 104, "one core", fontsize=5.5, color=C_RED, ha="right")
    axes[0].set_xticks(x, labels, fontsize=5.8)
    axes[0].set_ylabel("CPU (% of one core)")
    axes[0].set_ylim(0, 175)
    axes[0].set_title("(a) Process CPU utilisation", fontsize=8)
    axes[1].bar(x, rss, color=[C_ORANGE, C_ORANGE, C_GRAY, C_GRAY, C_GRAY, C_GRAY], width=0.62)
    axes[1].set_xticks(x, labels, fontsize=5.8)
    axes[1].set_ylabel("Peak RSS (MiB)")
    axes[1].set_ylim(450, 650)
    axes[1].set_title("(b) Peak resident memory", fontsize=8)
    for a in axes:
        a.grid(axis="y", ls=":", lw=0.5, alpha=0.6); a.set_axisbelow(True)
    fig.tight_layout(h_pad=1.4)
    save(fig, "fig23_resources.png")


# ---------------------------------------------------------------- DB data
DB = ROOT / "data" / "app_data.db"


def load_evidence(session):
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "select frame_idx, track_id, payload from anomaly_evidence where session=? order by frame_idx, track_id",
        (session,)).fetchall()
    con.close()
    out = []
    for r in rows:
        p = json.loads(r["payload"])
        c = p.get("confidence", {})
        out.append({
            "frame": r["frame_idx"], "track": r["track_id"], "level": p.get("level"),
            "rule": float(c.get("rule_score") or 0), "ml": float(c.get("ml_score") or 0),
            "scene": float(c.get("scene_score") or 0), "fused": float(c.get("fused_score") or 0),
            "rule_name": p.get("applicable_rule"), "session": session,
        })
    return out


def fig24_score_distribution(ev):
    fig, ax = plt.subplots(figsize=(3.4, 2.25))
    fused = [e["fused"] for e in ev]
    bins = np.arange(0.35, 0.95, 0.025)
    ax.hist(fused, bins=bins, color=C_BLUE, edgecolor="white", linewidth=0.4)
    ax.axvline(0.40, color=C_TEAL, ls="--", lw=1.0)
    ax.axvline(0.75, color=C_RED, ls="--", lw=1.0)
    ax.text(0.402, ax.get_ylim()[1] * 0.96, "Suspicious\n>= 0.40", fontsize=5.8, color=C_TEAL, va="top")
    ax.text(0.752, ax.get_ylim()[1] * 0.96, "Irregular\n>= 0.75", fontsize=5.8, color=C_RED, va="top")
    ax.set_xlabel("Fused anomaly score")
    ax.set_ylabel("Stored observations")
    ax.grid(axis="y", ls=":", lw=0.5, alpha=0.6); ax.set_axisbelow(True)
    save(fig, "fig24_score_distribution.png")


def fig25_score_time(ev):
    by = {}
    for e in ev:
        by.setdefault(e["frame"], []).append(e["fused"])
    frames = sorted(by)
    mx = [max(by[f]) for f in frames]
    mn = [float(np.mean(by[f])) for f in frames]
    fig, ax = plt.subplots(figsize=(3.4, 2.3))
    ax.plot(frames, mx, color=C_BLUE, lw=0.9, label="Maximum fused score per frame")
    ax.plot(frames, mn, color=C_TEAL, lw=0.7, alpha=0.75, label="Mean fused score per frame")
    ax.axhline(0.40, color=C_TEAL, ls="--", lw=0.9)
    ax.axhline(0.75, color=C_RED, ls="--", lw=0.9)
    ax.text(6, 0.415, "Suspicious 0.40", fontsize=5.5, ha="left", color=C_TEAL)
    ax.text(6, 0.77, "Irregular 0.75", fontsize=5.5, ha="left", color=C_RED)
    ax.text(120, 0.70, "per-frame maximum", fontsize=5.5, color=C_BLUE)
    ax.text(120, 0.49, "per-frame mean", fontsize=5.5, color=C_TEAL)
    ax.set_xlabel("Frame index (anomaly_clip.mp4)")
    ax.set_ylabel("Fused anomaly score")
    ax.set_ylim(0.30, 0.92)
    ax.grid(ls=":", lw=0.5, alpha=0.6); ax.set_axisbelow(True)
    save(fig, "fig25_score_over_time.png")


def fig26_speed():
    con = sqlite3.connect(DB)
    speeds = [r[0] for r in con.execute("select speed_px_s from track_points where speed_px_s > 0")]
    cal = json.loads(con.execute("select payload from calibration_snapshots limit 1").fetchone()[0])["calibration"]
    con.close()
    fig, axes = plt.subplots(2, 1, figsize=(3.4, 4.2))
    vals = [s for s in speeds if s <= 250]
    over = len(speeds) - len(vals)
    axes[0].hist(vals, bins=np.arange(0, 260, 12.5), color=C_BLUE, edgecolor="white", linewidth=0.4)
    axes[0].set_xlabel("Speed (px/s); 6 samples above 250 px/s omitted")
    axes[0].set_ylabel("Movement samples")
    axes[0].set_title("(a) Observed speed distribution", fontsize=8)
    names = ["p10", "p50", "p90"]
    pvals = [cal["speed_p10"], cal["speed_p50"], cal["speed_p90"]]
    bars = axes[1].bar(names, pvals, color=[C_TEAL, C_BLUE, C_ORANGE], width=0.55)
    for b, v in zip(bars, pvals):
        axes[1].text(b.get_x() + b.get_width() / 2, v + 2, f"{v:.1f}", ha="center", fontsize=6.5)
    axes[1].set_ylabel("Speed (px/s)")
    axes[1].set_ylim(0, 118)
    axes[1].set_title("(b) Learned scene percentiles", fontsize=8)
    for a in axes:
        a.grid(axis="y", ls=":", lw=0.5, alpha=0.6); a.set_axisbelow(True)
    fig.tight_layout(h_pad=1.4)
    save(fig, "fig26_scene_speed.png")
    return cal, over


def fig27_flow(cal):
    hist = cal["direction_hist"]
    order = ["E", "NE", "N", "NW", "W", "SW", "S", "SE"]
    vals = [hist.get(k, 0.0) * 100 for k in order]
    fig, ax = plt.subplots(figsize=(3.4, 2.15))
    colors = [C_ORANGE if k == "W" else C_BLUE for k in order]
    bars = ax.bar(order, vals, color=colors, width=0.62)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.4, f"{v:.1f}", ha="center", fontsize=6.0)
    ax.set_xlabel("Direction octant (0 deg = right, CCW)")
    ax.set_ylabel("Share of movement (%)")
    ax.set_ylim(0, 27)
    ax.grid(axis="y", ls=":", lw=0.5, alpha=0.6); ax.set_axisbelow(True)
    save(fig, "fig27_direction_flow.png")


def fig28_trajectories():
    con = sqlite3.connect(DB)
    rows = con.execute("select track_id, x, y from track_points order by track_id, frame_idx").fetchall()
    con.close()
    fig, ax = plt.subplots(figsize=(3.4, 2.3))
    by = {}
    for tid, x, y in rows:
        by.setdefault(tid, []).append((x, y))
    palette = ["#1F3A5F", "#426A9E", "#266F6B", "#A65E24", "#5B6573",
               "#8B3A32", "#6B7C93", "#3F7C85"]
    for i, (tid, pts) in enumerate(sorted(by.items())):
        if len(pts) < 2:
            continue
        xs, ys = zip(*pts)
        col = palette[i % len(palette)]
        ax.plot(xs, ys, lw=0.9, color=col, alpha=0.9)
        ax.text(xs[-1], ys[-1], str(tid), fontsize=4.6, color=col)
    ax.set_xlim(0, 1280); ax.set_ylim(720, 0)
    ax.set_xlabel("Image x (px)")
    ax.set_ylabel("Image y (px); origin top-left")
    ax.grid(ls=":", lw=0.5, alpha=0.6); ax.set_axisbelow(True)
    save(fig, "fig28_trajectories.png")


def fig29_channels(ev):
    by = {}
    for e in ev:
        by.setdefault(e["frame"], []).append(e)
    frames = sorted(by)
    keys = [("rule", C_ORANGE, "Rule"), ("ml", C_TEAL, "Isolation Forest"),
            ("scene", C_GRAY, "Scene-relative"), ("fused", C_BLUE, "Fused")]
    fig, ax = plt.subplots(figsize=(3.4, 2.35))
    for k, col, lab in keys:
        ys = [float(np.mean([e[k] for e in by[f]])) for f in frames]
        ax.plot(frames, ys, lw=0.8 if k != "fused" else 1.1, color=col, label=lab,
                alpha=0.9 if k != "fused" else 1.0)
    ax.set_xlabel("Frame index (anomaly_clip.mp4)")
    ax.set_ylabel("Mean channel score")
    ax.set_ylim(-0.03, 1.05)
    ax.grid(ls=":", lw=0.5, alpha=0.6); ax.set_axisbelow(True)
    fig.legend(loc="lower center", ncol=4, frameon=False, fontsize=5.7,
               bbox_to_anchor=(0.5, -0.03), handlelength=1.1, columnspacing=0.7)
    fig.subplots_adjust(bottom=0.28)
    save(fig, "fig29_channel_comparison.png")


def fig30_track_events(ev):
    tracks = sorted(set(e["track"] for e in ev))
    susp = [sum(1 for e in ev if e["track"] == t and e["level"] == "Suspicious") for t in tracks]
    irreg = [sum(1 for e in ev if e["track"] == t and e["level"] == "Irregular") for t in tracks]
    fig, ax = plt.subplots(figsize=(3.4, 2.2))
    x = np.arange(len(tracks))
    ax.bar(x, susp, color=C_ORANGE, width=0.58, label="Suspicious")
    ax.bar(x, irreg, bottom=susp, color=C_RED, width=0.58, label="Irregular")
    for i, (s, r) in enumerate(zip(susp, irreg)):
        ax.text(i, s + r + 6, f"{s + r}\n({s}/{r})", ha="center", fontsize=5.8)
    ax.set_xticks(x, [f"Track {t}" for t in tracks])
    ax.set_ylabel("Stored elevated events")
    ax.set_ylim(0, 480)
    ax.legend(loc="upper right", frameon=False, fontsize=6.2)
    ax.grid(axis="y", ls=":", lw=0.5, alpha=0.6); ax.set_axisbelow(True)
    save(fig, "fig30_track_events.png")


# ---------------------------------------------------------------- screenshots
SCREENSHOTS = [
    ("fig11_dashboard.png", "stage11-dashboard.png",
     "Command Overview (desktop capture): session anomaly_clip.mp4, 4 objects, 1,060 observations, 1,031 elevated rows, Normal 29 / Suspicious 993 / Irregular 38.",
     "Stage 9/11 console QA capture, 1440x1000, in repository root."),
    ("fig12_video_studio.png", "artifacts/phase6/studio/review/05_complete.png",
     "Video Studio after a completed uploaded-video analysis (results and session handoff).",
     "Phase 6 console review capture, 1100x691, artifacts/phase6/studio/review/."),
    ("fig13_annotated_frame.png", "artifacts/frame414-annotated.png",
     "Annotated frame 414 of anomaly_clip.mp4: three tracked boxes with IDs, speeds, tracks and levels; calibration badge visible.",
     "Annotated output frame, 640x360, artifacts/frame414-annotated.png."),
    ("fig14_tracking_movement.png", "artifacts/phase7/tracks/05_movement_and_frames.png",
     "Track Explorer movement view: trajectory, speed/heading over time, telemetry and frame evidence.",
     "Phase 7 Track Explorer desktop capture, 3024x1900, artifacts/phase7/tracks/."),
    ("fig15_anomaly_center.png", "stage9-anomalies.png",
     "Anomaly Center for anomaly_clip.mp4: 1,060 observations, 1,031 elevated events, mean fused 0.56, peak fused 0.86 and level playbook.",
     "Stage 9 console capture, 1440x1050, repository root."),
    ("fig16_scene_intelligence.png", "artifacts/page-scene.png",
     "Scene Intelligence page showing scene-relative deviation, elevated events and the selected run.",
     "Scene Intelligence desktop capture, 1500x1250, artifacts/page-scene.png."),
    ("fig17_track_explorer.png", "artifacts/page-tracks.png",
     "Track Explorer with irregular track selected: identity, speed, evidence and related objects.",
     "Track Explorer desktop capture, 1500x1250, artifacts/page-tracks.png."),
    ("fig18_event_evidence.png", "artifacts/review-frame-evidence.png",
     "Anomaly event evidence card: fused score 0.91, Irregular classification, track T14 and channel explanation.",
     "Evidence panel capture, 540x787, artifacts/review-frame-evidence.png."),
    ("fig19_evaluation.png", "stage12-evaluation.png",
     "Evaluation and Reports interface in its no-dataset state; it does not claim measured real-world accuracy.",
     "Stage 12 evaluation capture, 628x788, stage12-evaluation.png."),
    ("fig20_overview_alerts.png", "stage9-dashboard.png",
     "Command Overview showing operational counters and alerts (4 tracked objects, 4 unusual tracks, 5 alerts).",
     "Stage 9 console capture, 1440x1050, repository root."),
]


def copy_screenshots():
    inv = []
    for dst, src, desc, prov in SCREENSHOTS:
        s = ROOT / src
        shutil.copyfile(s, OUT / dst)
        inv.append({"figure": dst, "source": src, "description": desc, "provenance": prov})
        print("copied", src, "->", dst)
    return inv


def main():
    import build_diagrams
    build_diagrams.main()

    inv = copy_screenshots()

    fig21_throughput()
    fig22_yolo()
    fig23_resources()
    ev = load_evidence("anomaly_clip.mp4")
    assert len(ev) == 1031, len(ev)
    fig24_score_distribution(ev)
    fig25_score_time(ev)
    cal, over = fig26_speed()
    fig27_flow(cal)
    fig28_trajectories()
    fig29_channels(ev)
    fig30_track_events(ev)

    # provenance files
    summary = {
        "performance_report": PERF,
        "performance_source": "docs/PERFORMANCE_REPORT.md (measured 2026-12-15T05:27:11+00:00)",
        "anomaly_session": "anomaly_clip.mp4",
        "anomaly_evidence_rows": len(ev),
        "anomaly_level_counts": {l: sum(1 for e in ev if e["level"] == l) for l in sorted(set(e["level"] for e in ev))},
        "fused_score_min": min(e["fused"] for e in ev),
        "fused_score_max": max(e["fused"] for e in ev),
        "calibration_snapshot": cal,
        "speed_samples_above_250": over,
        "database": "data/app_data.db",
    }
    (EVID / "experiment_values.json").write_text(json.dumps(summary, indent=2))
    (EVID / "screenshot_inventory.json").write_text(json.dumps(inv, indent=2))

    import csv
    with open(EVID / "anomaly_scores_anomaly_clip.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(ev[0].keys()))
        w.writeheader(); w.writerows(ev)
    with open(EVID / "benchmark_yolo.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(PERF["yolo"][0].keys()))
        w.writeheader(); w.writerows(PERF["yolo"])
    with open(EVID / "benchmark_video.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(PERF["video"][0].keys()))
        w.writeheader(); w.writerows(PERF["video"])
    with open(EVID / "benchmark_http.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(PERF["http"][0].keys()))
        w.writeheader(); w.writerows(PERF["http"])
    print("DONE figures:", len(list(OUT.glob("*.png"))))


if __name__ == "__main__":
    main()
