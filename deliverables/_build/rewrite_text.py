"""Rewrite the template deck's wording from the real project, text only.

Every entry is (slide, shape_id, paragraph index) -> new text, or
(slide, shape_id, (row, col, paragraph index)) for table cells. Only run text is
replaced; paragraphs, fonts, colours, fills, sizes and positions are untouched.
"""
import json
import sys
from pptx import Presentation

SRC = "deliverables/presentation_v3/NEURAL_COMMAND_Review1.pptx"

M = {}

def p(slide, shape, idx, text):
    M[(slide, shape, ("p", idx))] = text

def c(slide, shape, row, col, idx, text):
    M[(slide, shape, ("c", row, col, idx))] = text

# ---------------------------------------------------------------- slide 2
p(2, 10, 0, "The built system is a real-time video pipeline that:")
p(2, 11, 0, "Detects with 6 HSV colour ranges, contour shapes and YOLOv4-tiny COCO boxes.")
p(2, 11, 1, "Tracks with a Kalman filter and Hungarian assignment (max_age 12, min_hits 3).")
p(2, 11, 2, "Records speed, heading, acceleration, straightness and every trajectory point.")
p(2, 11, 3, "Calibrates the scene in a 12 s warm-up: speed p10/p50/p90 and 30° flow bins.")
p(2, 12, 0, "Scores each object with 6 rules (0.45), an Isolation Forest (0.35) and scene flow (0.20).")
p(2, 12, 1, "Flags the object that breaks both its own baseline and the scene's dominant direction.")
p(2, 12, 2, "Writes the reason in words and stores it in SQLite with all three score channels.")
p(2, 32, 0, "Session anomaly_clip.mp4: 420 frames at 1280×720, 4 tracks, 1060 observations — "
            "984 Normal, 68 Suspicious and 8 Irregular, all triggered by speed against the scene's p90 of 135 px/s.")

# ---------------------------------------------------------------- slide 3
p(3, 11, 0, "CCTV monitoring still relies on an operator watching continuous footage. Threshold systems "
            "tuned for one camera misfire in another, per-object scoring ignores the rest of the scene, "
            "and a bare score gives no reason an operator can act on.")
p(3, 12, 0, "Fixed speed limits break when camera, scale or traffic changes.")
p(3, 12, 1, "Normal movement is scene-specific and cannot be defined globally.")
p(3, 12, 2, "Scoring an object alone ignores how the scene around it moves.")
p(3, 12, 3, "A score without a reason cannot be reviewed or defended.")
p(3, 12, 4, "Deep video models need GPUs and long training runs.")
p(3, 12, 5, "Labelled abnormal-event data is scarce and costly to produce.")
p(3, 15, 0, "“How can a system learn normal movement from the scene itself, then flag the object that "
            "departs from both its own baseline and the surrounding flow, and state why?”")
p(3, 22, 0, "In samples/anomaly_clip.mp4 one object crosses at 740 px/s (5.5× the scene p90) while the "
            "others hold ~87 px/s — no hand-written rule needed.")

# ---------------------------------------------------------------- slide 4
c(4, 25, 0, 1, 0, "HOW THIS BUILD HANDLES IT")
c(4, 25, 1, 1, 0, "Learned per scene: speed p10/p50/p90 from a 12 s warm-up.")
c(4, 25, 2, 1, 0, "Scene score compares each object with 30° dominant-flow bins.")
c(4, 25, 3, 1, 0, "config/config.py, editable at runtime through PUT /api/v1/config.")
c(4, 25, 4, 1, 0, "Unsupervised: rules + Isolation Forest, no abnormal labels (ground_truth empty).")
c(4, 25, 5, 1, 0, "Every flag stores its rule, ML and scene parts with a written reason.")
c(4, 25, 6, 1, 0, "CPU only: 420 frames of 1280×720 in 15.2 s, no GPU and no API key.")
c(4, 25, 7, 1, 0, "Calibration repeats per session and is kept in calibration_snapshots.")

# ---------------------------------------------------------------- slide 5-7 gaps
c(5, 25, 1, 5, 0, "Frame-level localisation only; this build adds per-scene calibration and rule-level reasons.")
c(5, 25, 2, 5, 0, "Neighbour comparison on images; this build applies it to motion against flow bins.")
c(5, 25, 3, 5, 0, "Needs large vision-language models; this build explains with CPU rules and forest scores.")
c(5, 25, 4, 5, 0, "Crowd-level motion; this build reports per-object reasons and a stored evidence trail.")
c(6, 25, 1, 5, 0, "Costly and opaque; this build scores 420 frames in 15.2 s on CPU with written reasons.")
c(6, 25, 2, 5, 0, "No Kalman/Hungarian tracking or scene-relative explanation, which this build provides.")
c(6, 25, 3, 5, 0, "Complex and data-hungry; this build needs no training set beyond a 12 s warm-up.")
c(7, 25, 1, 5, 0, "Human-centric deep models; this build calibrates per scene and explains each flag.")
c(7, 25, 2, 5, 0, "A survey only — no deployable pipeline; this build ships engine, API and console.")
c(7, 25, 3, 5, 0, "Highway-specific; this build recalibrates to any scene and explains its verdicts.")

