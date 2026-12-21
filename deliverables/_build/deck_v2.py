"""Build the review deck in the structure of 'Project Presentation Updated.pptx' (15 slides)."""
import os
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn

OUT = os.path.join(os.path.dirname(__file__), "..", "presentation_v2")
os.makedirs(OUT, exist_ok=True)
LOGO = os.path.join(os.path.dirname(__file__), "..", "..", "ppt", "LOGO.jpg")
FIG = os.path.join(os.path.dirname(__file__), "..", "presentation", "figures")

MAROON = RGBColor(0x9E, 0x1B, 0x32)
DARK = RGBColor(0x1F, 0x29, 0x37)
GREY = RGBColor(0x6B, 0x72, 0x80)
LIGHT = RGBColor(0xF7, 0xF2, 0xF3)
LINE = RGBColor(0xE3, 0xD2, 0xD6)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FONT = "Arial"

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]
W, H, M = 13.333, 7.5, 0.75
CW = W - 2 * M
PROJECT = "Intelligent Irregular Object Tracking & Scene-Aware Anomaly Detection"
page = [0]


def slide():
    return prs.slides.add_slide(BLANK)


def box(s, x, y, w, h, fill=None, line=None, lw=1.0, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08):
    shp = s.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(lw)
    shp.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        try:
            shp.adjustments[0] = radius
        except Exception:
            pass
    tf = shp.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.08)
    tf.margin_top = tf.margin_bottom = Inches(0.04)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    return shp


def tb(s, x, y, w, h, anchor=MSO_ANCHOR.TOP):
    t = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = t.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    return tf


def p(tf, text="", size=18, bold=False, color=DARK, align=PP_ALIGN.LEFT, before=0, after=6,
      first=False, italic=False, line=1.0, bullet=None, indent=0.24, spacing=None):
    par = tf.paragraphs[0] if first else tf.add_paragraph()
    par.alignment = align
    if line:
        par.line_spacing = line
    par.space_before = Pt(before)
    par.space_after = Pt(after)
    if spacing:
        setattr(par, "_spc", spacing)
    if bullet:
        pPr = par._p.get_or_add_pPr()
        pPr.set("marL", str(int(Inches(indent))))
        pPr.set("indent", str(-int(Inches(indent))))
        pPr.append(pPr.makeelement(qn("a:buChar"), {"char": bullet}))
    r = par.add_run()
    r.text = text
    f = r.font
    f.name = FONT
    f.size = Pt(size)
    f.bold = bold
    f.italic = italic
    f.color.rgb = color
    return par


def chrome(title, num=True):
    page[0] = len(prs.slides) + 1
    s = slide()
    tf = tb(s, M, 0.34, CW - 0.75, 0.62, MSO_ANCHOR.MIDDLE)
    p(tf, title, size=24, bold=True, color=MAROON, first=True)
    box(s, M, 1.0, CW, 0.035, fill=MAROON, shape=MSO_SHAPE.RECTANGLE)
    s.shapes.add_picture(LOGO, Inches(W - M - 0.52), Inches(0.26), height=Inches(0.52))
    ftf = tb(s, M, 7.03, CW - 0.9, 0.28)
    p(ftf, PROJECT, size=8, color=GREY, first=True)
    ntf = tb(s, W - M - 0.8, 7.03, 0.8, 0.28)
    p(ntf, (str(page[0]) if num else ""), size=9, color=MAROON, bold=True, align=PP_ALIGN.RIGHT, first=True)
    return s


# ---------------------------------------------------------------- 1. title
s = slide()
box(s, 0, 0, W, 1.0, fill=MAROON, shape=MSO_SHAPE.RECTANGLE)
tf = tb(s, 0.6, 0.14, W - 1.2, 0.72, MSO_ANCHOR.MIDDLE)
p(tf, "DEPARTMENT OF ARTIFICIAL INTELLIGENCE & DATA SCIENCE", size=14, bold=True,
  color=WHITE, align=PP_ALIGN.CENTER, first=True, after=2)
p(tf, "Lakireddy Bali Reddy College of Engineering (Autonomous), Mylavaram", size=10,
  color=RGBColor(0xF2, 0xDC, 0xE0), align=PP_ALIGN.CENTER, after=0)
s.shapes.add_picture(LOGO, Inches(W / 2 - 0.8), Inches(1.22), height=Inches(1.6))
tf = tb(s, 0.9, 3.02, W - 1.8, 1.35, MSO_ANCHOR.TOP)
p(tf, "INTELLIGENT IRREGULAR OBJECT TRACKING AND", size=27, bold=True, color=MAROON,
  align=PP_ALIGN.CENTER, first=True, after=0, line=1.05)
