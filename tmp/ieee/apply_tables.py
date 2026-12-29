"""Apply redesigned tables and updated captions to the section modules."""
from pathlib import Path


def replace_table(path, caption, new_block):
    p = Path(path)
    s = p.read_text()
    start = s.index('    ("table", {\n        "caption": "%s"' % caption)
    end = s.index('    }),\n', start) + len('    }),\n')
    s = s[:start] + new_block + s[end:]
    p.write_text(s)


# ============================== TABLE I (sec2) ==============================
t1 = '''    ("table", {
        "caption": "TABLE I",
        "title": "COMPARATIVE LITERATURE SURVEY OF SURVEILLANCE, TRACKING AND ANOMALY DETECTION APPROACHES",
        "headers": ["Author and Year", "Research Method", "Main Contribution", "Identified Limitation"],
        "widths": [0.20, 0.20, 0.29, 0.31],
        "align": "llll",
        "fs": 7.0,
        "rows": [
            ["Stauffer and Grimson (1999) [1]", "Gaussian-mixture background", "Adaptive per-pixel background for motion segmentation", "No class or identity; sensitive to dynamic scenes"],
            ["Viola and Jones (2001) [2]", "Boosted Haar cascade", "Fast cascade detection with integral features", "Handcrafted features; limited object categories"],
            ["Liu et al. (2008) [12]", "Isolation Forest", "Fast ensemble outlier scoring on tabular features", "Feature engineering needed; no temporal model"],
            ["Redmon et al. (2016) [3]", "YOLO single-stage CNN", "Real-time detection in one network pass", "Weak on small objects compared with two-stage models"],
            ["Bewley et al. (2016) [7]", "SORT (Kalman and Hungarian)", "Simple real-time association baseline", "No appearance model; ID switches on occlusion"],
            ["Hasan et al. (2016) [13]", "Convolutional autoencoder", "Learns temporal regularity from normal frames", "Needs normal training video; opaque errors"],
            ["Wojke et al. (2017) [8]", "DeepSORT", "Deep appearance metric reduces ID switches", "Requires a separate embedding network"],
            ["Liu et al. (2018) [14]", "Future-frame prediction", "Prediction-error baseline with optical flow", "Training cost; threshold transfer issues"],
            ["Sultani et al. (2018) [15]", "Deep multiple-instance learning", "Weakly labelled anomaly ranking on CCTV", "Coarse temporal localisation; no scene baseline"],
            ["Bochkovskiy et al. (2020) [5]", "YOLOv4 and YOLOv4-tiny", "Efficient detector variants for GPU and CPU", "Pretrained weights; domain shift on CCTV"],
            ["Zhang et al. (2022) [9]", "ByteTrack", "Two-stage association using every detection box", "Depends on detector and appearance quality"],
            ["Sun and Yang (2023) [22]", "Multi-timescale trajectory prediction", "Unsupervised anomaly detection from trajectories", "Trained prediction network; needs training video"],
            ["Sun and Gong (2023) [21]", "Hierarchical semantic contrast", "Scene-aware contrastive normality learning", "Training data and compute required"],
            ["Cao et al. (2025) [23]", "Scene-dependent latent prediction", "Scene-conditioned prediction and anticipation", "Deep model; heavy training and inference"],
        ],
    }),
'''
replace_table('tmp/ieee/sec2.py', 'TABLE I', t1)

p = Path('tmp/ieee/sec2.py')
s = p.read_text()
s = s.replace('''    ("p", "Table I compares representative approaches with the implemented system. "
          "The comparison is qualitative because the studies use different datasets, "
          "annotations, hardware and evaluation protocols. Numeric accuracy values "
          "from those papers are not reproduced here, and no direct numerical "
          "comparison with NEURAL COMMAND is possible until a common labelled "
          "benchmark is evaluated."),''', '''    ("p", "Table I compares fourteen representative approaches from the reviewed "
          "literature. The comparison is qualitative because the studies use "
          "different datasets, annotations, hardware and evaluation protocols. "
          "Numeric accuracy values from those papers are not reproduced here, and "
          "no direct numerical comparison with NEURAL COMMAND is possible until a "
          "common labelled benchmark is evaluated; Table VII makes that comparison "
          "explicit."),''')