# ---------------------------------------------------------------- slide 8
p(8, 13, 0, "Warm-up of 2 tracks or 12 s measures speed p10/p50/p90 and 30° flow bins before any verdict.")
p(8, 18, 0, "Isolation Forest (80 trees, contamination 0.08) over each track's rolling 40-observation window.")
p(8, 23, 0, "Speed against the scene's p90 of 135 px/s and heading against the dominant flow (0°/180°).")
p(8, 28, 0, "0.45 rule + 0.35 ML + 0.20 scene, bands Normal < 0.40, Suspicious < 0.75, Irregular ≥ 0.75.")
p(8, 33, 0, "Emits the measured reason, e.g. “speed 740 px/s is 5.5× the scene's fast envelope (p90 135 px/s)”.")

# ---------------------------------------------------------------- slide 9
p(9, 13, 1, "(File / Sample / Live Webcam)")
p(9, 16, 1, "(1280×720 / Blur 5 / HSV)")
p(9, 19, 1, "(6 HSV Ranges / Contours)")
p(9, 22, 0, "OBJECT DETECTOR (YOLOv4-tiny, 0.25)")
p(9, 25, 1, "(Kalman + Hungarian, age 12)")
p(9, 29, 0, "Detect with HSV contours and YOLOv4-tiny, assign stable IDs and keep every trajectory point.")
p(9, 34, 1, "(Speed / Heading / Accel. / Straightness)")
p(9, 37, 1, "(p10 / p50 / p90, 12 s warm-up)")
p(9, 40, 1, "(Isolation Forest, 80 trees)")
p(9, 43, 1, "(30° Flow Bins / Scene p90)")
p(9, 44, 0, "Measure speed, heading and acceleration; learn the scene baseline; score each object alone and against the flow.")
p(9, 49, 1, "(Rule + ML + Scene)")
p(9, 52, 0, "ANOMALY FUSION (0.45/0.35/0.20)")
p(9, 55, 1, "(<0.40 / 0.40–0.75 / ≥0.75)")
p(9, 61, 1, "(OpenCV HUD / CSV / SQLite)")
p(9, 64, 0, "FASTAPI + REACT CONSOLE")
p(9, 65, 0, "Fuse the three signals, classify, write the reason, draw the HUD and persist to SQLite for the API.")

# ---------------------------------------------------------------- slide 10
p(10, 24, 1, "Isolation Forest (80 trees)")
p(10, 24, 2, "p10/p50/p90 scene baselines")
p(10, 32, 0, "OpenCV HUD overlay")
p(10, 32, 1, "React 19 console")
p(10, 32, 2, "WebSocket progress")
p(10, 36, 0, "SQLite schema v3")
p(10, 36, 1, "CSV + Markdown report")
p(10, 40, 1, "pytest + Vitest (49 files)")
p(10, 43, 0, "CONFIGURATION")
p(10, 44, 0, "config/config.py + PUT /api/v1/config")

# ---------------------------------------------------------------- slide 11
p(11, 13, 0, "Isolation Forest: 80 trees, contamination 0.08, window 40")
p(11, 18, 0, "Scene p90 of 135 px/s and 30° dominant-flow bins")
p(11, 22, 0, "6 rules: excessive speed, against flow, erratic heading, sudden accel, zone, loitering.")
p(11, 44, 0, "MEASURED — TRACK 00: IRREGULAR (SCORE 0.80)")
p(11, 45, 0, "“excessive speed (100% severity): 740 px/s is 5.5× the scene's fast envelope (p90 135 px/s)”")
p(11, 46, 0, "Measured on samples/anomaly_clip.mp4 (session anomaly_clip.mp4) — 5 of track 00's 418 observations.")
p(11, 48, 0, "Rules, forest and scene must agree before a box turns red; the console repeats the same reason "
            "with all three score channels.")

# ---------------------------------------------------------------- slide 12
p(12, 14, 0, "Speed p10/p50/p90 and 30° flow bins are learned per session in a 12 s warm-up and stored as a snapshot.")
p(12, 19, 0, "Each object's speed and heading are compared with the scene's own p90 and dominant flow, not a global constant.")
p(12, 24, 0, "0.45 rule + 0.35 Isolation Forest + 0.20 scene with bands 0.40 / 0.75, so one noisy frame cannot flag an object.")
p(12, 29, 0, "Each flag keeps its rule severity and the values behind it, e.g. 740 px/s against a p90 of 135 px/s.")
p(12, 34, 0, "CPU-only end to end: 420 frames at 1280×720 in 15.2 s, served by FastAPI to a React console.")