p(tf, "SCENE-AWARE ANOMALY DETECTION", size=27, bold=True, color=MAROON,
  align=PP_ALIGN.CENTER, after=0, line=1.05)
p(tf, "USING COMPUTER VISION", size=27, bold=True, color=MAROON,
  align=PP_ALIGN.CENTER, after=0, line=1.05)
tf = tb(s, M, 4.52, CW, 0.4)
p(tf, "Major / Final Year Project  |  Project Review – 1", size=12, color=GREY,
  align=PP_ALIGN.CENTER, first=True)
# team card
box(s, 1.05, 5.15, 5.3, 1.5, fill=LIGHT, line=LINE)
tf = tb(s, 1.25, 5.28, 4.9, 1.28)
p(tf, "BATCH NO. 05  |  TEAM MEMBERS", size=9.5, bold=True, color=MAROON, first=True, after=5)
for n in ("Anand Teja Dasari", "Mounika Gudivada", "Akshay Pavan Vallabhapurapu"):
    p(tf, n, size=12.5, color=DARK, after=1, bullet="•", indent=0.16)
# guide card
box(s, 6.98, 5.15, 5.3, 1.5, fill=LIGHT, line=LINE)
tf = tb(s, 7.18, 5.28, 4.9, 1.28)
p(tf, "PROJECT GUIDE", size=9.5, bold=True, color=MAROON, first=True, after=5)
p(tf, "Dr. Divvela Srinivasa Rao", size=13, bold=True, color=DARK, after=1)
p(tf, "Associate Professor", size=11, color=GREY, after=0)
box(s, M, 7.16, CW, 0.02, fill=MAROON, shape=MSO_SHAPE.RECTANGLE)

# ---------------------------------------------------------------- 2. overview
s = chrome("PROJECT OVERVIEW")
tf = tb(s, M, 1.3, 7.35, 0.5)
p(tf, "An intelligent video-monitoring system that detects, tracks, learns normal behaviour and explains every anomaly.",
  size=12.5, italic=True, color=GREY, first=True)
tf = tb(s, M, 1.95, 7.35, 4.6)
items = [
    ("Detects", "objects in video with YOLOv4-tiny and HSV colour/shape analysis."),
    ("Tracks", "each object with a stable ID using a Kalman filter and Hungarian assignment."),
    ("Records", "trajectory and motion — speed, heading, acceleration, zone."),
    ("Learns", "the normal movement pattern of that scene during calibration."),
    ("Compares", "every object with its own history and with the surrounding objects."),
    ("Explains", "each flag in words and stores the evidence in SQLite."),
]
for i, (k, v) in enumerate(items):
    par = p(tf, "", size=13, first=(i == 0), after=9, bullet="•")
    r = par.runs[0]
    r.font.bold = False
    r.text = ""
    r2 = par.add_run(); r2.text = k + " "
    r2.font.name = FONT; r2.font.size = Pt(13); r2.font.bold = True; r2.font.color.rgb = MAROON
    r3 = par.add_run(); r3.text = v
    r3.font.name = FONT; r3.font.size = Pt(13); r3.font.color.rgb = DARK
# right card
box(s, 8.55, 1.3, 4.03, 3.95, fill=LIGHT, line=LINE)
tf = tb(s, 8.78, 1.48, 3.6, 3.6)
p(tf, "CORE CONCEPT", size=10, bold=True, color=MAROON, first=True, after=10)
for i, stage in enumerate(("DETECT", "TRACK", "LEARN NORMAL", "COMPARE", "DETECT ANOMALY", "EXPLAIN")):
    p(tf, stage, size=12.5, bold=True, color=DARK, after=1, bullet="▸", indent=0.22)
    if i < 5:
        p(tf, "↓", size=10, color=MAROON, after=1)
p(tf, "A camera observes a scene; if most objects move normally and one changes direction, speed or route, the system flags it and says why.",
  size=9.5, italic=True, color=GREY, before=8, after=0)

# ---------------------------------------------------------------- 3. problem
s = chrome("PROBLEM STATEMENT & MOTIVATION")
tf = tb(s, M, 1.3, 7.4, 0.32)
p(tf, "THE PROBLEM", size=10, bold=True, color=MAROON, first=True)
tf = tb(s, M, 1.68, 7.4, 3.0)
probs = [
    "Surveillance still depends on operators watching CCTV continuously.",
    "Fixed thresholds and manual configuration do not adapt when the scene changes.",
    "Most systems score each object in isolation and ignore surrounding behaviour.",
    "Scores are returned without an understandable reason.",
    "Deep models need GPUs and labelled abnormal-event data.",
]
for i, t in enumerate(probs):
    p(tf, t, size=12.5, color=DARK, first=(i == 0), after=9, bullet="•", line=1.05)
