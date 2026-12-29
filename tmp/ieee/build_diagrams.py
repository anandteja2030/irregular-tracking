"""Redesigned architecture diagrams and methodology flowcharts for NEURAL COMMAND.

Every diagram uses one visual language: STIXGeneral (Times-like) serif text,
white or very light tinted fills, thin coloured borders, dark-grey arrows and
orthogonal connectors. Coordinates are in inches so that font sizes and
spacing are predictable at the final IEEE column or full-page width.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon
from matplotlib import rcParams

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "NEURAL_COMMAND_IEEE_Figures"
OUT.mkdir(exist_ok=True)

FONT = "STIXGeneral"
rcParams.update({
    "font.family": FONT,
    "font.serif": [FONT],
    "mathtext.fontset": "stix",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})

# Restrained academic palette: dark navy, muted blue, teal, muted orange, grey.
NAVY = "#1F3A5F"
BLUE = "#426A9E"
TEAL = "#266F6B"
ORANGE = "#A65E24"
GREY = "#5B6573"
RUST = "#8B3A32"
INK = "#111827"
ARROW = "#374151"
GROUP = "#9AA3AF"
TINT = {
    "navy": ("#EEF3F9", NAVY),
    "blue": ("#F1F5FA", BLUE),
    "teal": ("#EEF7F5", TEAL),
    "orange": ("#FBF3EA", ORANGE),
    "grey": ("#F3F4F6", GREY),
    "plain": ("#FFFFFF", NAVY),
    "rust": ("#FBF2F0", RUST),
    "white": ("#FFFFFF", GREY),
}
LW = 0.82


def canvas(w, h):
    fig = plt.figure(figsize=(w, h))
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return fig, ax


def _shape(ax, x, y, w, h, fc, ec, lw=LW, pill=False, ls="-", z=2):
    rad = h / 2.0 if pill else 0.022
    p = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0,rounding_size={rad}",
        linewidth=lw, edgecolor=ec, facecolor=fc,
        linestyle=ls, zorder=z, mutation_aspect=1.0,
    )
    ax.add_patch(p)
    return p


def _text(ax, x, y, s, fs=6.4, bold=False, italic=False, color=INK,
          ha="center", va="center", z=4, ls=1.12):
    return ax.text(
        x, y, s, fontsize=fs, ha=ha, va=va, color=color,
        fontweight="bold" if bold else "normal",
        fontstyle="italic" if italic else "normal",
        linespacing=ls, zorder=z, family=FONT,
    )


def box(ax, x, y, w, h, title=None, body=None, style="navy",
        fs_t=6.8, fs_b=6.1, lw=LW, pill=False, bold_title=True,
        t_color=INK, b_color=INK, body_italic=False, z=2):
    fc, ec = TINT[style]
    _shape(ax, x, y, w, h, fc, ec, lw=lw, pill=pill, z=z)
    cx = x + w / 2.0
    if title is None:
        if body:
            _text(ax, cx, y + h / 2.0, body, fs=fs_b, color=b_color, z=z + 2)
        return
    if body is None:
        _text(ax, cx, y + h / 2.0, title, fs=fs_t, bold=bold_title, color=t_color, z=z + 2)
        return
    pad_t = 0.038 if not pill else 0.020
    th = (fs_t / 72.0) * 1.20 * (title.count("\n") + 1)
    _text(ax, cx, y + h - pad_t, title, fs=fs_t, bold=bold_title,
          color=t_color, va="top", z=z + 2)
    top_body = y + h - pad_t - th - 0.018
    bottom_body = y + (0.026 if not pill else 0.018)
    cy = (top_body + bottom_body) / 2.0
    _text(ax, cx, cy, body, fs=fs_b, color=b_color, italic=body_italic,
          z=z + 2, ls=1.08)


def branch(ax, x, y, w, h, title, body, weight, style="orange",
           fs_t=6.6, fs_b=5.9, fs_w=6.2):
    fc, ec = TINT[style]
    _shape(ax, x, y, w, h, fc, ec)
    cx = x + w / 2.0
    _text(ax, cx, y + h - 0.042, title, fs=fs_t, bold=True, va="top")
    _text(ax, cx, y + 0.055, weight, fs=fs_w, bold=True, color=ec, va="bottom")
    # Body sits between the weight line and the title.
    _text(ax, cx, y + h * 0.50 + 0.008, body, fs=fs_b, ls=1.10)


def diamond(ax, cx, cy, w, h, text, fs=6.3, lw=LW, fill="#FFFFFF", ec=NAVY):
    pts = [(cx - w / 2.0, cy), (cx, cy + h / 2.0), (cx + w / 2.0, cy), (cx, cy - h / 2.0)]
    ax.add_patch(Polygon(pts, closed=True, facecolor=fill, edgecolor=ec,
                         linewidth=lw, zorder=3, joinstyle="miter"))
    _text(ax, cx, cy, text, fs=fs, bold=False, z=5, ls=1.0)


def pill(ax, cx, y, w, h, title=None, body=None, style="navy", fs_t=6.7, fs_b=5.9):
    box(ax, cx - w / 2.0, y, w, h, title=title, body=body, style=style,
        fs_t=fs_t, fs_b=fs_b, pill=True)


def arrow(ax, p1, p2, color=ARROW, lw=0.75, ms=5.6, both=False, z=1, ls="-"):
    style = "<|-|>" if both else "-|>"
    a = FancyArrowPatch(
        p1, p2, arrowstyle=style, mutation_scale=ms, linewidth=lw,
        color=color, linestyle=ls, shrinkA=0, shrinkB=0, zorder=z,
        joinstyle="miter", capstyle="butt",
    )
    ax.add_patch(a)


def conn(ax, pts, color=ARROW, lw=0.75, ms=5.6, z=1):
    """Orthogonal connector: plain polyline for all but the last segment."""
    for i in range(len(pts) - 2):
        ax.plot([pts[i][0], pts[i + 1][0]], [pts[i][1], pts[i + 1][1]],
                color=color, lw=lw, zorder=z, solid_capstyle="butt")
    arrow(ax, pts[-2], pts[-1], color=color, lw=lw, ms=ms, z=z)


def label(ax, x, y, s, fs=5.8, color=ARROW, ha="center", va="center",
          italic=False, bold=False, bg=True, z=6):
    bbox = dict(boxstyle="square,pad=0.12", facecolor="white", edgecolor="none") if bg else None
    ax.text(x, y, s, fontsize=fs, ha=ha, va=va, color=color,
            fontstyle="italic" if italic else "normal",
            fontweight="bold" if bold else "normal",
            zorder=z, bbox=bbox, family=FONT)


def group(ax, x, y, w, h, text, fs=5.7):
    p = FancyBboxPatch(
        (x, y), w, h, boxstyle="round,pad=0,rounding_size=0.035",
        linewidth=0.55, edgecolor=GROUP, facecolor="none",
        linestyle=(0, (3.2, 2.2)), zorder=1,
    )
    ax.add_patch(p)
    ax.text(x + 0.035, y + h + 0.028, text.upper(), fontsize=fs,
            fontweight="bold", color=GREY, ha="left", va="bottom",
            zorder=6, family=FONT)


def save(fig, stem):
    """Vector PDF/SVG and 600-dpi PNG for each generated figure."""
    stem = stem.replace(".png", "")
    fig.savefig(OUT / f"{stem}.png", dpi=600, facecolor="white")
    fig.savefig(OUT / f"{stem}.pdf", facecolor="white")
    fig.savefig(OUT / f"{stem}.svg", facecolor="white")
    plt.close(fig)
    print("wrote", stem, "(png/pdf/svg)")


# =====================================================================
# Fig. 1 - Overall system architecture (full width)
# =====================================================================
def fig01_architecture():
    W, H = 7.0, 6.30
    fig, ax = canvas(W, H)

    # ---- Video input row
    boxes_top = H - 0.28
    src = [
        (0.20, "Sample / uploaded video"),
        (2.55, "Browser webcam"),
        (4.90, "RTSP camera stream"),
    ]
    for x, txt in src:
        box(ax, x, boxes_top - 0.32, 1.90, 0.32, body=txt, style="navy", fs_b=7.0)
    group(ax, 0.14, boxes_top - 0.37, 6.72, 0.42, "Video input")

    # ---- Frame acquisition and preprocessing
    pre_top = boxes_top - 0.32 - 0.15
    for x, _ in src:
        arrow(ax, (x + 0.95, boxes_top - 0.32), (x + 0.95, pre_top))
    box(ax, 0.95, pre_top - 0.38, 5.10, 0.38,
        title="Frame Acquisition and Preprocessing",
        body="BGR decode  |  Gaussian blur (kernel 5)  |  HSV and grayscale  |  morphology and small-blob cleanup",
        style="navy", fs_t=7.4, fs_b=6.4)
    pre_bot = pre_top - 0.38

    # ---- Object detection routes (parallel)
    det_top = pre_bot - 0.34
    det_h = 0.56
    det_bot = det_top - det_h
    dets = [
        ("Pretrained YOLOv4-tiny", "COCO weights  |  OpenCV DNN\nCPU inference, input 512"),
        ("HSV colour and contour", "six colour ranges\nsynthetic samples and fallback"),
        ("KNN background subtraction", "live webcam and RTSP\nmoving-foreground candidates"),
    ]
    for (x, (t, b)) in zip((0.20, 2.55, 4.90), dets):
        box(ax, x, det_bot, 1.90, det_h, title=t, body=b, style="blue", fs_t=7.2, fs_b=6.2)
    group(ax, 0.14, det_bot - 0.07, 6.72, det_h + 0.22, "Object detection routes")

    # Distribution line into the three routes.
    line_in = det_top + 0.075
    arrow(ax, (3.50, pre_bot), (3.50, line_in))
    ax.plot([1.15, 5.85], [line_in, line_in], color=ARROW, lw=0.75, zorder=1)
    for x in (1.15, 3.50, 5.85):
        arrow(ax, (x, line_in), (x, det_top))
    # Collection line out of the routes.
    line_out = det_bot - 0.035
    for x in (1.15, 3.50, 5.85):
        arrow(ax, (x, det_bot), (x, line_out))
    ax.plot([1.15, 5.85], [line_out, line_out], color=ARROW, lw=0.75, zorder=1)

    # ---- Tracking, features, calibration (three sequential stages in one row)
    row_top = det_bot - 0.22
    row_h = 0.46
    row_bot = row_top - row_h
    conn(ax, [(3.50, line_out), (3.50, row_top + 0.10), (1.15, row_top + 0.10), (1.15, row_top)])
    row = [
        ("Multi-Object Tracking", "Kalman + Hungarian\nHSV Re-ID and life cycle"),
        ("Movement Feature Extraction", "speed, heading, acceleration\ntrajectory statistics"),
        ("Scene-Aware Calibration", "online speed percentiles\n8-octant direction flow"),
    ]
    for (x, (t, b)) in zip((0.20, 2.55, 4.90), row):
        box(ax, x, row_bot, 1.90, row_h, title=t, body=b, style="teal", fs_t=7.1, fs_b=6.1)
    arrow(ax, (2.10, row_bot + row_h / 2.0), (2.55, row_bot + row_h / 2.0))
    arrow(ax, (4.45, row_bot + row_h / 2.0), (4.90, row_bot + row_h / 2.0))

    # ---- Anomaly channels (parallel)
    an_top = row_bot - 0.33
    an_h = 0.72
    an_bot = an_top - an_h
    chans = [
        ("Rule-Based", "interpretable movement\nrules and zone signals", "Weight 0.45", "orange"),
        ("Isolation Forest", "online outlier score on\nspeed, heading, acceleration", "Weight 0.35", "orange"),
        ("Scene-Relative", "deviation from learned\nspeed and direction", "Weight 0.20", "orange"),
    ]
    for (x, (t, b, w, st)) in zip((0.20, 2.55, 4.90), chans):
        branch(ax, x, an_bot, 1.90, an_h, t, b, w, style=st, fs_t=7.2, fs_b=6.2, fs_w=6.5)
    group(ax, 0.14, an_bot - 0.07, 6.72, an_h + 0.22, "Multi-channel anomaly detection")

    line_an_in = an_top + 0.075
    conn(ax, [(5.85, row_bot), (5.85, line_an_in)])
    ax.plot([1.15, 5.85], [line_an_in, line_an_in], color=ARROW, lw=0.75, zorder=1)
    for x in (1.15, 3.50, 5.85):
        arrow(ax, (x, line_an_in), (x, an_top))
    line_an_out = an_bot - 0.035
    for x in (1.15, 3.50, 5.85):
        arrow(ax, (x, an_bot), (x, line_an_out))
    ax.plot([1.15, 5.85], [line_an_out, line_an_out], color=ARROW, lw=0.75, zorder=1)

    # ---- Weighted fusion
    fus_top = an_bot - 0.20
    fus_h = 0.44
    arrow(ax, (3.50, line_an_out), (3.50, fus_top))
    box(ax, 1.05, fus_top - fus_h, 4.90, fus_h,
        title="Weighted Anomaly Fusion",
        body=r"$S_{\mathrm{fused}} = 0.45\,S_{\mathrm{rule}} + 0.35\,S_{\mathrm{ML}} + 0.20\,S_{\mathrm{scene}}$",
        style="orange", fs_t=7.3, fs_b=7.4)
    fus_bot = fus_top - fus_h

    # ---- Classification strip
    cls_top = fus_bot - 0.125
    cls_h = 0.40
    arrow(ax, (3.50, fus_bot), (3.50, cls_top))
    box(ax, 0.55, cls_top - cls_h, 5.90, cls_h, title="Classification",
        body="Normal: S < 0.40     |     Suspicious: 0.40 to < 0.75     |     Irregular: S >= 0.75",
        style="rust", fs_t=7.0, fs_b=6.8)
    cls_bot = cls_top - cls_h

    # ---- Evidence and events
    ev_top = cls_bot - 0.125
    ev_h = 0.40
    arrow(ax, (3.50, cls_bot), (3.50, ev_top))
    box(ax, 1.05, ev_top - ev_h, 4.90, ev_h,
        title="Evidence and Event Generation",
        body="zones  |  alerts  |  structured evidence  |  human-review records",
        style="navy", fs_t=7.3, fs_b=6.5)
    ev_bot = ev_top - ev_h

    # ---- Storage, service and console row
    inf_top = ev_bot - 0.14
    inf_h = 0.48
    conn(ax, [(3.50, ev_bot), (3.50, inf_top + 0.09), (1.15, inf_top + 0.09), (1.15, inf_top)])
    infra = [
        ("Database Persistence", "SQLite, schema version 8\nsingle-transaction session write"),
        ("FastAPI Backend", "authenticated REST API\nqueries and reports"),
        ("React Analytics Dashboard", "overview, tracks, anomalies\nscene intelligence and review"),
    ]
    for (x, (t, b)) in zip((0.20, 2.55, 4.90), infra):
        box(ax, x, inf_top - inf_h, 1.90, inf_h, title=t, body=b, style="grey", fs_t=7.0, fs_b=6.0)
    arrow(ax, (2.10, inf_top - inf_h / 2.0), (2.55, inf_top - inf_h / 2.0))
    arrow(ax, (4.45, inf_top - inf_h / 2.0), (4.90, inf_top - inf_h / 2.0))
    save(fig, "fig01_system_architecture.png")


# =====================================================================
# Fig. 2 - Video acquisition and preprocessing
# =====================================================================
def fig02_acquisition():
    W, H = 3.15, 4.60
    fig, ax = canvas(W, H)
    cx = 1.30

    # Start
    top = H - 0.12
    pill(ax, cx, top - 0.48, 2.35, 0.48, title="Video source",
         body="sample | upload | webcam | RTSP", style="navy", fs_t=6.7, fs_b=5.9)
    p1 = top - 0.48

    # Frame acquisition
    y = p1 - 0.14 - 0.42
    arrow(ax, (cx, p1), (cx, y + 0.42))
    box(ax, cx - 1.05, y, 2.10, 0.42, title="Frame acquisition",
        body="OpenCV VideoCapture; sequential decode", style="navy", fs_t=6.6, fs_b=5.8)

    # Decision: frame valid?
    dcy = y - 0.12 - 0.31
    arrow(ax, (cx, y), (cx, dcy + 0.31))
    diamond(ax, cx, dcy, 1.72, 0.62, "Frame\nvalid?", fs=6.4)
    # No branch (right)
    rej_w = 0.72
    rej_x = 2.38
    pill(ax, rej_x + rej_w / 2.0, dcy - 0.25, rej_w, 0.50, title="Reject\nframe", style="grey", fs_t=5.8)
    arrow(ax, (cx + 0.86, dcy), (rej_x, dcy))
    label(ax, (cx + 0.86 + rej_x) / 2.0, dcy + 0.075, "No", fs=5.6, italic=True)

    # Yes branch down into preprocessing group
    g_top = dcy - 0.31 - 0.20
    arrow(ax, (cx, dcy - 0.31), (cx, g_top))
    label(ax, cx + 0.11, dcy - 0.31 - 0.075, "Yes", fs=5.6, italic=True, ha="left")
    gx, gw = 0.10, 2.40
    steps = [
        ("Noise reduction", "Gaussian blur (kernel 5)"),
        ("Colour conversion", "HSV and grayscale"),
        ("Morphology and cleanup", "3 x 3 opening; blobs < 150 px removed"),
    ]
    ih, igap, pad, lab = 0.40, 0.10, 0.09, 0.13
    gh = lab + pad + 3 * ih + 2 * igap + pad
    gy = g_top - gh
    group(ax, gx, gy, gw, gh, "Image preprocessing")
    cur = g_top - lab - pad
    for i, (t, b) in enumerate(steps):
        box(ax, gx + 0.10, cur - ih, gw - 0.20, ih, title=t, body=b,
            style="teal", fs_t=6.3, fs_b=5.7)
        if i:
            arrow(ax, (cx, cur + igap), (cx, cur))
        cur -= ih + igap

    # Detection-ready frame end
    end_h = 0.46
    end_y = gy - 0.17 - end_h
    arrow(ax, (cx, gy), (cx, end_y + end_h))
    pill(ax, cx, end_y, 2.35, end_h, title="Detection-ready frame",
         body="shared input for every detector route", style="blue", fs_t=6.5, fs_b=5.7)
    save(fig, "fig02_acquisition_preprocessing.png")


# =====================================================================
# Fig. 3 - Object-detection routes
# =====================================================================
def fig03_detection():
    W, H = 3.15, 5.75
    fig, ax = canvas(W, H)
    cx = 1.30

    top = H - 0.12
    pill(ax, cx, top - 0.44, 2.35, 0.44, title="Video source",
         body="sample | upload | webcam | RTSP", style="navy", fs_t=6.6, fs_b=5.8)
    y_start = top - 0.44

    # D1: bundled sample?
    d1cy = y_start - 0.14 - 0.30
    arrow(ax, (cx, y_start), (cx, d1cy + 0.30))
    diamond(ax, cx, d1cy, 1.60, 0.60, "Bundled sample?", fs=6.3)

    # Right-hand route boxes
    rx, rw = 2.20, 0.82
    # Yes -> HSV route (leaf at bottom left/below)
    # No -> D2
    d2cy = d1cy - 0.30 - 0.16 - 0.31
    arrow(ax, (cx, d1cy - 0.30), (cx, d2cy + 0.31))
    label(ax, cx + 0.10, (d1cy - 0.30 + d2cy + 0.31) / 2.0, "No", fs=5.6, italic=True, ha="left")

    # D2: live?
    diamond(ax, cx, d2cy, 1.50, 0.64, "Live webcam\nor RTSP?", fs=6.1)
    # Yes -> live route box on the right
    live_h = 0.62
    box(ax, rx, d2cy - live_h / 2.0, rw, live_h, title="YOLOv4-tiny\n+ KNN motion",
        body="merged live\ncandidates", style="teal", fs_t=5.8, fs_b=5.2)
    arrow(ax, (cx + 0.75, d2cy), (rx, d2cy))
    label(ax, (cx + 0.75 + rx) / 2.0, d2cy + 0.075, "Yes", fs=5.6, italic=True)

    # No -> YOLO probe
    pr_top = d2cy - 0.31 - 0.16
    pr_h = 0.48
    arrow(ax, (cx, d2cy - 0.31), (cx, pr_top))
    label(ax, cx + 0.10, (d2cy - 0.31 + pr_top) / 2.0, "No", fs=5.6, italic=True, ha="left")
    box(ax, cx - 1.05, pr_top - pr_h, 2.10, pr_h, title="YOLO probe",
        body="first 12 frames of an uploaded file", style="navy", fs_t=6.4, fs_b=5.6)
    pr_bot = pr_top - pr_h

    # D3: allow-listed object?
    d3cy = pr_bot - 0.15 - 0.31
    arrow(ax, (cx, pr_bot), (cx, d3cy + 0.31))
    diamond(ax, cx, d3cy, 1.50, 0.66, "Allow-listed\nobject found?", fs=6.0)
    # Yes -> YOLOv4-tiny route (right)
    yolo_h = 0.58
    box(ax, rx, d3cy - yolo_h / 2.0, rw, yolo_h, title="YOLOv4-tiny",
        body="COCO / OpenCV\nDNN, CPU", style="blue", fs_t=6.1, fs_b=5.4)
    arrow(ax, (cx + 0.75, d3cy), (rx, d3cy))
    label(ax, (cx + 0.75 + rx) / 2.0, d3cy + 0.075, "Yes", fs=5.6, italic=True)

    # HSV route leaf below (receives D1 Yes and D3 No)
    hsv_top = d3cy - 0.31 - 0.22
    hsv_x, hsv_w, hsv_h = 0.12, 2.35, 0.50
    box(ax, hsv_x, hsv_top - hsv_h, hsv_w, hsv_h, title="HSV colour and contour",
        body="synthetic samples and non-synthetic fallback", style="blue", fs_t=6.4, fs_b=5.6)
    # D3 No
    arrow(ax, (cx, d3cy - 0.31), (cx, hsv_top))
    label(ax, cx + 0.10, (d3cy - 0.31 + hsv_top) / 2.0, "No", fs=5.6, italic=True, ha="left")
    # D1 Yes: route down the left margin to the HSV leaf
    conn(ax, [(cx - 0.80, d1cy), (0.18, d1cy), (0.18, hsv_top - 0.12), (0.40, hsv_top - 0.12), (0.40, hsv_top)])
    label(ax, (cx - 0.80 + 0.18) / 2.0, d1cy + 0.075, "Yes", fs=5.6, italic=True)

    # Merge all routes into the candidate-handling box
    out_top = hsv_top - hsv_h - 0.17
    arrow(ax, (cx, hsv_top - hsv_h), (cx, out_top))
    cand_h = 0.62
    box(ax, 0.12, out_top - cand_h, 2.91, cand_h, title="Detection candidates",
        body="bbox and centroid | colour, shape, optional class, confidence\n12-bin HSV appearance histogram", style="navy", fs_t=6.4, fs_b=5.5)
    # The live/detector YOLO routes join the candidate box through a clean right rail.
    rail_x = 3.085
    cy_cand = out_top - cand_h / 2.0
    for box_y, box_h in ((d2cy - live_h / 2.0, live_h), (d3cy - yolo_h / 2.0, yolo_h)):
        ax.plot([rx + rw, rail_x], [box_y + box_h / 2.0, box_y + box_h / 2.0],
                color=ARROW, lw=0.75, zorder=1)
    ax.plot([rail_x, rail_x], [d2cy, cy_cand], color=ARROW, lw=0.75, zorder=1)
    arrow(ax, (rail_x, cy_cand), (3.03, cy_cand))
    end_y = out_top - cand_h - 0.15 - 0.42
    arrow(ax, (cx, out_top - cand_h), (cx, end_y + 0.42))
    pill(ax, 1.575, end_y, 2.35, 0.42, title="Candidate list ready",
         body="passed to the multi-object tracker", style="grey", fs_t=6.3, fs_b=5.6)
    save(fig, "fig03_object_detection.png")


# =====================================================================
# Fig. 4 - Multi-object tracking
# =====================================================================
def fig04_tracking():
    W, H = 3.15, 5.40
    fig, ax = canvas(W, H)
    cx = 1.575

    top = H - 0.12
    def step(y, h, title, body, style="navy", fs_t=6.5, fs_b=5.75):
        box(ax, cx - 1.18, y, 2.36, h, title=title, body=body, style=style, fs_t=fs_t, fs_b=fs_b)
        return y

    y = top - 0.42
    pill(ax, cx, y, 2.35, 0.42, title="Start: detections per frame",
         body="boxes, scores and appearance histograms", style="navy", fs_t=6.5, fs_b=5.6)
    prev_bottom = y

    y -= 0.14 + 0.44
    arrow(ax, (cx, prev_bottom), (cx, y + 0.44))
    box(ax, cx - 1.18, y, 2.36, 0.44, title="Kalman prediction",
        body="constant-velocity state [cx, cy, w, h, vx, vy]", style="teal", fs_t=6.5, fs_b=5.7)
    prev_bottom = y

    y -= 0.13 + 0.48
    arrow(ax, (cx, prev_bottom), (cx, y + 0.48))
    box(ax, cx - 1.18, y, 2.36, 0.48, title="Association cost and gates",
        body="distance - 20 IoU + 25 HSV distance\ntwo stages: confident (120 px) then weak (90 px)",
        style="teal", fs_t=6.5, fs_b=5.5)
    prev_bottom = y

    y -= 0.13 + 0.40
    arrow(ax, (cx, prev_bottom), (cx, y + 0.40))
    box(ax, cx - 1.18, y, 2.36, 0.40, title="Hungarian assignment",
        body="minimum-cost one-to-one matching", style="teal", fs_t=6.5, fs_b=5.7)
    prev_bottom = y

    # Decision: match accepted?
    dcy = prev_bottom - 0.15 - 0.31
    arrow(ax, (cx, prev_bottom), (cx, dcy + 0.31))
    diamond(ax, cx, dcy, 2.00, 0.62, "Match accepted\nwithin gate?", fs=6.2)

    # Branch boxes
    br_top = dcy - 0.31 - 0.17
    br_h = 0.62
    lx, rx, bw = 0.08, 1.63, 1.44
    box(ax, lx, br_top - br_h, bw, br_h, title="Matched track",
        body="Kalman update; class vote\nappearance refresh; hits + 1", style="teal", fs_t=6.2, fs_b=5.5)
    box(ax, rx, br_top - br_h, bw, br_h, title="Unmatched track",
        body="misses + 1; coast up to 12 frames\narchive after 12 missed frames", style="grey", fs_t=6.2, fs_b=5.5)
    conn(ax, [(cx, dcy - 0.31), (cx, br_top + 0.085), (lx + bw / 2.0, br_top + 0.085), (lx + bw / 2.0, br_top)])
    label(ax, cx - 0.10, dcy - 0.31 - 0.075, "Yes", fs=5.6, italic=True, ha="right")
    conn(ax, [(cx + 1.0, dcy), (rx + bw / 2.0, dcy), (rx + bw / 2.0, br_top)])
    label(ax, (cx + 1.0 + rx + bw / 2.0) / 2.0, dcy + 0.075, "No", fs=5.6, italic=True)

    # Lifecycle and Re-ID
    lc_top = br_top - br_h - 0.22
    lc_h = 0.66
    # Orthogonal merge is cleaner than diagonal arrows.
    connector_y = br_top - br_h - 0.10
    ax.plot([lx + bw / 2.0, 1.575], [connector_y, connector_y], color=ARROW, lw=0.75, zorder=1)
    ax.plot([rx + bw / 2.0, 1.575], [connector_y, connector_y], color=ARROW, lw=0.75, zorder=1)
    ax.plot([lx + bw / 2.0, lx + bw / 2.0], [br_top - br_h, connector_y], color=ARROW, lw=0.75, zorder=1)
    ax.plot([rx + bw / 2.0, rx + bw / 2.0], [br_top - br_h, connector_y], color=ARROW, lw=0.75, zorder=1)
    arrow(ax, (1.575, connector_y), (1.575, lc_top))
    box(ax, 0.20, lc_top - lc_h, 2.75, lc_h, title="Track life cycle and appearance Re-ID",
        body="confirm at 3 hits (2 live); duplicate guard IoU > 0.35\n"
             "Re-ID: gap <= 45 frames, distance <= 240 px, hist <= 0.35\n"
             "majority class vote; trajectory keeps 400 points",
        style="teal", fs_t=6.4, fs_b=5.45)
    lc_bot = lc_top - lc_h

    end_h = 0.44
    end_y = lc_bot - 0.16 - end_h
    arrow(ax, (cx, lc_bot), (cx, end_y + end_h))
    pill(ax, cx, end_y, 2.35, end_h, title="Trajectory output",
         body="confirmed identity, boxes, tracks and appearance", style="navy", fs_t=6.5, fs_b=5.6)
    save(fig, "fig04_tracking.png")


# =====================================================================
# Fig. 5 - Movement features
# =====================================================================
def fig05_features():
    W, H = 3.15, 2.88
    fig, ax = canvas(W, H)

    top = H - 0.10
    pill(ax, 1.575, top - 0.40, 2.55, 0.40, title="Confirmed track",
         body="sequence of boxes, centroids and timestamps", style="teal",
         fs_t=6.5, fs_b=5.65)
    pill_bot = top - 0.40

    # Two parallel feature panels
    p_top = pill_bot - 0.19
    p_h = 1.22
    lx, rx, pw = 0.10, 1.61, 1.44
    for x, title, lines, style in [
        (lx, "Per-observation snapshot", [
            "speed (px/s)", "bearing (deg)", r"acceleration (px/s$^2$)",
            "heading change (deg)", "bounding-box size (px)",
        ], "teal"),
        (rx, "Trajectory summary", [
            "path length", "net displacement", "straightness D / L",
            "dwell and stop time", "revisit ratio (8 x 8 grid)",
            "cumulative turn", "end reason",
        ], "blue"),
    ]:
        fc, ec = TINT[style]
        _shape(ax, x, p_top - p_h, pw, p_h, fc, ec)
        _text(ax, x + pw / 2.0, p_top - 0.055, title, fs=6.4, bold=True, va="top")
        rule_y = p_top - 0.285
        ax.plot([x + 0.12, x + pw - 0.12], [rule_y, rule_y],
                color=ec, lw=0.5, alpha=0.65, zorder=3)
        body = "\n".join(lines)
        _text(ax, x + pw / 2.0, (rule_y + (p_top - p_h + 0.045)) / 2.0,
              body, fs=5.65, ls=1.24)
    # Split arrow from the track to both panels
    ax.plot([1.575, 1.575], [pill_bot, p_top + 0.095], color=ARROW, lw=0.75, zorder=1)
    ax.plot([lx + pw / 2.0, rx + pw / 2.0], [p_top + 0.095, p_top + 0.095],
            color=ARROW, lw=0.75, zorder=1)
    arrow(ax, (lx + pw / 2.0, p_top + 0.095), (lx + pw / 2.0, p_top))
    arrow(ax, (rx + pw / 2.0, p_top + 0.095), (rx + pw / 2.0, p_top))
    p_bot = p_top - p_h

    # Downstream use
    d_top = p_bot - 0.19
    d_h = 0.64
    ax.plot([lx + pw / 2.0, lx + pw / 2.0, 1.575], [p_bot, p_bot - 0.09, p_bot - 0.09],
            color=ARROW, lw=0.75, zorder=1)
    ax.plot([rx + pw / 2.0, rx + pw / 2.0, 1.575], [p_bot, p_bot - 0.09, p_bot - 0.09],
            color=ARROW, lw=0.75, zorder=1)
    arrow(ax, (1.575, p_bot - 0.09), (1.575, d_top))
    box(ax, 0.10, d_top - d_h, 2.95, d_h, title="Downstream use",
        body="Rule engine: instantaneous and trajectory signals\n"
             "Isolation Forest: speed, heading change, acceleration\n"
             "Scene calibration: observed speed and direction",
        style="orange", fs_t=6.4, fs_b=5.6)
    save(fig, "fig05_movement_features.png")


# =====================================================================
# Fig. 6 - Scene-aware calibration
# =====================================================================
def fig06_calibration():
    W, H = 3.15, 5.95
    fig, ax = canvas(W, H)
    cx = 1.25

    top = H - 0.12
    y = top - 0.46
    pill(ax, cx, y, 2.30, 0.46, title="Start: movement observations",
         body="speed and heading per confirmed track", style="teal", fs_t=6.5, fs_b=5.6)
    prev = y

    def proc(y, h, title, body, style="teal", fs_t=6.5, fs_b=5.65):
        box(ax, cx - 1.15, y, 2.30, h, title=title, body=body, style=style, fs_t=fs_t, fs_b=fs_b)
        return y

    y = prev - 0.13 - 0.44
    arrow(ax, (cx, prev), (cx, y + 0.44))
    box(ax, cx - 1.15, y, 2.30, 0.44, title="Per-observation features",
        body="speed (px/s), heading (deg), track ID, time", style="teal", fs_t=6.5, fs_b=5.7)
    prev = y

    y = prev - 0.13 - 0.48
    arrow(ax, (cx, prev), (cx, y + 0.48))
    box(ax, cx - 1.15, y, 2.30, 0.48, title="Sample accumulation",
        body="speed buffer up to 6000 samples\nheading counts; distinct tracks; observed seconds",
        style="teal", fs_t=6.5, fs_b=5.5)
    prev = y

    y = prev - 0.13 - 0.58
    arrow(ax, (cx, prev), (cx, y + 0.58))
    box(ax, cx - 1.15, y, 2.30, 0.58, title="Calibration readiness checks",
        body="at least 2 distinct tracks\nat least 12.0 observed seconds\nat least 30 movement samples",
        style="teal", fs_t=6.5, fs_b=5.6)
    prev = y

    # Decision ready?
    dcy = prev - 0.15 - 0.30
    arrow(ax, (cx, prev), (cx, dcy + 0.30))
    diamond(ax, cx, dcy, 1.42, 0.60, "Calibration\nready?", fs=6.2)

    # No -> warm-up end box on the right
    no_w, no_h = 0.92, 0.64
    no_x = 2.13
    pill(ax, no_x + no_w / 2.0, dcy - no_h / 2.0, no_w, no_h,
         title="Not ready", body="warm-up;\nscene score 0.0", style="grey", fs_t=5.8, fs_b=5.1)
    arrow(ax, (cx + 0.71, dcy), (no_x, dcy))
    label(ax, (cx + 0.71 + no_x) / 2.0, dcy + 0.070, "No", fs=5.5, italic=True)

    # Yes -> statistics
    st_top = dcy - 0.30 - 0.15
    arrow(ax, (cx, dcy - 0.30), (cx, st_top))
    label(ax, cx + 0.10, dcy - 0.30 - 0.075, "Yes", fs=5.6, italic=True, ha="left")
    st_h = 0.48
    box(ax, cx - 1.15, st_top - st_h, 2.30, st_h, title="Movement statistics",
        body="p10, p50 and p90 speed; mean and std\nmoving fraction", style="teal", fs_t=6.5, fs_b=5.6)
    prev = st_top - st_h

    y = prev - 0.13 - 0.52
    arrow(ax, (cx, prev), (cx, y + 0.52))
    box(ax, cx - 1.15, y, 2.30, 0.52, title="Directional flow estimation",
        body="8 octants: E, NE, N, NW, W, SW, S, SE\ndominant directions with share >= 20%",
        style="teal", fs_t=6.5, fs_b=5.55)
    prev = y

    y = prev - 0.13 - 0.46
    arrow(ax, (cx, prev), (cx, y + 0.46))
    box(ax, cx - 1.15, y, 2.30, 0.46, title="Calibration snapshot",
        body="versioned JSON in calibration_snapshots; SceneStats", style="blue", fs_t=6.5, fs_b=5.55)
    prev = y

    end_h = 0.44
    end_y = prev - 0.15 - end_h
    arrow(ax, (cx, prev), (cx, end_y + end_h))
    pill(ax, cx, end_y, 2.30, end_h, title="Baseline ready for scoring",
         body="scene-relative score uses speed and heading deviation", style="blue", fs_t=6.3, fs_b=5.4)
    save(fig, "fig06_scene_calibration.png")


# =====================================================================
# Fig. 7 - Multi-channel anomaly detection workflow
# =====================================================================
def fig07_channels():
    W, H = 3.15, 4.98
    fig, ax = canvas(W, H)
    cx = 1.575

    top = H - 0.12
    y = top - 0.44
    pill(ax, cx, y, 2.65, 0.44, title="Confirmed observation and scene baseline",
         body="movement features, trajectory statistics and zone context", style="orange", fs_t=6.3, fs_b=5.5)
    prev = y

    # Branch group
    b_top = prev - 0.28
    b_h = 0.96
    b_bot = b_top - b_h
    lane_w, lane_gap = 0.93, 0.10
    lanes = [
        ("Rule-Based", "threshold rules\non movement\nand zones", r"$S_{\mathrm{rule}}$"),
        ("Isolation Forest", "online outlier\nscore on 3\nfeatures", r"$S_{\mathrm{ML}}$"),
        ("Scene-Relative", "deviation from\nlearned speed\nand flow", r"$S_{\mathrm{scene}}$"),
    ]
    for i, (t, b, s) in enumerate(lanes):
        x = 0.08 + i * (lane_w + lane_gap)
        fc, ec = TINT["orange"]
        _shape(ax, x, b_bot, lane_w, b_h, fc, ec)
        _text(ax, x + lane_w / 2.0, b_top - 0.042, t, fs=6.1, bold=True, va="top")
        _text(ax, x + lane_w / 2.0, b_top - 0.30 - 0.23, b, fs=5.6, ls=1.10)
        _text(ax, x + lane_w / 2.0, b_bot + 0.075, s, fs=6.0, bold=True, color=ec, va="bottom")
    group(ax, 0.03, b_bot - 0.06, 3.09, b_h + 0.13, "Three independent channels")

    # Distribution into the three channel boxes
    line_in = b_top + 0.058
    arrow(ax, (cx, prev), (cx, line_in))
    ax.plot([0.545, 2.605], [line_in, line_in], color=ARROW, lw=0.75, zorder=1)
    for i in range(3):
        x = 0.08 + i * (lane_w + lane_gap) + lane_w / 2.0
        arrow(ax, (x, line_in), (x, b_top))
    # Collector out of the channels into fusion
    line_out = b_bot - 0.035
    for i in range(3):
        x = 0.08 + i * (lane_w + lane_gap) + lane_w / 2.0
        arrow(ax, (x, b_bot), (x, line_out))
    ax.plot([0.545, 2.605], [line_out, line_out], color=ARROW, lw=0.75, zorder=1)

    # Fusion
    fus_top = b_bot - 0.25
    arrow(ax, (cx, line_out), (cx, fus_top))
    fus_h = 0.52
    box(ax, 0.25, fus_top - fus_h, 2.65, fus_h, title="Weighted fusion",
        body=r"$S_{\mathrm{fused}} = 0.45\,S_{\mathrm{rule}} + 0.35\,S_{\mathrm{ML}} + 0.20\,S_{\mathrm{scene}}$",
        style="orange", fs_t=6.5, fs_b=6.4)
    prev = fus_top - fus_h

    # Classification
    y = prev - 0.13 - 0.50
    arrow(ax, (cx, prev), (cx, y + 0.50))
    box(ax, 0.25, y, 2.65, 0.50, title="Classification",
        body="Normal: S < 0.40\nSuspicious: 0.40 to < 0.75  |  Irregular: S >= 0.75",
        style="rust", fs_t=6.5, fs_b=5.8)
    prev = y

    # Evidence generation
    y = prev - 0.13 - 0.52
    arrow(ax, (cx, prev), (cx, y + 0.52))
    box(ax, 0.25, y, 2.65, 0.52, title="Evidence generation",
        body="fired rules, channel notes and measurements\nlevel, explanation lines and recommended action",
        style="navy", fs_t=6.5, fs_b=5.6)
    prev = y

    end_h = 0.46
    end_y = prev - 0.15 - end_h
    arrow(ax, (cx, prev), (cx, end_y + end_h))
    pill(ax, cx, end_y, 2.65, end_h, title="Stored evidence and event",
         body="anomaly_evidence, alert episodes and review records", style="grey", fs_t=6.4, fs_b=5.5)
    save(fig, "fig07_anomaly_channels.png")


# =====================================================================
# Fig. 8 - Weighted fusion and classification detail
# =====================================================================
def fig08_fusion():
    W, H = 3.15, 3.58
    fig, ax = canvas(W, H)

    top = H - 0.12
    c_top = top - 0.86
    cw, gap = 0.93, 0.10
    scores = [
        ("Rule score", r"$S_{\mathrm{rule}}$", "weight 0.45", "orange"),
        ("Isolation Forest", r"$S_{\mathrm{ML}}$", "weight 0.35", "orange"),
        ("Scene score", r"$S_{\mathrm{scene}}$", "weight 0.20", "orange"),
    ]
    for i, (t, s, w, st) in enumerate(scores):
        x = 0.08 + i * (cw + gap)
        fc, ec = TINT[st]
        _shape(ax, x, c_top, cw, 0.86, fc, ec)
        _text(ax, x + cw / 2.0, c_top + 0.86 - 0.06, t, fs=6.2, bold=True, va="top")
        _text(ax, x + cw / 2.0, c_top + 0.43, s, fs=6.8, color=ec)
        _text(ax, x + cw / 2.0, c_top + 0.10, w, fs=5.6, color=INK, va="bottom")

    # Weighted sum
    fus_top = c_top - 0.20
    fus_h = 0.52
    for i in range(3):
        x = 0.08 + i * (cw + gap) + cw / 2.0
        arrow(ax, (x, c_top), (x, fus_top))
    box(ax, 0.25, fus_top - fus_h, 2.65, fus_h, title="Weighted sum",
        body=r"$S_{\mathrm{fused}} = 0.45\,S_{\mathrm{rule}} + 0.35\,S_{\mathrm{ML}} + 0.20\,S_{\mathrm{scene}}$",
        style="orange", fs_t=6.5, fs_b=6.4)
    fus_bot = fus_top - fus_h

    # Classification bands
    band_top = fus_bot - 0.20
    arrow(ax, (1.575, fus_bot), (1.575, band_top + 0.07))
    ax.plot([0.545, 2.605], [band_top + 0.07, band_top + 0.07], color=ARROW, lw=0.75, zorder=1)
    bands = [
        ("Normal", "S < 0.40", "teal"),
        ("Suspicious", "0.40 to < 0.75", "orange"),
        ("Irregular", "S >= 0.75", "rust"),
    ]
    bh = 0.46
    for i, (t, rng, st) in enumerate(bands):
        x = 0.08 + i * (cw + gap)
        arrow(ax, (x + cw / 2.0, band_top + 0.07), (x + cw / 2.0, band_top))
        fc, ec = TINT[st]
        _shape(ax, x, band_top - bh, cw, bh, "#FFFFFF", ec, lw=0.9)
        _text(ax, x + cw / 2.0, band_top - 0.15, t, fs=6.0, bold=True, color=ec)
        _text(ax, x + cw / 2.0, band_top - 0.33, rng, fs=5.45)
    band_bot = band_top - bh

    # Worked example
    ex_top = band_bot - 0.22
    ex_h = 0.56
    box(ax, 0.25, ex_top - ex_h, 2.65, ex_h, title="Worked example",
        body=r"$S_{\mathrm{rule}} = 0.90,\ S_{\mathrm{ML}} = 0.20,\ S_{\mathrm{scene}} = 0.40$" + "\n"
             + r"$S_{\mathrm{fused}} = 0.405 + 0.070 + 0.080 = 0.555 \rightarrow \mathrm{Suspicious}$",
        style="grey", fs_t=6.2, fs_b=5.55, body_italic=False)
    ex_bot = ex_top - ex_h

    _text(ax, 1.575, ex_bot - 0.17, "Scores are bounded anomaly indicators, not probabilities of intent.",
          fs=5.35, italic=True, color=GREY)
    save(fig, "fig08_fusion.png")


# =====================================================================
# Fig. 9 - Complete end-to-end application workflow
# =====================================================================
def fig09_end_to_end():
    W, H = 3.15, 6.32
    fig, ax = canvas(W, H)
    cx = 1.22

    top = H - 0.10
    y = top - 0.38
    pill(ax, cx, y, 2.25, 0.38, title="Operator Opens Dashboard", style="navy", fs_t=6.4)
    prev = y

    steps = [
        ("Video Selection", "sample, upload, webcam or RTSP", "navy", 0.40),
        ("Analysis Initiation", "source validation; job or live session", "navy", 0.42),
    ]
    for t, b, st, h in steps:
        y = prev - 0.085 - h
        arrow(ax, (cx, prev), (cx, y + h))
        box(ax, cx - 1.12, y, 2.24, h, title=t, body=b, style=st, fs_t=6.35, fs_b=5.6)
        prev = y

    # Decision: source valid?
    dcy = prev - 0.10 - 0.31
    arrow(ax, (cx, prev), (cx, dcy + 0.31))
    diamond(ax, cx, dcy, 1.80, 0.62, "Source valid?", fs=6.2)
    # No -> error shown (end)
    err_w, err_h = 0.80, 0.56
    err_x = 2.27
    pill(ax, err_x + err_w / 2.0, dcy - err_h / 2.0, err_w, err_h,
         title="Show Error", body="in console", style="grey", fs_t=5.7, fs_b=5.2)
    arrow(ax, (cx + 0.90, dcy), (err_x, dcy))
    label(ax, (cx + 0.90 + err_x) / 2.0, dcy + 0.075, "No", fs=5.5, italic=True)

    # Yes continues
    prev_bottom = dcy - 0.31
    yes_arrow_gap = 0.145
    label(ax, cx + 0.10, dcy - 0.31 - yes_arrow_gap / 2.0, "Yes", fs=5.5, italic=True, ha="left")

    more = [
        ("Frame Processing", "decode, blur, HSV / grayscale", "navy", 0.38),
        ("Object Detection", "selected detection route", "blue", 0.38),
        ("Multi-Object Tracking", "Kalman, Hungarian, HSV Re-ID", "teal", 0.38),
        ("Scene-Aware Calibration", "online baseline; score before update", "teal", 0.38),
        ("Anomaly Analysis", "three channels and weighted fusion", "orange", 0.38),
        ("Results Generation", "evidence, alerts and review views", "orange", 0.38),
        ("Database Storage", "SQLite single-transaction session write", "grey", 0.38),
    ]
    first = True
    for t, b, st, h in more:
        y = prev_bottom - (yes_arrow_gap if first else 0.085) - h
        arrow(ax, (cx, prev_bottom), (cx, y + h))
        box(ax, cx - 1.12, y, 2.24, h, title=t, body=b, style=st, fs_t=6.3, fs_b=5.5)
        prev_bottom = y
        first = False

    end_h = 0.44
    end_y = prev_bottom - 0.095 - end_h
    arrow(ax, (cx, prev_bottom), (cx, end_y + end_h))
    pill(ax, cx, end_y, 2.30, end_h, title="Dashboard Visualization",
         body="overview, tracks, anomalies, scene, reports", style="navy", fs_t=6.4, fs_b=5.5)
    save(fig, "fig09_end_to_end.png")


# =====================================================================
# Fig. 10 - Storage, API and console integration
# =====================================================================
def fig10_integration():
    W, H = 3.15, 4.10
    fig, ax = canvas(W, H)
    cx = 1.575

    top = H - 0.12
    con_top = top
    con_h = 0.64
    box(ax, 0.12, con_top - con_h, 2.91, con_h, title="React Analytics Console",
        body="Command Overview | Video Studio | Track Explorer\nAnomaly Center | Scene Intelligence | Evaluation and Reports",
        style="navy", fs_t=6.6, fs_b=5.5)
    con_bot = con_top - con_h

    # FastAPI and engine services
    mid_top = con_bot - 0.28
    mid_h = 0.86
    fx, fw = 0.12, 1.42
    ex, ew = 1.76, 1.27
    box(ax, fx, mid_top - mid_h, fw, mid_h, title="FastAPI backend",
        body="auth and RBAC\nsessions and queries\njobs, live and reports", style="blue", fs_t=6.3, fs_b=5.45)
    box(ax, ex, mid_top - mid_h, ew, mid_h, title="Engine services",
        body="pipeline and\nlive capture\npersistence,\nevaluation", style="teal", fs_t=6.3, fs_b=5.35)
    # React <-> FastAPI
    arrow(ax, (fx + fw / 2.0, con_bot), (fx + fw / 2.0, mid_top), both=True)
    label(ax, fx + fw / 2.0 + 0.36, (con_bot + mid_top) / 2.0, "HTTPS / JSON", fs=5.3, italic=True)
    # FastAPI <-> Engine
    arrow(ax, (fx + fw, mid_top - mid_h / 2.0), (ex, mid_top - mid_h / 2.0), both=True)
    mid_bot = mid_top - mid_h

    # SQLite
    db_top = mid_bot - 0.28
    db_h = 0.66
    arrow(ax, (fx + fw / 2.0, mid_bot), (fx + fw / 2.0, db_top), both=True)
    label(ax, fx + fw / 2.0 + 0.37, (mid_bot + db_top) / 2.0, "queries", fs=5.2, italic=True)
    arrow(ax, (ex + ew / 2.0, mid_bot), (ex + ew / 2.0, db_top), both=True)
    label(ax, ex + ew / 2.0 + 0.40, (mid_bot + db_top) / 2.0, "single writer", fs=5.2, italic=True)
    box(ax, 0.12, db_top - db_h, 2.91, db_h, title="SQLite database (schema version 8)",
        body="sessions | tracks and points | calibration snapshots\nanomaly evidence | alerts and reviews | audit log",
        style="grey", fs_t=6.4, fs_b=5.45)
    db_bot = db_top - db_h

    # Cross-cutting security and operations band
    ops_top = db_bot - 0.24
    ops_h = 0.62
    box(ax, 0.12, ops_top - ops_h, 2.91, ops_h, title="Cross-cutting security and operations",
        body="session cookies, CSRF, RBAC and rate limits\naudit log, retention, backups and health checks", style="grey",
        fs_t=6.2, fs_b=5.35, lw=0.65)
    save(fig, "fig10_integration.png")


def main():
    fig01_architecture()
    fig02_acquisition()
    fig03_detection()
    fig04_tracking()
    fig05_features()
    fig06_calibration()
    fig07_channels()
    fig08_fusion()
    fig09_end_to_end()
    fig10_integration()


if __name__ == "__main__":
    main()