# ---------------------------------------------------------------- slide 13
p(13, 101, 0, "MEASURED OUTPUT — anomaly_clip.mp4 · 420 FRAMES · 1280×720 · 4 TRACKS")
p(13, 118, 0, "SESSION anomaly_clip.mp4 · measured values")
p(13, 120, 0, "SOURCE VIDEO — samples/anomaly_clip.mp4")
p(13, 121, 0, "● 30 FPS")
p(13, 127, 0, "ID 01 · NORMAL")
p(13, 129, 0, "ID 03 · NORMAL")
p(13, 131, 0, "ID 02 · SUSPICIOUS")
p(13, 133, 0, "ID 00 · IRREGULAR")
p(13, 134, 0, "5.5× p90")
p(13, 135, 0, "Speed = object mean (px/s) · score = object mean fused score · the panel quotes the peak observation")
p(13, 154, 0, "ID 01"); p(13, 155, 0, "NORMAL"); p(13, 156, 0, "80"); p(13, 157, 0, "→"); p(13, 158, 0, "0.08")
p(13, 159, 0, "ID 03"); p(13, 160, 0, "NORMAL"); p(13, 161, 0, "14"); p(13, 162, 0, "→"); p(13, 163, 0, "0.29")
p(13, 164, 0, "ID 02"); p(13, 165, 0, "SUSPICIOUS"); p(13, 166, 0, "1149"); p(13, 167, 0, "↗"); p(13, 168, 0, "0.60")
p(13, 170, 0, "ID 00"); p(13, 171, 0, "IRREGULAR"); p(13, 172, 0, "87"); p(13, 173, 0, "←"); p(13, 174, 0, "0.12")
p(13, 177, 0, "ID 00 — IRREGULAR  (peak 0.80, 5 observations)")
p(13, 177, 1, "“fired rule [excessive_speed] (100%): speed 740 px/s is 5.5× the scene's fast envelope (p90 135 px/s)”")
p(13, 180, 0, "f161  ID 00  IRREGULAR  Excessive speed 5.5× p90")
p(13, 181, 0, "f165  ID 00  IRREGULAR  Excessive speed 4.1× p90")
p(13, 182, 0, "f174  ID 02  SUSPICIOUS  Excessive speed 7.3× p90")
p(13, 29, 0, "Reduces continuous manual monitoring.")
p(13, 29, 1, "Recalibrates to each environment in a 12 s warm-up.")
p(13, 29, 2, "Scores behaviour, not only object presence.")
p(13, 29, 3, "Uses the scene's own p90 and dominant flow.")
p(13, 29, 4, "Every flag carries a reason and three scores.")
p(13, 29, 5, "Needs no labelled anomaly data — ground_truth stays empty.")
p(13, 29, 6, "Runs on CPU at ~28 fps for 1280×720 (420 frames in 15.2 s).")

# ---------------------------------------------------------------- slide 14
p(14, 12, 0, "A CPU-only engine that detects with HSV contours and YOLOv4-tiny, tracks with Kalman + Hungarian, "
            "calibrates the scene and scores every object with rules, Isolation Forest and scene flow.")
p(14, 16, 0, "Each session persists 1060 observations in SQLite with rule, ML and scene scores plus a written "
            "reason; FastAPI serves them and the React console shows tracks, anomalies and exports.")
p(14, 20, 0, "On samples/anomaly_clip.mp4 it calibrates in 12 s, flags the 5.5× speed object as Irregular (0.80) "
            "and explains why, leaving the other three tracks Normal or Suspicious.")


def main():
    prs = Presentation(SRC)
    hits = set()
    for si, slide in enumerate(prs.slides, start=1):
        for sh in slide.shapes:
            if getattr(sh, "has_table", False) and sh.has_table:
                for r, row in enumerate(sh.table.rows):
                    for ci, cell in enumerate(row.cells):
                        for pi, par in enumerate(cell.text_frame.paragraphs):
                            key = (si, sh.shape_id, ("c", r, ci, pi))
                            if key in M and M[key] is not None:
                                set_par(par, M[key]); hits.add(key)
                continue
            if not sh.has_text_frame:
                continue
            for pi, par in enumerate(sh.text_frame.paragraphs):
                key = (si, sh.shape_id, ("p", pi))
                if key in M and M[key] is not None:
                    set_par(par, M[key]); hits.add(key)

    missing = [k for k in M if k not in hits]
    print(f"entries: {len(M)}  applied: {len(hits)}  unmatched: {len(missing)}")
    for k in missing:
        print("  UNMATCHED", k, repr(M[k])[:80])
    if missing:
        return 1
    prs.save(SRC)
    print("saved", SRC)
    return 0


def set_par(par, text):
    runs = par.runs
    if not runs:
        raise SystemExit(f"paragraph without runs: {par.text!r}")
    runs[0].text = text
    for r in runs[1:]:
        r.text = ""


if __name__ == "__main__":
    sys.exit(main())