box(s, M, 3.55, 7.4, 1.15, fill=LIGHT, line=LINE)
tf = tb(s, M + 0.2, 3.65, 7.0, 0.95, MSO_ANCHOR.MIDDLE)
p(tf, "RESEARCH QUESTION", size=9, bold=True, color=MAROON, first=True, after=3)
p(tf, "“How can a system learn normal movement in a given environment and identify objects that deviate from both their own pattern and the behaviour of surrounding objects?”",
  size=10.5, italic=True, color=DARK, after=0, line=1.05)
# right: motivation
box(s, 8.5, 1.3, 4.08, 3.4, fill=LIGHT, line=LINE)
tf = tb(s, 8.72, 1.45, 3.65, 4.2)
p(tf, "MOTIVATION", size=10, bold=True, color=MAROON, first=True, after=8)
p(tf, "Most objects:", size=10, color=GREY, after=1)
p(tf, "→  →  →  →  →", size=17, bold=True, color=DARK, after=8)
p(tf, "One object:", size=10, color=GREY, after=1)
p(tf, "←  ←  ←  ←", size=17, bold=True, color=MAROON, after=10)
p(tf, "The behaviour is obvious to a human. The system should find it automatically and explain it — without a rule written for that camera.",
  size=10.5, color=DARK, after=0, line=1.1)

# ---------------------------------------------------------------- 4. existing system
s = chrome("EXISTING SYSTEM & LIMITATIONS")
tf = tb(s, M, 1.28, CW, 0.3)
p(tf, "TYPICAL EXISTING PIPELINE", size=10, bold=True, color=MAROON, first=True)
stages = ["VIDEO", "OBJECT\nDETECTION", "OBJECT\nTRACKING", "RULE / ML\nMODEL", "ANOMALY\nSCORE"]
for i, st in enumerate(stages):
    x = M + i * 2.42
    shp = box(s, x, 1.6, 2.25, 0.62, fill=(MAROON if i == 4 else LIGHT), line=MAROON)
    t = shp.text_frame
    p(t, st.replace("\n", " "), size=9.5, bold=True, color=(WHITE if i == 4 else DARK),
      align=PP_ALIGN.CENTER, first=True, after=0)
    if i < 4:
        a = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x + 2.25), Inches(1.77), Inches(0.17), Inches(0.28))
        a.fill.solid(); a.fill.fore_color.rgb = MAROON; a.line.fill.background(); a.shadow.inherit = False

rows = [
    ("Fixed thresholds", "May not adapt across different environments"),
    ("Individual analysis", "May ignore how surrounding objects behave"),
    ("Manual configuration", "Human intervention needed for every camera"),
    ("Labelled datasets", "Supervised models need abnormal-event data"),
    ("Black-box output", "Reason for the flag is not explained"),
    ("Computational cost", "Deep models need powerful hardware"),
]
tbl = s.shapes.add_table(len(rows) + 1, 2, Inches(M), Inches(2.55), Inches(CW), Inches(0.42 * (len(rows) + 1))).table
tbl.columns[0].width = Inches(3.6)
tbl.columns[1].width = Inches(CW - 3.6)
tbl.first_row = False
tbl.horz_banding = False
for j, htxt in enumerate(("LIMITATION", "ISSUE")):
    c = tbl.cell(0, j)
    c.fill.solid(); c.fill.fore_color.rgb = MAROON
    c.margin_left = Inches(0.12); c.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf = c.text_frame; tf.word_wrap = True
    p(tf, htxt, size=10, bold=True, color=WHITE, first=True, after=0)
for i, (a, b) in enumerate(rows, start=1):
    for j, txt in enumerate((a, b)):
        c = tbl.cell(i, j)
        c.fill.solid(); c.fill.fore_color.rgb = (LIGHT if i % 2 else WHITE)
        c.margin_left = Inches(0.12); c.margin_top = Inches(0.04); c.margin_bottom = Inches(0.04)
        c.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf = c.text_frame; tf.word_wrap = True
        p(tf, txt, size=10.5, bold=(j == 0), color=(MAROON if j == 0 else DARK), first=True, after=0)