p.write_text(s)

# ============================== TABLE II (sec3b) ==============================
t2 = '''    ("table", {
        "caption": "TABLE II",
        "title": "NEURAL COMMAND FUNCTIONAL MODULES",
        "headers": ["Module", "Technique / Technology", "Primary Function", "Output"],
        "widths": [0.19, 0.25, 0.31, 0.25],
        "align": "llll",
        "fs": 6.7,
        "groups": [(0, "DETECTION AND INPUT"), (4, "TRACKING AND FEATURES"),
                   (6, "SCENE CALIBRATION"), (7, "ANOMALY ANALYSIS"),
                   (12, "STORAGE AND SERVICE"), (15, "VISUALIZATION")],
        "rows": [
            ["Input validation", "Extension, MIME, magic bytes and decode check", "Validate and classify the video source", "Source or error"],
            ["Preprocessing", "Blur, HSV/gray conversion, morphology", "Clean frames and remove small blobs", "Processed frame and masks"],
            ["YOLO detector", "Pretrained YOLOv4-tiny, OpenCV DNN", "Detect 12 allowed object classes", "Boxes, class, confidence"],
            ["Colour/contour detector", "Six HSV ranges; contour and shape analysis", "Detect synthetic or fallback objects", "Boxes, colour, shape"],
            ["KNN motion detector", "Background subtraction on live paths", "Supply live motion candidates", "Motion boxes"],
            ["Track manager", "Kalman filter; Hungarian assignment; HSV Re-ID", "Maintain identities and trajectories", "Confirmed tracks"],
            ["Feature extractor", "Speed, heading, acceleration, trajectory statistics", "Measure movement per observation and track", "Snapshots and summaries"],
            ["Scene calibrator", "Online percentiles; 8-octant direction histogram", "Learn the per-run scene baseline", "SceneStats and snapshot"],
            ["Rule engine", "Bounded-severity movement and zone rules", "Produce interpretable anomaly signals", "Rule score and signals"],
            ["Isolation Forest", "Online global and per-track outlier models", "Score statistical novelty", "ML score and top feature"],
            ["Scene-relative scorer", "Deviation from learned speed and flow", "Score scene-conditioned deviation", "Scene score and note"],
            ["Fusion and explanation", "Weighted sum; level thresholds; explanation lines", "Combine channels and explain the level", "Fused score, level, reasons"],
            ["Zone/event analyser", "Rectangle and polygon containment; typed policy", "Detect entry, exit, dwell and repeats", "Zone events"],
            ["Persistence", "Single-transaction SQLite writes", "Store sessions, evidence and reviews", "Database rows"],
            ["FastAPI backend", "Auth, RBAC, jobs, live sessions, queries, reports", "Expose the analytics service", "JSON, media and files"],
            ["React console", "TypeScript dashboard and review views", "Present and review results", "Interactive views"],
        ],
    }),
'''
replace_table('tmp/ieee/sec3b.py', 'TABLE II', t2)

# Update figure captions in sec3a
p = Path('tmp/ieee/sec3a.py')
s = p.read_text()
s = s.replace('''    ("figure", {"file": "fig01_system_architecture.png", "width": 3.15,
                "caption": "Fig. 1. Complete NEURAL COMMAND system architecture, "
                           "from video inputs to persistence and the console."}),''', '''    ("figure", {"file": "fig01_system_architecture.png", "width": 7.0, "full": True,
                "caption": "Fig. 1. Complete NEURAL COMMAND system architecture, "
                           "from video inputs through the three detection routes, "
                           "tracking, calibration, three anomaly channels and "
                           "weighted fusion to persistence and the analytics console."}),''')
s = s.replace('''                "caption": "Fig. 2. Video acquisition routes and shared preprocessing "
                           "workflow."}),''', '''                "caption": "Fig. 2. Video acquisition and shared preprocessing "
                           "workflow, including the frame-validity check."}),''')
