"""Figures 3-5: detection/tracking, anomaly scoring, runtime architecture."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dl
from dl import (AMBER, BLUE, Canvas, GREEN, GREY, INK, LINE, MUTED, NAVY, PURPLE,
                RED, TEAL, TINT)
from figures import OUT, P_W, P_H, L_W, L_H, SLATE, decision, legend_item, node, terminal

CX = 1200


def band_title(c, y, tag, title, accent):
    c.text((140, y), tag, size=30, bold=True, color=accent)
    c.text((230, y - 6), title, size=40, bold=True, color=INK)
    c.d.rectangle(c._box(140, y + 54, 2260, y + 58), fill=TINT["grey"])


def arrow(c, p1, p2, color=SLATE, width=6, dashed=False, head=True):
    c.line([p1, p2], color=color, width=width, head=head, dashed=dashed)


def body_card(c, box, title, accent, tint, lines, title_size=38, body_size=28,
              foot=None, spacing=1.5):
    c.card(box, fill=tint, outline=accent, width=3, r=16)
    c.bar(box[0] + 1, box[1] + 12, box[3] - 12, accent, w=11, r=5)
    c.text((box[0] + 34, box[1] + 20), title, size=title_size, bold=True,
           color=INK, max_w=(box[2] - box[0]) - 68)
    _, th = c.measure(title, size=title_size, bold=True, max_w=(box[2] - box[0]) - 68)
    c.text((box[0] + 34, box[1] + 20 + th + 14), lines, size=body_size,
           color=MUTED, max_w=(box[2] - box[0]) - 68, spacing=spacing)
    if foot:
        c.text((box[0] + 34, box[3] - 54), foot, size=25, bold=True, color=accent)


# ================================================================== FIG 3
def fig3():
    c = Canvas(P_W, P_H)
    y = dl.header(c, "Part 22 · Figure 3",
                  "Object Detection and Tracking Workflow",
                  "How one frame becomes persistent, identity-stable tracked objects",
                  accent=TEAL, title_size=52, sub_size=31, right=2280)

    band_title(c, y + 10, "A", "DETECTION — candidates for one frame", TEAL)

    f1 = (600, y + 100, 1800, y + 210)
    f2 = (600, y + 250, 1800, y + 360)
    node(c, f1, "BGR FRAME", "Delivered by VideoSource for the current frame index",
         accent=TEAL, tint=TINT["teal"], title_size=38, detail_size=29)
    node(c, f2, "PREPROCESS", "Resize 1280 × 720 · Gaussian blur k = 5 · colour and motion mask cleanup",
         accent=TEAL, tint="#FFFFFF", title_size=38, detail_size=29)
    arrow(c, (1200, f1[3]), (1200, f2[1] - 2))

    c.line([(1200, f2[3]), (1200, y + 396)], head=False)
    c.line([(700, y + 396), (1700, y + 396)], head=False)
    arrow(c, (700, y + 396), (700, y + 430))
    arrow(c, (1700, y + 396), (1700, y + 430))

    bl = (140, y + 430, 1170, y + 706)
    br = (1230, y + 430, 2260, y + 706)
    node(c, bl, "PRETRAINED DETECTOR",
         "YOLOv4-tiny through the OpenCV DNN module\n512 × 512 blob · confidence ≥ 0.25\nNMS IoU 0.45 · at most 40 boxes\nminimum box side 16 px · class allow-list\n→ boxes with class name and confidence",
         accent=BLUE, tint=TINT["blue"], title_size=38, detail_size=28)
    node(c, br, "COLOUR + SHAPE DETECTOR",
         "HSV thresholding over six calibrated colour ranges\napproxPolyDP → circle / square / rectangle / triangle\narea 120 – 120,000 px² · epsilon 0.02\nred hue wrap-around handled\n→ contours with shape and colour name",
         accent=PURPLE, tint=TINT["purple"], title_size=38, detail_size=28)

    c.line([(700, y + 706), (700, y + 744)], head=False)
    c.line([(1700, y + 706), (1700, y + 744)], head=False)
    c.line([(700, y + 744), (1700, y + 744)], head=False)
    f4 = (480, y + 778, 1920, y + 928)
    arrow(c, (1200, y + 744), (1200, f4[1] - 2))
    node(c, f4, "MERGE AND DE-DUPLICATE",
         "Detector boxes win on overlap; a duplicate candidate (IoU > 0.35) is dropped",
         accent=TEAL, tint=TINT["teal"], title_size=38, detail_size=28)
    f5 = (600, y + 968, 1800, y + 1088)
    arrow(c, (1200, f4[3]), (1200, f5[1] - 2))
    node(c, f5, "CANDIDATE SET → TRACKER",
         "ObjectDetection: bbox, centroid, colour, shape, class name, confidence",
         accent=TEAL, tint="#FFFFFF", title_size=38, detail_size=29)

    # ---------------------------------------------------------------- B
    by = f5[3] + 96
    band_title(c, by, "B", "TRACKING AND IDENTITY — candidates become objects", BLUE)
    top = by + 100
    x0, x1 = 430, 1970
    b1 = (x0, top, x1, top + 140)
    node(c, b1, "1   KALMAN PREDICT",
         "Every live track predicts its next state [cx, cy, w, h, vx, vy]; dt = 1 frame, constant velocity",
         accent=BLUE, title_size=38, detail_size=29)
    b2 = (x0, b1[3] + 44, x1, b1[3] + 184)
    arrow(c, (CX, b1[3]), (CX, b2[1] - 2))
    node(c, b2, "2   COST MATRIX + HUNGARIAN ASSIGNMENT",
         "cost = centroid distance − 20 · IoU, solved globally by scipy linear_sum_assignment",
         accent=BLUE, title_size=38, detail_size=29)

    d1cy = b2[3] + 44 + 90
    arrow(c, (CX, b2[3]), (CX, d1cy - 90))
    decision(c, CX, d1cy, 620, 180, "inside 120 px gate?")
    nb = (2040, d1cy - 76, 2300, d1cy + 76)
    c.card(nb, fill=TINT["red"], outline=RED, width=3, r=12)
    c.text((nb[0] + 22, nb[1] + 16), "no", size=30, bold=True, color=RED)
    c.text((nb[0] + 22, nb[1] + 58), "track coasts:\nmisses + 1", size=25, color=MUTED,
           spacing=1.12)
    c.line([(CX + 310, d1cy), (nb[0] - 6, d1cy)], color=RED, width=5, head=True)

    upd = (x0, d1cy + 90 + 44, x1, d1cy + 90 + 184)
    arrow(c, (CX, d1cy + 90), (CX, upd[1] - 2))
    node(c, upd, "3   UPDATE MATCHED TRACKS",
         "Kalman update on the matched centroid and box; hits + 1, misses = 0, class majority vote",
         accent=BLUE, title_size=38, detail_size=29)

    d2cy = upd[3] + 44 + 90
    arrow(c, (CX, upd[3]), (CX, d2cy - 90))
    decision(c, CX, d2cy, 620, 180, "confirmed?  hits ≥ 3")
    nb2 = (2040, d2cy - 76, 2300, d2cy + 76)
    c.card(nb2, fill=TINT["grey"], outline=GREY, width=3, r=12)
    c.text((nb2[0] + 22, nb2[1] + 16), "no", size=30, bold=True, color=GREY)
    c.text((nb2[0] + 22, nb2[1] + 58), "tentative:\nnot reported", size=25, color=MUTED,
           spacing=1.12)
    c.line([(CX + 310, d2cy), (nb2[0] - 6, d2cy)], color=GREY, width=5, head=True)

    age = (x0, d2cy + 90 + 44, x1, d2cy + 90 + 184)
    arrow(c, (CX, d2cy + 90), (CX, age[1] - 2))
    node(c, age, "4   AGE UNMATCHED TRACKS",
         "misses > max_age (12) → archived; an unmatched detection starts a new tentative track",
         accent=BLUE, title_size=38, detail_size=29)

    out = (430, age[3] + 44, 1970, age[3] + 168)
    arrow(c, (CX, age[3]), (CX, out[1] - 2))
    terminal(c, out, "OUTPUT · TrackedObject per live track", accent=GREEN)
    c.text((CX, out[3] + 18), "id · centroid · velocity · box · trajectory · confidence · class",
           size=28, color=MUTED, anchor="ma")
    c.text((140, out[3] + 74),
           "Identity rule: a track keeps its ID while it is matched at least once every 12 frames; "
           "it is reported once it reaches 3 consecutive hits.",
           size=27, color=MUTED, max_w=2100)

    dl.footer(c, "NEURAL COMMAND  ·  Part 22  ·  Figure 3  ·  Detection and tracking",
              "Rendered graphic — no diagram source")
    return c.save(os.path.join(OUT, "03_detection_tracking.png"))


# ================================================================== FIG 4
def fig4():
    c = Canvas(P_W, P_H)
    y = dl.header(c, "Part 22 · Figure 4",
                  "Scene-Aware Anomaly Detection Workflow",
                  "Three independent evidence streams, one weighted verdict — every value read from config/config.py",
                  accent=AMBER, title_size=52, sub_size=31, right=2280)

    i1 = (140, y + 30, 1160, y + 300)
    i2 = (1240, y + 30, 2260, y + 300)
    node(c, i1, "MOVEMENT SNAPSHOT · this frame",
         "speed (px/s) · heading (deg)\nacceleration (px/s²)\nheading change between steps\nbbox width and height",
         accent=BLUE, tint=TINT["blue"], title_size=34, detail_size=28)
    node(c, i2, "TRACK HISTORY + SCENE BASELINE",
         "path length, straightness, dwell\nspeed p10 / p50 / p90\n8-octant flow histogram, flow share\nbaseline refreshed after each scored frame",
         accent=BLUE, tint=TINT["blue"], title_size=34, detail_size=28)

    c.line([(650, i1[3]), (650, y + 340)], head=False)
    c.line([(1750, i2[3]), (1750, y + 340)], head=False)
    c.line([(650, y + 340), (1750, y + 340)], head=False)
    for x in (520, 1200, 1880):
        arrow(c, (x, y + 340), (x, y + 386))

    s_top, s_bot = y + 386, y + 1106
    s1 = (140, s_top, 800, s_bot)
    s2 = (860, s_top, 1520, s_bot)
    s3 = (1580, s_top, 2240, s_bot)

    body_card(c, s1, "RULE ENGINE", AMBER, TINT["amber"],
              "excessive_speed\n   · speed > 1.6 × scene p90\n"
              "direction_against_flow\n   · heading > 70° off the dominant flow\n"
              "erratic_heading\n   · turn ≥ 45° between steps\n"
              "sudden_acceleration\n   · |a| ≥ 1200 px/s²\n"
              "loitering\n   · dwell ≥ 3 s, movement < 1.5 body lengths\n"
              "zone_violation\n   · dwell ≥ 3 s inside a restricted zone",
              body_size=27, spacing=1.3,
              foot="→ rule_score: Σ severity · 0.7ⁱ, capped at 1")
    body_card(c, s2, "ISOLATION FOREST", PURPLE, TINT["purple"],
              "global model\n   · 80 trees, contamination 0.08\n   · RobustScaler, refit every 60 observations\n"
              "per-track model\n   · that object's own last 40 observations\n   · robust z-score against its own median\n"
              "features\n   · speed, heading change, acceleration\n"
              "score\n   · max(global, per-track) mapped to 0 – 1",
              body_size=27, spacing=1.3,
              foot="→ ml_score: 0 above 10 own observations")
    body_card(c, s3, "SCENE-RELATIVE", TEAL, TINT["teal"],
              "speed against scene p90\n   · > 1.5 ×  → +0.4\n   · > 1.2 ×  → +0.2\n   · < p50 / 4  → +0.2\n"
              "heading against dominant flow\n   · flow_share ≥ 0.30 and > 70° off  → +0.3\n"
              "readiness\n   · 2 tracks, 12 s and 30 samples",
              body_size=27, spacing=1.3,
              foot="→ scene_score: clamped to 0 – 1")

    for s in (s1, s2, s3):
        arrow(c, ((s[0] + s[2]) / 2, s_bot), ((s[0] + s[2]) / 2, y + 1180))

    fu = (330, y + 1180, 2070, y + 1360)
    node(c, fu, "WEIGHTED FUSION",
         "fused = 0.45 · rule + 0.35 · ML + 0.20 · scene",
         accent=AMBER, tint=TINT["amber"], title_size=40, detail_size=30)

    vt = (330, y + 1430, 2070, y + 1600)
    arrow(c, (1200, fu[3]), (1200, vt[1] - 2))
    node(c, vt, "VERDICT BANDS",
         "Normal  < 0.40 ≤  Suspicious  < 0.75 ≤  Irregular",
         accent=RED, tint="#FFFFFF", title_size=40, detail_size=30)

    for i, (lbl, col) in enumerate((("Normal", GREEN), ("Suspicious", AMBER), ("Irregular", RED))):
        c.pill(620 + i * 580, vt[3] + 66, 320, 70, col, lbl, size=28)
    c.text((1200, vt[3] + 130), "one band per observation, stored together with the evidence that produced it",
           size=27, color=MUTED, anchor="ma")

    ex = (140, y + 1790, 2260, y + 2080)
    arrow(c, (2060, vt[3] + 34), (2060, ex[1] - 2))
    body_card(c, ex, "EXPLANATION AND PERSISTENCE", GREEN, TINT["green"],
              "Ranked evidence: fired rules with severity, Isolation Forest note, scene note\n"
              "→ track_events row: level, fused / rule / ml / scene scores, speed, direction, why\n"
              "→ WebSocket progress payload and annotated frame for the console",
              body_size=28, spacing=1.4)

    c.text((140, ex[3] + 40),
           "Rule thresholds are absolute by design; the speed and heading rules are evaluated against the learned scene "
           "baseline, so nothing here is tuned to one particular video.",
           size=27, color=MUTED, max_w=2100)

    dl.footer(c, "NEURAL COMMAND  ·  Part 22  ·  Figure 4  ·  Anomaly detection",
              "Rendered graphic — no diagram source")
    return c.save(os.path.join(OUT, "04_anomaly_detection.png"))


# ================================================================== FIG 5
def fig5():
    c = Canvas(L_W, L_H)
    y = dl.header(c, "Part 22 · Figure 5",
                  "System and Deployment Architecture",
                  "Browser console, FastAPI service, in-process analysis engine and persistent store",
                  accent=PURPLE, title_size=58, sub_size=31)

    L, R = 240, 3160
    b1 = (L, y + 20, R, y + 330)
    c.card(b1, fill=TINT["blue"], outline=BLUE, width=3, r=20)
    c.bar(b1[0] + 2, b1[1] + 14, b1[3] - 14, BLUE, w=13, r=6)
    c.text((L + 48, b1[1] + 26), "1   CLIENT", size=30, bold=True, color=BLUE)
    c.text((L + 48, b1[1] + 66), "React 19 single-page console (TypeScript, Vite)",
           size=42, bold=True, color=INK)
    c.text((L + 48, b1[1] + 126),
           "7 pages: overview · video studio · tracks · anomalies · scene · evaluation · settings"
           "     ·  webcam capture through getUserMedia", size=30, color=MUTED)
    chips = ["fetch / JSON client", "WebSocket progress", "canvas frame upload", "charts and tables"]
    for i, ch in enumerate(chips):
        c.pill(L + 230 + i * 520, b1[3] - 96, 470, 62, "#FFFFFF", ch, size=26, color=BLUE)

    b2 = (L, y + 400, R, y + 800)
    c.card(b2, fill=TINT["purple"], outline=PURPLE, width=3, r=20)
    c.bar(b2[0] + 2, b2[1] + 14, b2[3] - 14, PURPLE, w=13, r=6)
    c.text((L + 48, b2[1] + 26), "2   API LAYER", size=30, bold=True, color=PURPLE)
    c.text((L + 48, b2[1] + 66), "FastAPI application — 13 routers, 38 handlers",
           size=42, bold=True, color=INK)
    c.text((L + 48, b2[1] + 126),
           "system · config · sources · videos · jobs · live · sessions · tracks · anomalies · media · scene · evaluation · admin",
           size=28, color=MUTED, max_w=R - L - 120)
    c.text((L + 48, b2[1] + 200),
           "/api/v1 mirror + /docs + CORS + request-body limit middleware + WebSocket /api/v1/jobs/{id}/ws",
           size=28, color=MUTED, max_w=R - L - 120)
    c.text((L + 48, b2[1] + 268),
           "Serves the built console (frontend/dist) as static files when present",
           size=28, color=MUTED, max_w=R - L - 120)

    b3 = (L, y + 870, R, y + 1470)
    c.card(b3, fill=TINT["teal"], outline=TEAL, width=3, r=20)
    c.bar(b3[0] + 2, b3[1] + 14, b3[3] - 14, TEAL, w=13, r=6)
    c.text((L + 48, b3[1] + 26), "3   ANALYSIS ENGINE (in-process)", size=30, bold=True, color=TEAL)
    c.text((L + 48, b3[1] + 66), "One pipeline instance per job or live session",
           size=42, bold=True, color=INK)
    halves = [
        ("JOB MANAGER", "single background worker\nqueued jobs and cancel\nprogress snapshot on change\nuploaded files and samples"),
        ("LIVE SESSION MANAGER", "max 4 sessions · 12 fps default\n18,000 frames · 4 MiB per frame\n180 s idle release\nper-frame POST from browser"),
        ("PIPELINE", "detect → track → features\ncalibrate → score → fuse\none instance per run\nannotated frames cached"),
        ("CLI", "scripts/run_pipeline.py\nheadless batch runs\nannotated video export\nno web server required"),
    ]
    w = (R - L - 96 - 3 * 24) / 4
    for i, (t, d) in enumerate(halves):
        bx = L + 48 + i * (w + 24)
        box = (bx, b3[1] + 130, bx + w, b3[3] - 40)
        c.card(box, fill="#FFFFFF", outline=TEAL, width=2, r=12, shadow=False)
        c.text((bx + 22, box[1] + 18), t, size=28, bold=True, color=TEAL)
        c.text((bx + 22, box[1] + 58), d, size=25, color=MUTED, max_w=w - 44, spacing=1.45)

    b4 = (L, y + 1540, R, y + 1860)
    c.card(b4, fill=TINT["green"], outline=GREEN, width=3, r=20)
    c.bar(b4[0] + 2, b4[1] + 14, b4[3] - 14, GREEN, w=13, r=6)
    c.text((L + 48, b4[1] + 26), "4   PERSISTENCE", size=30, bold=True, color=GREEN)
    c.text((L + 48, b4[1] + 66), "SQLite data/app_data.db  +  output files",
           size=42, bold=True, color=INK)
    c.text((L + 48, b4[1] + 130),
           "track_events · track_summaries · track_points · run_stats · calibration_snapshots · ground_truth"
           "     (schema version 3)", size=28, color=MUTED, max_w=R - L - 120)
    c.text((L + 48, b4[1] + 190),
           "output/ uploads and annotated frames  ·  CSV and report exports  ·  in-memory preview cache (4 sessions, 96 MiB)",
           size=28, color=MUTED, max_w=R - L - 120)

    pair = [
        (b1, b2, "HTTP request / JSON", "JSON response + WebSocket"),
        (b2, b3, "submit job · post frame", "progress · per-frame result"),
        (b3, b4, "INSERT observations, summaries", "reload session for API"),
    ]
    for a, b, down, up in pair:
        xl, xr = L + 700, L + 1500
        c.line([(xl, a[3]), (xl, b[1])], color=NAVY, width=6, head=True)
        c.line([(xr, b[1]), (xr, a[3])], color=SLATE, width=6, head=True, dashed=True)
        c.text((xl - 18, (a[3] + b[1]) / 2), down, size=26, color=NAVY, anchor="ra")
        c.text((xr + 18, (a[3] + b[1]) / 2), up, size=26, color=MUTED)

    dl.footer(c, "NEURAL COMMAND  ·  Part 22  ·  Figure 5  ·  Runtime architecture",
              "Rendered graphic — no diagram source")
    return c.save(os.path.join(OUT, "05_system_architecture.png"))


if __name__ == "__main__":
    for fn in (fig3, fig4, fig5):
        print(fn())