# ---------------------------------------------------------------- 5-7. literature
LIT = [
    ("Track Any Anomalous Object: A Granular Video Anomaly Detection Pipeline (2025)", "Object-level anomaly localisation", "No lightweight self-calibration or scene-relative comparison"),
    ("Odd-One-Out: Anomaly Detection by Comparing with Neighbors (2025)", "Neighbour comparison of instances", "Visual instances, not motion trajectories"),
    ("VERA: Explainable VAD via Verbalized Learning of Vision-Language Representations (2025)", "Vision-language verbalised explanations", "Heavy models, high compute cost"),
    ("Anomaly Detection in Crowd Scenes via Cross Trajectories (2025)", "Crossing-trajectory motion structure", "Crowd level, not per-object reasons"),
    ("Deep Learning Based Anomaly Detection in Real-Time Video (2025)", "Deep spatio-temporal learning", "Cost and limited interpretability"),
    ("C2Net: Content-Dependent and Content-Independent Cross-Attention Network (2024)", "Cross-attention feature fusion", "No tracking, trajectory or scene-relative reason"),
    ("Appearance-Motion Heterogeneous Networks for Video Anomaly Detection (2024)", "Appearance and motion branches", "Complex, needs large training data"),
    ("Human-Centric VAD via Variational Autoencoders and Trajectory Prediction (2024)", "VAE with predicted trajectories", "Human-centric; no rule-level output"),
    ("A Survey on Deep Learning Models for Anomaly Trajectory Detection (2026)", "Survey of trajectory models", "No deployable lightweight system"),
    ("Trajectory-Based Anomaly Detection in Highway Traffic (2024)", "Vehicle trajectory features", "Domain-specific, limited explanation"),
]
groups = [(0, 4), (4, 7), (7, 10)]
for gi, (a, b) in enumerate(groups):
    s = chrome("LITERATURE SURVEY (%d of 3)" % (gi + 1))
    tf = tb(s, M, 1.18, CW, 0.3)
    p(tf, "Recent work (2024–2026) on video anomaly detection, trajectory analysis and explainability",
      size=10.5, italic=True, color=GREY, first=True)
    subset = LIT[a:b]
    tbl = s.shapes.add_table(len(subset) + 1, 4, Inches(M), Inches(1.58), Inches(CW),
                             Inches(0.42 + 0.7 * len(subset))).table
    widths = (0.5, 4.65, 3.3, CW - 8.45)
    for j, w in enumerate(widths):
        tbl.columns[j].width = Inches(w)
    tbl.first_row = False
    tbl.horz_banding = False
    for j, htxt in enumerate(("#", "WORK (YEAR)", "METHOD", "GAP")):
        c = tbl.cell(0, j)
        c.fill.solid(); c.fill.fore_color.rgb = MAROON
        c.margin_left = Inches(0.1); c.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf = c.text_frame; tf.word_wrap = True
        p(tf, htxt, size=9.5, bold=True, color=WHITE,
          align=(PP_ALIGN.CENTER if j == 0 else PP_ALIGN.LEFT), first=True, after=0)
    for i, (title, method, gap) in enumerate(subset, start=1):
        for j, txt in enumerate((str(a + i), title, method, gap)):
            c = tbl.cell(i, j)
            c.fill.solid(); c.fill.fore_color.rgb = (LIGHT if i % 2 else WHITE)
            c.margin_left = Inches(0.1); c.margin_top = Inches(0.05); c.margin_bottom = Inches(0.05)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = c.text_frame; tf.word_wrap = True
            p(tf, txt, size=9.5, bold=(j == 1), color=(MAROON if j == 0 else DARK),
              align=(PP_ALIGN.CENTER if j == 0 else PP_ALIGN.LEFT), first=True, after=0, line=1.02)

# ---------------------------------------------------------------- 8. proposed system
s = chrome("PROPOSED SYSTEM")
pillars = [
    ("1", "Self-Calibrating Normal Behaviour", "Observes the scene at the start of a run and learns its normal speed, heading and flow."),
    ("2", "Individual Anomaly Detection", "Isolation Forest checks whether an object's own behaviour has changed."),
    ("3", "Scene-Relative Anomaly Detection", "Compares the object's speed and heading with the surrounding objects."),
    ("4", "Anomaly Fusion", "Combines rule, machine-learning and scene signals into one score."),
    ("5", "Explainable Decision", "Produces a readable reason for every flagged object."),
]
for i, (num, head, body) in enumerate(pillars):
    x = M + i * (CW + 0.14) / 5
    w = (CW - 4 * 0.14) / 5
    box(s, x, 1.55, w, 2.5, fill=LIGHT, line=LINE)
    badge = box(s, x + 0.18, 1.72, 0.42, 0.42, fill=MAROON, line=None, shape=MSO_SHAPE.OVAL)
    p(badge.text_frame, num, size=13, bold=True, color=WHITE, align=PP_ALIGN.CENTER, first=True, after=0)
    tf = tb(s, x + 0.18, 2.26, w - 0.36, 1.7)
    p(tf, head, size=10, bold=True, color=MAROON, first=True, after=5, line=1.02)
    p(tf, body, size=9, color=DARK, after=0, line=1.06)