s = s.replace('''                "caption": "Fig. 3. Object-detection route selection and the "
                           "implemented detector parameters."}),''', '''                "caption": "Fig. 3. Object-detection route selection and candidate "
                           "handling for synthetic samples, uploaded files and live sources."}),''')
s = s.replace('''                "caption": "Fig. 4. Kalman filter and Hungarian-assignment tracking "
                           "workflow with life-cycle and re-identification rules."}),''', '''                "caption": "Fig. 4. Multi-object tracking workflow: Kalman prediction, "
                           "two-stage association, Hungarian assignment, life cycle and "
                           "appearance-assisted Re-ID."}),''')
p.write_text(s)

# Update figure captions in sec3b
p = Path('tmp/ieee/sec3b.py')
s = p.read_text()
s = s.replace('''                "caption": "Fig. 5. Movement-feature extraction at observation and "
                           "trajectory level."}),''', '''                "caption": "Fig. 5. Movement-feature extraction at per-observation "
                           "and trajectory level, and the downstream use of each feature set."}),''')
s = s.replace('''                "caption": "Fig. 6. Online scene-calibration workflow and the "
                           "scene-relative scoring rules."}),''', '''                "caption": "Fig. 6. Online scene-calibration workflow: sample "
                           "accumulation, readiness check, movement statistics, directional "
                           "flow estimation and versioned snapshot."}),''')
s = s.replace('''                "caption": "Fig. 7. Three-channel anomaly-detection workflow: rules, "
                           "online Isolation Forest and scene-relative scoring."}),''', '''                "caption": "Fig. 7. Multi-channel anomaly-detection workflow: three "
                           "independent channel scores, weighted fusion, classification and "
                           "evidence generation."}),''')
s = s.replace('''                "caption": "Fig. 8. Weighted anomaly-fusion workflow, decision bands "
                           "and an illustrative score calculation."}),''', '''                "caption": "Fig. 8. Weighted anomaly fusion: channel weights, "
                           "classification bands and a worked score calculation."}),''')
s = s.replace('''                "caption": "Fig. 9. Complete end-to-end application workflow from "
                           "input validation to console display."}),''', '''                "caption": "Fig. 9. Complete user-facing workflow from the dashboard "
                           "and video selection to stored results and dashboard visualization."}),''')
s = s.replace('''                "caption": "Fig. 10. Database, FastAPI service and React dashboard "
                           "integration."}),''', '''                "caption": "Fig. 10. Integration of the React console, FastAPI backend, "
                           "engine services and SQLite database, with cross-cutting security "
                           "and operations."}),''')
p.write_text(s)

# ============================== TABLES III-VI (sec4a) ==============================
p = Path('tmp/ieee/sec4a.py')
s = p.read_text()
s = s.replace('''          "local computer, so absolute values apply to that environment. Table III "
          "lists the verified configuration together with the input inventory."),''', '''          "local computer, so absolute values apply to that environment. Table III "
          "lists the verified environment and configuration."),''')
s = s.replace('''    ("p", "Table III also summarises the inputs. The synthetic clips exercise the "
          "colour/contour route and the anomaly logic under controlled motion. The "''', '''    ("p", "The synthetic clips exercise the "
          "colour/contour route and the anomaly logic under controlled motion. The "''')
p.write_text(s)

