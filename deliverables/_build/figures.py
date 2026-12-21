"""Renders every Part 22 figure as a finished PNG (no diagram source in output)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dl
from dl import (AMBER, BLUE, Canvas, GREEN, GREY, INK, LINE, MUTED, NAVY, PURPLE,
                RED, TEAL, TINT)

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "diagrams")
os.makedirs(OUT, exist_ok=True)

L_W, L_H = 3400, 2405      # landscape A4
P_W, P_H = 2400, 3300      # portrait A4


# ------------------------------------------------------------------ shapes
def node(c, box, title, detail=None, accent=BLUE, tint="#FFFFFF",
         title_size=44, detail_size=33, r=16, font_ink=INK, indent=34):
    x0, y0, x1, y1 = box
    c.card(box, fill=tint, outline=accent, width=3, r=r)
    c.bar(x0 + 1, y0 + 10, y1 - 10, accent, w=11, r=5)
    avail = (x1 - x0) - indent - 34
    ty = y0 + (20 if detail else (y1 - y0 - title_size) / 2 - 4)
    c.text((x0 + indent, ty), title, size=title_size, bold=True, color=font_ink,
           max_w=avail)
    if detail:
        _, th = c.measure(title, size=title_size, bold=True, max_w=avail)
        c.text((x0 + indent, ty + th + 6), detail, size=detail_size, color=MUTED,
               max_w=avail, spacing=1.16)


def decision(c, cx, cy, w, h, text, accent=AMBER, size=36):
    c.diamond(cx, cy, w, h, fill=TINT["amber"], outline=accent, width=3)
    c.text((cx, cy - size * 0.55), text, size=size, bold=True, color=INK,
           max_w=w - 150, anchor="ma")


def terminal(c, box, title, accent=GREEN, tint=None):
    c.card(box, fill=tint or TINT["green"], outline=accent, width=3, r=42)
    lines = c.text((0, -9999), title, size=40, bold=True, color=INK, max_w=0) if False else None
    # measure through a throwaway draw to centre the block vertically
    import dl as _dl
    f = _dl.font(40, True)
    wrapped = _dl.wrap(title, f, (box[2] - box[0]) - 110)
    lh = 40 * 1.22
    top = (box[1] + box[3]) / 2 - (len(wrapped) * lh) / 2 - 4
    c.text(((box[0] + box[2]) / 2, top), title, size=40, bold=True, color=INK,
           anchor="ma", max_w=(box[2] - box[0]) - 110)


def ribbon(c, x0, y0, x1, y1, tag, name, lines, accent, tint):
    box = (x0, y0, x1, y1)
    c.d.rounded_rectangle(c._box(*box), radius=20 * dl.SS, fill=tint)
    c.bar(x0 + 2, y0 + 12, y1 - 12, accent, w=13, r=6)
    import dl as _dl
    nf = _dl.font(40, True)
    nm = _dl.wrap(name, nf, (x1 - x0) - 80)
    content = 34 + len(nm) * 49 + (len(lines) * 38 + 12 if lines else 0)
    top = y0 + max(22, ((y1 - y0) - content) / 2)
    c.text((x0 + 44, top), tag, size=26, bold=True, color=accent)
    c.text((x0 + 44, top + 36), name, size=40, bold=True, color=INK,
           max_w=(x1 - x0) - 80)
    yy = top + 36 + len(nm) * 49 + 8
    for ln in lines:
        if yy + 34 > y1 - 12:
            break
        c.text((x0 + 44, yy), ln, size=28, color=MUTED)
        yy += 38


def legend_item(c, x, y, kind, label, color=GREY):
    if kind == "process":
        c.card((x, y, x + 62, y + 40), fill="#FFFFFF", outline=color, width=3,
               r=8, shadow=False)
    elif kind == "decision":
        c.diamond(x + 31, y + 20, 62, 46, fill=TINT["amber"], outline=color, width=3)
    elif kind == "terminal":
        c.card((x, y, x + 62, y + 40), fill=TINT["green"], outline=GREEN,
               width=3, r=20, shadow=False)
    elif kind == "dashed":
        c.line([(x, y + 20), (x + 62, y + 20)], color=SLATE, width=4, dashed=True,
               head=False)
    c.text((x + 78, y + 4), label, size=28, color=MUTED)


SLATE = "#7A8F9D"


# ================================================================== FIG 1
def fig1():
    c = Canvas(L_W, L_H)
    y = dl.header(
        c, "Part 22 · Figure 1",
        "Master System Architecture — End-to-End Processing Chain",
        "Intelligent Irregular Object Tracking and Scene-Aware Anomaly Detection Using Computer Vision"
        "  ·  every stage below corresponds to code that runs in the delivered system",
        accent=NAVY, title_size=60, sub_size=32)
    stages = [
        ("VIDEO INPUT",
         "MP4 / AVI / MOV upload, a bundled sample clip, or a live webcam stream"),
        ("INPUT VALIDATION & VIDEO DECODING",
         "Extension, size and decodability checked; fps, resolution and frame count read"),
        ("FRAME EXTRACTION & PREPROCESSING",
         "Frames read in order, resized to 1280 × 720, Gaussian blur k = 5, masks cleaned"),
        ("OBJECT DETECTION",
         "YOLOv4-tiny (COCO, 512 px, conf 0.25) plus HSV colour and contour-shape candidates"),
        ("OBJECT TRACKING & IDENTITY MANAGEMENT",
         "Kalman [cx, cy, w, h, vx, vy] + Hungarian on distance − 20·IoU; gate 120 px, age 12, hits 3"),
        ("MOVEMENT & TRAJECTORY FEATURES",
         "Per-frame speed, heading and acceleration; per-track path length, straightness, dwell"),
        ("SCENE CALIBRATION",
         "Self-calibrated baseline: speed p10/p50/p90, 8-octant flow; ready at 2 tracks / 12 s"),
        ("ANOMALY DETECTION",
         "Six expert rules + Isolation Forest (0.08) + deviation from the calibrated scene flow"),
        ("SCORE FUSION & FINAL VERDICT",
         "0.45 · rule + 0.35 · ML + 0.20 · scene → Normal / Suspicious ≥ 0.40 / Irregular ≥ 0.75"),
        ("DATABASE PERSISTENCE",
         "SQLite data/app_data.db — 6 tables: events, summaries, points, runs, calibration, truth"),
        ("ANNOTATED VIDEO, ANALYTICS & DASHBOARD",
         "Annotated frames, tracks, anomalies, scene and evaluation pages; CSV and report export"),
    ]
    x0, x1 = 200, 2250
    h, gap = 142, 36
    tops = []
    for i, (title, detail) in enumerate(stages):
        ty = y + i * (h + gap)
        tops.append(ty)
        acc = [BLUE, BLUE, BLUE, TEAL, BLUE, BLUE, BLUE, AMBER, AMBER, GREEN, GREEN][i]
        tint = ["blue", "blue", "blue", "teal", "blue", "blue", "blue",
                "amber", "amber", "green", "green"][i]
        node(c, (x0, ty, x1, ty + h), title, detail, accent=acc, tint=TINT[tint],
             title_size=48, detail_size=35, indent=160)
        # number bubble
        c.circle(x0 + 76, ty + h / 2, 40, acc)
        c.text((x0 + 76, ty + h / 2), str(i + 1), size=36, bold=True,
               color="#FFFFFF", anchor="mm")
        if i:
            c.line([(1225, tops[i - 1] + h + 3), (1225, ty - 3)],
                   color=SLATE, width=6, head=True)
    last_bottom = tops[-1] + h

    # phase ribbons
    rx0, rx1 = 2340, 3240
    groups = [
        (0, 2, "PHASE A", "INGEST & NORMALISE",
         ["Media accepted and validated", "Frames decoded at 1280 × 720",
          "Colour and motion masks cleaned", "One normalised frame per step"], BLUE, "blue"),
        (3, 3, "PHASE B", "PERCEPTION",
         ["Candidates carry class, colour,", "shape and confidence"], TEAL, "teal"),
        (4, 6, "PHASE C", "IDENTITY & MOTION",
         ["Persistent track IDs across frames", "Speed, heading, acceleration per object",
          "Path length, straightness and dwell", "Compared with a learned baseline"], BLUE, "blue"),
        (7, 8, "PHASE D", "ANOMALY INTELLIGENCE",
         ["Six expert rules", "Isolation Forest outlier score", "Deviation from scene flow",
          "Fused into one calibrated verdict"], AMBER, "amber"),
        (9, 10, "PHASE E", "DELIVERY",
         ["Durable evidence in SQLite", "Annotated frames and analytics",
          "CSV and report export"], GREEN, "green"),
    ]
    for a, b, tag, name, lines, acc, tint in groups:
        ry0 = tops[a]
        ry1 = tops[b] + h
        ribbon(c, rx0, ry0, rx1, ry1, tag, name, lines, acc, TINT[tint])

    # footer note
    c.text((200, last_bottom + 26),
           "Solid arrows are the single execution path: each stage consumes the previous stage's output. "
           "Detection, scoring and fusion are expanded in Figures 2–4; the runtime layout is Figure 5.",
           size=30, color=MUTED, max_w=3040)
    dl.footer(c, "NEURAL COMMAND  ·  Part 22  ·  Figure 1  ·  Master architecture",
              "Rendered graphic — no diagram source")
    return c.save(os.path.join(OUT, "01_master_architecture.png"))


# ================================================================== FIG 2
def fig2():
    c = Canvas(P_W, P_H)
    y = dl.header(
        c, "Part 22 · Figure 2",
        "Complete Execution Workflow",
        "From input selection to a persisted session, including every decision the system makes",
        accent=NAVY, title_size=52, sub_size=31, right=2280)
    cx = 1200
    bx0, bx1 = 300, 2100
    bh, dh, gap = 150, 200, 38
    steps = [
        ("terminal", "START · operator opens the console or runs the CLI"),
        ("box", "SELECT INPUT SOURCE", "Video upload · bundled sample clip · live webcam capture"),
        ("box", "VALIDATE & PROBE MEDIA",
         "Extension and size limit (256 MiB default), OpenCV decode, fps and geometry"),
        ("dec", "media valid?"),
        ("box", "CREATE JOB / OPEN LIVE SESSION",
         "One background worker thread per job; live capture is limited to 4 sessions"),
        ("box", "READ NEXT FRAME", "VideoSource.read() → BGR frame + frame index (loop entry)"),
        ("box", "PREPROCESS FRAME",
         "Resize to 1280 × 720, Gaussian blur k = 5, colour and motion mask cleanup"),
        ("box", "DETECT & TRACK",
         "YOLOv4-tiny / colour+motion candidates → Kalman + Hungarian identity assignment"),
        ("box", "EXTRACT MOVEMENT FEATURES",
         "Speed (px/s), heading (deg), acceleration; per-track trajectory statistics"),
        ("box", "SCORE, FUSE & CLASSIFY",
         "Rules + Isolation Forest + scene deviation → 0.45/0.35/0.20 → Normal / Suspicious / Irregular"),
        ("box", "PERSIST & PUSH PROGRESS",
         "SQLite row per observation + WebSocket progress snapshot to the console"),
        ("dec", "more frames?"),
        ("box", "FINALISE SESSION",
         "Track summaries, run statistics, calibration snapshot, CSV and report exports"),
        ("terminal", "END · session available in the dashboard and the API"),
    ]
    ys, kinds = [], []
    yy = y + 6
    for kind, title, *rest in steps:
        if kind == "terminal":
            hh = 124
        elif kind == "dec":
            hh = dh
        else:
            hh = bh
        ys.append((yy, hh))
        kinds.append(kind)
        yy += hh + gap

    # connectors first (behind boxes)
    for i in range(len(steps) - 1):
        y0 = ys[i][0] + ys[i][1]
        y1 = ys[i + 1][0]
        c.line([(cx, y0 + 2), (cx, y1 - 2)], color=SLATE, width=6, head=True)

    for i, (kind, title, *rest) in enumerate(steps):
        ty, hh = ys[i]
        detail = rest[0] if rest else None
        if kind == "terminal":
            terminal(c, (bx0 + 90, ty, bx1 - 90, ty + hh), title)
        elif kind == "dec":
            decision(c, cx, ty + hh / 2, 620, hh - 10, title)
        else:
            acc = [BLUE, BLUE, BLUE, None, BLUE, BLUE, TEAL, TEAL, BLUE, AMBER,
                   GREEN, None, GREEN, None][i] or BLUE
            tint = {BLUE: "blue", TEAL: "teal", AMBER: "amber",
                    GREEN: "green"}.get(acc, "grey")
            node(c, (bx0, ty, bx1, ty + hh), title, detail, accent=acc,
                 tint="#FFFFFF", title_size=42, detail_size=31)

    # ---- D1 invalid media branch (left)
    d1 = ys[3]
    d1cy = d1[0] + d1[1] / 2
    rb = (100, d1cy - 78, 850, d1cy + 78)
    c.card(rb, fill=TINT["red"], outline=RED, width=3, r=14)
    c.bar(rb[0] + 1, rb[1] + 10, rb[3] - 10, RED, w=11, r=5)
    c.text((rb[0] + 34, rb[1] + 24), "REJECT WITH 4xx", size=36, bold=True, color=INK)
    c.text((rb[0] + 34, rb[1] + 76), "Corrupt or unsupported file — pick another source",
           size=26, color=MUTED, max_w=rb[2] - rb[0] - 60)
    c.line([(cx - 312, d1cy), (858, d1cy)], color=RED, width=5, head=True)
    c.text((cx - 300, d1cy - 46), "no", size=28, bold=True, color=RED)
    c.text((cx + 20, d1cy + 96), "yes", size=26, bold=True, color=GREEN)

    # ---- D2 loop back to "READ NEXT FRAME"
    d2 = ys[11]
    d2cy = d2[0] + d2[1] / 2
    n6 = ys[5]
    n6cy = n6[0] + n6[1] / 2
    lane = 2258
    c.line([(cx + 312, d2cy), (lane, d2cy), (lane, n6cy), (bx1 + 4, n6cy)],
           color=AMBER, width=5, head=True, dashed=True)
    c.text((cx + 452, d2cy - 50), "yes", size=30, bold=True, color=AMBER)
    c.text((lane - 16, (n6cy + d2cy) / 2), "next\nframe", size=27, bold=True,
           color=AMBER, anchor="ra", spacing=1.1)
    c.text((cx + 14, d2cy + 92), "no — last frame reached", size=28, bold=True,
           color=GREEN)

    # legend
    lx, ly = 150, ys[-1][0] + ys[-1][1] + 60
    legend_item(c, lx, ly, "process", "processing step")
    legend_item(c, lx + 400, ly, "decision", "decision")
    legend_item(c, lx + 760, ly, "terminal", "start / end")
    legend_item(c, lx + 1150, ly, "dashed", "repeat / return path")

    dl.footer(c, "NEURAL COMMAND  ·  Part 22  ·  Figure 2  ·  Execution workflow",
              "Rendered graphic — no diagram source")
    return c.save(os.path.join(OUT, "02_execution_workflow.png"))


if __name__ == "__main__":
    for fn in (fig1, fig2):
        print(fn())