box(s, M, 4.35, CW, 1.0, fill=MAROON)
tf = tb(s, M + 0.2, 4.42, CW - 0.4, 0.86, MSO_ANCHOR.MIDDLE)
p(tf, "HOW THE FINAL DECISION IS FORMED", size=9, bold=True, color=RGBColor(0xF2, 0xDC, 0xE0),
  align=PP_ALIGN.CENTER, first=True, after=4)
p(tf, "INDIVIDUAL BEHAVIOUR   +   SCENE BEHAVIOUR   +   RULE-BASED CHECK      →      FINAL ANOMALY STATUS",
  size=12, bold=True, color=WHITE, align=PP_ALIGN.CENTER, after=0)
tf = tb(s, M, 5.65, CW, 1.1)
p(tf, "No labelled abnormal data is required: the scene baseline is measured during the run, and every decision keeps the evidence that produced it.",
  size=10.5, italic=True, color=GREY, align=PP_ALIGN.CENTER, first=True, after=0)

# ---------------------------------------------------------------- 9. architecture
s = chrome("THREE-OBJECTIVE ARCHITECTURE")
cols = [
    ("OBJECTIVE 1", "SEE & TRACK", ["VIDEO INPUT (file / webcam)", "PREPROCESS (1280x720, blur)", "DETECT (YOLOv4-tiny + HSV)", "TRACK (Kalman + Hungarian)", "TRAJECTORY MANAGER"],
     "Detect objects, assign IDs and keep trajectory history."),
    ("OBJECTIVE 2", "LEARN & ANALYZE", ["MOTION FEATURES (speed, heading)", "SCENE CALIBRATION (p10/p50/p90)", "INDIVIDUAL ANALYSIS (Isolation Forest)", "SCENE ANALYSIS (flow share)", "ZONE / LOITERING STATE"],
     "Extract motion, learn normal behaviour, analyse object and scene."),
    ("OBJECTIVE 3", "DETECT, EXPLAIN & SHOW", ["ANOMALY SIGNALS (rule + ML + scene)", "FUSION (0.45 / 0.35 / 0.20)", "STATUS (Normal / Suspicious / Irregular)", "EXPLANATION ENGINE", "SQLite + CSV + React console"],
     "Combine signals, classify, explain, store and display."),
]
colw = (CW - 2 * 0.35) / 3
for ci, (obj, name, steps, note) in enumerate(cols):
    x = M + ci * (colw + 0.35)
    head = box(s, x, 1.3, colw, 0.78, fill=MAROON)
    tf = head.text_frame
    p(tf, obj, size=8, bold=True, color=RGBColor(0xF2, 0xDC, 0xE0), align=PP_ALIGN.CENTER, first=True, after=1)
    p(tf, name, size=12, bold=True, color=WHITE, align=PP_ALIGN.CENTER, after=0)
    y = 1.3 + 0.78 + 0.1
    for si, st in enumerate(steps):
        shp = box(s, x, y, colw, 0.5, fill=LIGHT, line=LINE)
        p(shp.text_frame, st, size=8.5, bold=True, color=DARK, align=PP_ALIGN.CENTER, first=True, after=0)
        y += 0.5
        if si < len(steps) - 1:
            a = s.shapes.add_shape(MSO_SHAPE.DOWN_ARROW, Inches(x + colw / 2 - 0.07), Inches(y + 0.01), Inches(0.14), Inches(0.16))
            a.fill.solid(); a.fill.fore_color.rgb = MAROON; a.line.fill.background(); a.shadow.inherit = False
            y += 0.18
    tf = tb(s, x, 5.62, colw, 0.66)
    p(tf, note, size=9, italic=True, color=GREY, align=PP_ALIGN.CENTER, first=True, after=0, line=1.05)
tf = tb(s, M, 6.45, CW, 0.32)
p(tf, "SEE  →  TRACK  →  LEARN  →  COMPARE  →  DETECT  →  EXPLAIN  →  SHOW",
  size=11, bold=True, color=MAROON, align=PP_ALIGN.CENTER, first=True, after=0)