t3 = '''    ("table", {
        "caption": "TABLE III",
        "title": "EXPERIMENTAL ENVIRONMENT AND VERIFIED CONFIGURATION",
        "headers": ["Parameter", "Configuration", "Description"],
        "widths": [0.25, 0.40, 0.35],
        "align": "lll",
        "fs": 7.0,
        "rows": [
            ["Platform", "Linux 4.19.0-gvisor, x86_64, glibc 2.39", "Cloud CPU container"],
            ["Python and OpenCV", "Python 3.12.3; OpenCV 4.14.0 (CPU build)", "No GPU used"],
            ["CPU and memory", "2 logical cores; model not reported; RSS 624.7 MiB", "Values from the performance report"],
            ["Detector", "YOLOv4-tiny, COCO-pretrained, OpenCV DNN", "Default input 512; optional 416; no fine-tuning"],
            ["Detection thresholds", "Confident >= 0.25; floor 0.15; NMS IoU 0.45", "Minimum box 16 px; maximum 40 boxes"],
            ["Allowed classes", "12-class allow-list", "person, backpack, handbag, suitcase, umbrella, chair, bench, car, truck, bus, motorbike, bicycle"],
            ["Colour detector", "HSV ranges: red, orange, yellow, green, magenta, blue", "Contour area 120-120000 px"],
            ["Tracker", "Kalman q = 2.0, R = 12.0; gate 120 px", "Minimum hits 3 file / 2 live; max age 12 frames; 400 trajectory points"],
            ["Appearance and Re-ID", "12-bin HSV histogram; cost weight 25", "Re-ID gap <= 45 frames; distance <= 240 px; hist <= 0.35"],
            ["Calibration", "Ready at >= 2 tracks, >= 12.0 s, >= 30 samples", "8 octants; dominant share >= 20%"],
            ["Anomaly fusion", "Weights 0.45 / 0.35 / 0.20; bands 0.40 / 0.75", "Rule, Isolation Forest and scene-relative scores"],
            ["Isolation Forest", "80 trees; contamination 0.08; refit every 60 observations", "Global buffer 2000; per-track window 40"],
            ["Persistence and UI", "SQLite schema version 8; FastAPI; React 19 + TypeScript", "Single-writer database; Vite console"],
            ["Test tooling", "pytest; Vitest and Testing Library; deployment script", "Backend, frontend and deployment checks"],
        ],
        "note": "Source: docs/PERFORMANCE_REPORT.md, docs/FINAL_QA_REPORT.md and repository configuration.",
    }),
'''
replace_table('tmp/ieee/sec4a.py', 'TABLE III', t3)

t4 = '''    ("table", {
        "caption": "TABLE IV",
        "title": "SYNTHETIC VIDEO PROCESSING RESULTS (COLOUR/CONTOUR ROUTE)",
        "headers": ["Video", "Frames", "Processing FPS", "Latency (ms/frame)", "Total Time (s)"],
        "widths": [0.34, 0.13, 0.20, 0.18, 0.15],
        "align": "lcccc",
        "fs": 7.0,
        "rows": [
            ["normal_traffic.mp4", "300", "26.02", "38.4", "11.809"],
            ["anomaly_clip.mp4", "420", "22.58", "44.3", "18.960"],
        ],
        "note": "End-to-end runs with SQLite persistence on the two-core CPU host. Source: docs/PERFORMANCE_REPORT.md.",
    }),
'''
replace_table('tmp/ieee/sec4a.py', 'TABLE IV', t4)

t5 = '''    ("table", {
        "caption": "TABLE V",
        "title": "YOLOV4-TINY INFERENCE PERFORMANCE (PRETRAINED COCO MODEL, CPU)",
        "headers": ["Resolution (px)", "Input Size (px)", "Inference FPS", "Latency (ms/frame)", "Peak Memory (MiB)"],
        "widths": [0.24, 0.18, 0.21, 0.21, 0.16],
        "align": "lcccc",
        "fs": 7.0,
        "rows": [
            ["640x360", "512", "12.74", "78.5", "517.1"],
            ["640x360", "416", "16.52", "60.5", "517.1"],
            ["1280x720", "512", "12.47", "80.2", "523.4"],
            ["1280x720", "416", "18.34", "54.5", "523.4"],
        ],
        "note": "Pretrained COCO model via OpenCV DNN on two logical CPU cores. Accuracy at input 416 is NOT YET MEASURED. Source: docs/PERFORMANCE_REPORT.md.",
    }),
'''
replace_table('tmp/ieee/sec4a.py', 'TABLE V', t5)