# ---------------------------------------------------------------- 10. technologies
s = chrome("TECHNOLOGIES USED")
tech = [
    ("PROGRAMMING", ["Python 3.12", "FastAPI service"]),
    ("COMPUTER VISION", ["OpenCV (DNN, contours)", "HSV colour segmentation", "KNN background subtraction"]),
    ("TRACKING", ["Kalman filter", "Hungarian assignment", "Custom multi-object tracker"]),
    ("MACHINE LEARNING", ["scikit-learn", "Isolation Forest", "Statistical baselines"]),
    ("DATA PROCESSING", ["NumPy", "Pandas", "SciPy"]),
    ("STORAGE & OUTPUT", ["SQLite (schema v3)", "CSV and report export", "WebSocket progress"]),
    ("CONSOLE", ["React 19", "TypeScript + Vite", "Overview, tracks, anomalies"]),
    ("DEVELOPMENT", ["Git / GitHub", "VS Code", "Pytest + Vitest"]),
]
cw_, ch_ = 2.92, 2.05
for i, (head, items_) in enumerate(tech):
    r_, c_ = divmod(i, 4)
    x = 0.6 + c_ * (cw_ + 0.23)
    y = 1.35 + r_ * (ch_ + 0.25)
    box(s, x, y, cw_, ch_, fill=LIGHT, line=LINE)
    tf = tb(s, x + 0.16, y + 0.16, cw_ - 0.32, ch_ - 0.3)
    p(tf, head, size=9.5, bold=True, color=MAROON, first=True, after=6)
    for it in items_:
        p(tf, it, size=9.5, color=DARK, after=3, bullet="•", indent=0.17, line=1.02)
tf = tb(s, 0.6, 6.0, CW, 0.4)
p(tf, "Everything runs on a CPU; no GPU and no paid service is required.", size=10, italic=True,
  color=GREY, align=PP_ALIGN.CENTER, first=True, after=0)

# ---------------------------------------------------------------- 11. anomaly + explainability
s = chrome("ANOMALY DETECTION & EXPLAINABILITY")
levels = [
    ("LEVEL 1", "INDIVIDUAL ANOMALY", "Is this object's movement unusual compared with its learned behaviour?", "Isolation Forest, 80 trees, contamination 0.08"),
    ("LEVEL 2", "SCENE-RELATIVE ANOMALY", "Is it behaving differently from the surrounding objects?", "Speed vs scene p90, heading vs dominant flow"),
    ("LEVEL 3", "RULE-BASED CHECK", "Does it break an interpretable motion rule?", "6 rules with severity: speed, flow, erratic turn, acceleration, loiter, zone"),
]
lw_ = (CW - 2 * 0.3) / 3
for i, (lvl, head, q, tech_txt) in enumerate(levels):
    x = M + i * (lw_ + 0.3)
    box(s, x, 1.3, lw_, 2.0, fill=LIGHT, line=LINE)
    tf = tb(s, x + 0.18, 1.42, lw_ - 0.36, 1.8)
    p(tf, lvl, size=8.5, bold=True, color=MAROON, first=True, after=3)
    p(tf, head, size=11, bold=True, color=DARK, after=5, line=1.03)
    p(tf, q, size=9.5, color=DARK, after=6, line=1.05)
    p(tf, tech_txt, size=8, italic=True, color=GREY, after=0, line=1.05)
box(s, M, 3.48, CW, 0.62, fill=MAROON)
tf = tb(s, M + 0.2, 3.52, CW - 0.4, 0.54, MSO_ANCHOR.MIDDLE)
p(tf, "S = 0.45 · RULE  +  0.35 · ML  +  0.20 · SCENE        →        NORMAL  < 0.40  |  SUSPICIOUS 0.40–0.75  |  IRREGULAR ≥ 0.75",
  size=11, bold=True, color=WHITE, align=PP_ALIGN.CENTER, first=True, after=0)
chips = [("NORMAL", RGBColor(0x2E, 0x7D, 0x32)), ("SUSPICIOUS", RGBColor(0xC7, 0x7A, 0x00)), ("IRREGULAR", MAROON)]
cx = M
for label, col in chips:
    wch = 2.35
    shp = box(s, cx, 4.28, wch, 0.36, fill=col, line=None)
    p(shp.text_frame, label, size=9.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER, first=True, after=0)
    cx += wch + 0.18