t6 = '''    ("table", {
        "caption": "TABLE VI",
        "title": "SOFTWARE TESTING AND VALIDATION",
        "headers": ["Component", "Test Category", "Verified Result", "Status"],
        "widths": [0.20, 0.24, 0.38, 0.18],
        "align": "lllc",
        "fs": 7.0,
        "rows": [
            ["Backend", "Unit and API tests", "477 passed, 0 failed, 1 warning (130.24 s)", "Passed"],
            ["Frontend", "Unit and component tests", "212 passed in 31 test files", "Passed"],
            ["Frontend", "Type checking", "TypeScript strict check, exit code 0", "Passed"],
            ["Frontend", "Production build", "Vite production bundle built", "Passed"],
            ["Deployment", "Production-mode checks", "22 of 22 checks passed", "Passed"],
            ["Persistence", "Restart recovery", "10 of 10 checks passed", "Passed"],
        ],
        "note": "Source: docs/FINAL_QA_REPORT.md. Passing software tests does not establish detection, tracking or anomaly accuracy.",
    }),
'''
replace_table('tmp/ieee/sec4a.py', 'TABLE VI', t6)

p = Path('tmp/ieee/sec4a.py')
s = p.read_text()
s = s.replace('''    ("p", "Table IV reports end-to-end processing for the two synthetic clips. "
          "normal_traffic.mp4 (300 frames) was processed at 26.02 frames per second "
          "(38.4 ms per frame, 11.809 s end to end) with a database save time of "
          "0.221 s. anomaly_clip.mp4 (420 frames) was processed at 22.58 frames per "
          "second (44.3 ms per frame, 18.96 s end to end) with a database save time "
          "of 0.267 s. Both clips used the colour/contour engine, not YOLO; these "''', '''    ("p", "Table IV reports end-to-end processing for the two synthetic clips. "
          "normal_traffic.mp4 (300 frames) was processed at 26.02 frames per second "
          "(38.4 ms per frame, 11.809 s end to end). anomaly_clip.mp4 (420 frames) "
          "was processed at 22.58 frames per second (44.3 ms per frame, 18.960 s "
          "end to end). Their database save times were 0.221 s and 0.267 s. Both "
          "clips used the colour/contour engine, not YOLO; these "''')
p.write_text(s)

# ============================== TABLE VII (sec4b) ==============================
t7 = '''    ("table", {
        "caption": "TABLE VII",
        "title": "EXISTING APPROACHES VERSUS NEURAL COMMAND: QUALITATIVE COMPARISON",
        "headers": ["Evaluation Aspect", "Existing Approaches", "NEURAL COMMAND"],
        "widths": [0.20, 0.37, 0.43],
        "align": "lll",
        "fs": 7.0,
        "rows": [
            ["Detection input", "Motion blobs; handcrafted or task-trained detectors", "Pretrained YOLOv4-tiny; HSV/contour fallback; KNN motion for live paths"],
            ["Object tracking", "Often external to the anomaly method (SORT, DeepSORT)", "Kalman and Hungarian with two-stage association and HSV Re-ID"],
            ["Scene adaptation", "Fixed thresholds or implicit in training data", "Online per-run speed percentiles and 8-octant flow; no training"],
            ["Anomaly scoring", "Thresholds, reconstruction or prediction error, latent scores", "Rule, online Isolation Forest and scene-relative weighted fusion"],
            ["Explainability", "Limited; error maps or frame-level scores", "Named rule signals, measurements, channel notes and alert episodes"],
            ["Human review", "Generally outside the scope of the method", "Review states, audit trail and evidence records in the console"],
            ["Evaluation evidence", "Study-specific benchmarks on their own datasets", "Processing and software tests measured; labelled accuracy not yet measured"],
        ],
        "note": "Qualitative comparison. Datasets, hardware and protocols differ across studies; no accuracy superiority is claimed.",
    }),
'''
replace_table('tmp/ieee/sec4b.py', 'TABLE VII', t7)

p = Path('tmp/ieee/sec4b.py')
s = p.read_text()
s = s.replace('''"preprocessing and a fair protocol; none of these exists yet. Table VII "
          "states this comparison qualitatively."),''', '''"preprocessing and a fair protocol; none of these exists yet. Table VII "
          "gives a qualitative comparison of evaluation aspects."),''')
p.write_text(s)
print('tables and captions updated')