tf = tb(s, M + 7.85, 4.3, CW - 7.85, 0.32, MSO_ANCHOR.MIDDLE)
p(tf, "each band has its own colour in the console", size=9, italic=True, color=GREY, first=True, after=0)
box(s, M, 4.85, CW, 1.6, fill=WHITE, line=LINE)
tf = tb(s, M + 0.22, 4.98, CW - 0.44, 1.38)
p(tf, "EXAMPLE OF A GENERATED EXPLANATION", size=8.5, bold=True, color=MAROON, first=True, after=4)
p(tf, "“Object 04 moved at 2.1× the scene's 90th-percentile speed and turned against the dominant flow for 0.8 s — flagged Irregular (score 0.91) by the speed rule and the scene check.”",
  size=11.5, italic=True, color=DARK, after=3, line=1.08)
p(tf, "Every verdict keeps the rule, forest score and scene deviation that produced it, so it can be audited frame by frame.",
  size=8.5, color=GREY, after=0)

# ---------------------------------------------------------------- 12. contributions & applications
s = chrome("KEY CONTRIBUTIONS & APPLICATIONS")
tf = tb(s, M, 1.28, 7.1, 0.3)
p(tf, "KEY CONTRIBUTIONS", size=9.5, bold=True, color=MAROON, first=True)
contrib = [
    ("Self-Calibrating Behaviour Learning", "Learns the normal pattern of the specific environment instead of relying on fixed behaviour definitions."),
    ("Scene-Relative Anomaly Detection", "Judges an object against the surrounding objects, not only against itself."),
    ("Multi-Level Analysis", "Combines individual, scene and rule evidence before any object is flagged."),
    ("Explainable Output", "Turns scores into a readable reason for each flagged object."),
    ("Lightweight End-to-End System", "Classical CV plus lightweight ML with a working console, on CPU-only hardware."),
]
y = 1.66
for i, (head, body) in enumerate(contrib):
    badge = box(s, M, y, 0.34, 0.34, fill=MAROON, line=None, shape=MSO_SHAPE.OVAL)
    p(badge.text_frame, str(i + 1), size=10.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER, first=True, after=0)
    tf = tb(s, M + 0.46, y - 0.03, 6.5, 0.9)
    p(tf, head, size=11, bold=True, color=DARK, first=True, after=1)
    p(tf, body, size=9.5, color=GREY, after=0, line=1.03)
    y += 0.86
box(s, 7.95, 1.28, 4.63, 3.3, fill=LIGHT, line=LINE)
tf = tb(s, 8.15, 1.42, 4.25, 0.3)
p(tf, "POTENTIAL APPLICATIONS", size=9.5, bold=True, color=MAROON, first=True)
apps = ["Factories", "Warehouses", "Traffic / Parking", "Transport Stations", "Campus Monitoring", "Hospitals", "Restricted Areas"]
for i, a_ in enumerate(apps):
    r_, c_ = divmod(i, 2)
    shp = box(s, 8.18 + c_ * 2.22, 1.84 + r_ * 0.46, 2.06, 0.34, fill=WHITE, line=LINE, radius=0.4)
    p(shp.text_frame, a_, size=9, bold=True, color=DARK, align=PP_ALIGN.CENTER, first=True, after=0)
tf = tb(s, 8.15, 3.66, 4.25, 1.2)
p(tf, "A monitoring and decision-support tool: it flags behaviour for human review and does not judge a person's intent.",
  size=9.5, italic=True, color=GREY, first=True, after=0, line=1.08)

# ---------------------------------------------------------------- 13. output & future scope
s = chrome("SYSTEM OUTPUT & FUTURE SCOPE")
tf = tb(s, M, 1.22, 6.4, 0.3)
p(tf, "WORKING OUTPUT — RECORDED SESSION", size=9, bold=True, color=MAROON, first=True)
s.shapes.add_picture(os.path.join(FIG, "console_overview.png"), Inches(M), Inches(1.5), width=Inches(5.8))
tf = tb(s, M, 4.08, 5.8, 0.28)
p(tf, "Session overview: outcome mix, elevated objects and per-session comparison.", size=8.5, italic=True, color=GREY, first=True)
s.shapes.add_picture(os.path.join(FIG, "console_anomalies.png"), Inches(M), Inches(4.36), width=Inches(5.8))
tf = tb(s, M, 6.55, 5.8, 0.28)
p(tf, "Anomaly centre: every tracked object with its level, speed and trajectory.", size=8.5, italic=True, color=GREY, first=True)
# right
tf = tb(s, 7.25, 1.22, 5.35, 0.3)
p(tf, "VERIFIED IN THIS BUILD", size=9, bold=True, color=MAROON, first=True)
tf = tb(s, 7.25, 1.52, 5.35, 1.35)
for i, t in enumerate(("302 backend tests and 209 console tests pass; type-check clean.",
                       "Sample clip, uploaded file and live webcam runs all persist sessions.",
                       "Every console page reads the same stored run.")):
    p(tf, t, size=9.5, color=DARK, first=(i == 0), after=4, bullet="•", indent=0.2, line=1.03)
box(s, 7.25, 3.02, 5.35, 2.72, fill=LIGHT, line=LINE)
tf = tb(s, 7.45, 3.14, 4.95, 2.5)
p(tf, "FUTURE SCOPE", size=9, bold=True, color=MAROON, first=True, after=6)
for t in ("YOLOv8 / RT-DETR detectors and ByteTrack or OC-SORT tracking",
          "Appearance re-identification for multi-camera monitoring",
          "Homography calibration so speed is reported in m/s",
          "Polygon zones drawn in the console and real-time alerts",
          "Edge-device deployment, online learning, benchmark evaluation"):
    p(tf, t, size=9.5, color=DARK, after=6, bullet="•", indent=0.2, line=1.03)
tf = tb(s, 7.25, 5.88, 5.35, 0.72)
p(tf, "No annotated benchmark is used, so MOTA / MOTP / IDF1 are not claimed; the assessment is functional and evidence-based.",
  size=9, italic=True, color=GREY, first=True, after=0, line=1.06)

# ---------------------------------------------------------------- 14. conclusion
s = chrome("CONCLUSION")
concl = [
    ("Make surveillance intelligent and useful", "The system detects and tracks objects, learns their normal movement, and finds unusual behaviour by comparing each object with itself and with the scene."),
    ("Explain every decision", "Each flagged object comes with the reason it was flagged — the rule, the forest score and the scene deviation — shown in the console and stored for review."),
    ("Self-learning, scene-aware, explainable", "Online calibration removes fixed thresholds, scene comparison removes isolated judgement, and readable explanations make the output usable."),
]
y = 1.45
for i, (head, body) in enumerate(concl):
    box(s, M, y, CW, 1.35, fill=LIGHT, line=LINE)
    badge = box(s, M + 0.22, y + 0.42, 0.5, 0.5, fill=MAROON, line=None, shape=MSO_SHAPE.OVAL)
    p(badge.text_frame, str(i + 1), size=15, bold=True, color=WHITE, align=PP_ALIGN.CENTER, first=True, after=0)
    tf = tb(s, M + 0.95, y + 0.2, CW - 1.2, 1.0, MSO_ANCHOR.MIDDLE)
    p(tf, head, size=12.5, bold=True, color=MAROON, first=True, after=3)
    p(tf, body, size=10.5, color=DARK, after=0, line=1.05)
    y += 1.5
tagx = 4.05
for label in ("Self-Learning", "Scene-Aware", "Explainable"):
    shp = box(s, tagx, 6.15, 1.75, 0.42, fill=MAROON, line=None, radius=0.5)
    p(shp.text_frame, label, size=10, bold=True, color=WHITE, align=PP_ALIGN.CENTER, first=True, after=0)
    tagx += 1.9

# ---------------------------------------------------------------- 15. thank you
page[0] += 1
s = slide()
box(s, 0, 0, W, H, fill=MAROON, shape=MSO_SHAPE.RECTANGLE)
s.shapes.add_picture(LOGO, Inches(W / 2 - 0.75), Inches(1.55), height=Inches(1.5))
tf = tb(s, 0.5, 3.35, W - 1.0, 0.9)
p(tf, "Thank you!", size=40, bold=True, color=WHITE, align=PP_ALIGN.CENTER, first=True, after=0)
tf = tb(s, 0.5, 4.35, W - 1.0, 0.6)
p(tf, "ANY QUERIES?", size=18, bold=True, color=RGBColor(0xF2, 0xDC, 0xE0), align=PP_ALIGN.CENTER, first=True, after=0)
tf = tb(s, 0.5, 5.35, W - 1.0, 0.4)
p(tf, "Batch No. 05  •  Department of AI & Data Science", size=11, color=RGBColor(0xF2, 0xDC, 0xE0),
  align=PP_ALIGN.CENTER, first=True, after=0)

path = os.path.join(OUT, "NEURAL_COMMAND_Review1.pptx")
prs.save(path)
print("saved", path, "slides:", len(prs.slides.__iter__.__self__._sldIdLst))
