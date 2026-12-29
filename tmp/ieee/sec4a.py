"""Section IV (part A) - environment, inputs, setup, performance, testing, limits."""

BLOCKS = [
    ("h1", "IV. EXPERIMENTATION, ANALYSIS, AND RESULTS"),

    ("h2", "A. Experimental Environment"),
    ("p", "Performance values in this section come from the project's Stage 13 "
          "performance report, measured on 2026-12-15 with "
          "scripts/benchmark_performance.py. The report describes a Linux gVisor "
          "environment with Python 3.12.3, OpenCV 4.14.0 (CPU build) and two logical "
          "CPU cores. The CPU model is not exposed in that environment and is "
          "therefore reported as unknown. Process RSS at report time was 624.7 MiB. "
          "The benchmark machine is a cloud CPU container, not the developer's "
          "local computer, so absolute values apply to that environment. Table III "
          "lists the verified environment and configuration."),

    ("h2", "B. Dataset and Input Description"),
    ("p", "The repository contains no labelled real-world CCTV training or test "
          "dataset. COCO [6] is the original 80-class dataset of the pretrained "
          "YOLOv4-tiny weights; only the class-name file and weights are present, "
          "not COCO images. Three bundled clips were generated locally by "
          "scripts/generate_samples.py with drawn coloured shapes: "
          "normal_traffic.mp4, anomaly_clip.mp4 and tiny_noise.mp4. They are "
          "demonstration and software-test inputs, not a public CCTV benchmark. "
          "User-uploaded videos are runtime analysis inputs and are not accumulated "
          "as a training set. The datasets folder contains only a README, annotation "
          "instructions and a manifest template; the labelled clips, annotations "
          "and manifest are intentionally excluded from version control."),
    ("p", "The synthetic clips exercise the "
          "colour/contour route and the anomaly logic under controlled motion. The "
          "YOLOv4-tiny benchmark exercises the real model path on 640x360 and "
          "1280x720 frames at two input sizes. The software tests exercise the API, "
          "database and engine contracts. None of these establishes real-world "
          "detection or anomaly accuracy."),
    ("table", {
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

    ("h2", "C. Experimental Setup"),
    ("p", "A recorded-video run proceeds as follows. The source is validated and "
          "assigned a session identifier. Frames are decoded in order, preprocessed "
          "and passed to the selected detector. The tracker predicts and associates "
          "tracks, the feature extractor updates movement snapshots, and the current "
          "frame is scored against the calibration baseline that exists before that "
          "frame is added to calibration. For each confirmed track the rule engine, "
          "Isolation Forest and scene-relative scorer return channel values; fusion "
          "returns a level and explanation; zone logic updates zone events. The "
          "pipeline draws boxes, identifiers, trails and levels on preview frames "
          "and writes the session to SQLite in one transaction. Uploaded videos run "
          "as background jobs with progress over WebSocket. The synthetic clips "
          "were analysed end to end with session persistence; the 300-frame and "
          "420-frame runs are the source of Table IV. The YOLO benchmark in Table V "
          "measures model inference separately, because the synthetic clips do not "
          "invoke YOLO."),

    ("h2", "D. Measured Processing Performance"),
    ("p", "Table IV reports end-to-end processing for the two synthetic clips. "
          "normal_traffic.mp4 (300 frames) was processed at 26.02 frames per second "
          "(38.4 ms per frame, 11.809 s end to end). anomaly_clip.mp4 (420 frames) "
          "was processed at 22.58 frames per second (44.3 ms per frame, 18.960 s "
          "end to end). Their database save times were 0.221 s and 0.267 s. Both "
          "clips used the colour/contour engine, not YOLO; these "
          "figures therefore describe the classical path and the surrounding "
          "pipeline, not deep-detector throughput (Fig. 21)."),
    ("table", {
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
    ("figure", {"file": "fig21_throughput.png", "width": 3.15,
                "caption": "Fig. 21. Measured end-to-end processing throughput for "
                           "the two synthetic colour/contour clips."}),
    ("p", "Table V reports YOLOv4-tiny inference measured on the two-core CPU "
          "environment. At 512 input, inference reached 12.74 FPS on 640x360 frames "
          "(78.5 ms per frame) and 12.47 FPS on 1280x720 frames (80.2 ms per frame). "
          "The optional 416 input reached 16.52 and 18.34 FPS respectively. The "
          "default remains 512 because the accuracy trade-off of 416 has not been "
          "measured on labelled footage; a higher frame rate alone is not evidence "
          "of acceptable detection quality. The model is loaded once per process and "
          "inference is serialised behind a lock because the OpenCV DNN network is "
          "not thread-safe (Fig. 22)."),
    ("table", {
        "caption": "TABLE V",
        "title": "YOLOV4-TINY INFERENCE PERFORMANCE (PRETRAINED COCO MODEL, CPU)",
        "headers": ["Resolution", "Input Size", "Inference FPS", "Latency (ms/frame)", "Peak Memory (MiB)"],
        "widths": [0.24, 0.18, 0.21, 0.21, 0.16],
        "align": "lcccc",
        "fs": 7.0,
        "rows": [
            ["640x360", "512", "12.74", "78.5", "517.1"],
            ["640x360", "416", "16.52", "60.5", "517.1"],
            ["1280x720", "512", "12.47", "80.2", "523.4"],
            ["1280x720", "416", "18.34", "54.5", "523.4"],
        ],
        "note": "Resolution and input size are in pixels. Pretrained COCO model via OpenCV DNN on two logical CPU cores. Accuracy at input 416 is NOT YET MEASURED. Source: docs/PERFORMANCE_REPORT.md.",
    }),
    ("figure", {"file": "fig22_yolo_performance.png", "width": 3.15,
                "caption": "Fig. 22. Pretrained YOLOv4-tiny CPU inference: (a) FPS "
                           "and (b) milliseconds per frame for four configurations."}),
    ("p", "Resource use is shown in Fig. 23. The YOLO runs consumed 138.5 to 152.9 "
          "percent of one core and held a peak RSS of 517.1 to 523.4 MiB. The "
          "synthetic runs consumed 112.1 to 122.4 percent of one core with peaks of "
          "576.7 and 616.2 MiB, which includes session storage. CPU values above 100 "
          "percent indicate that OpenCV used more than one logical core; they are not "
          "an error. The values confirm that the pipeline is CPU-feasible at about "
          "12.5 YOLO inference FPS on this two-core host, but they do not establish "
          "real-time operation on every camera resolution or on lower-power "
          "hardware."),
    ("figure", {"file": "fig23_resources.png", "width": 3.15,
                "caption": "Fig. 23. Measured resource use: (a) CPU as percent of "
                           "one core and (b) peak resident memory for each workload."}),
    ("p", "HTTP latency was measured against a live server on the same benchmark "
          "host. Mean latency was 5.0 ms for /health, 5.5 ms for "
          "/api/v1/auth/status, 13.0 ms for /api/v1/sessions, 8.4 ms for "
          "/api/v1/performance, 10.1 ms for /api/v1/cameras and 31.5 ms for "
          "/api/v1/system. These are API response measurements for an authenticated "
          "local server, not end-to-end video analysis times."),

    ("h2", "E. Software Testing and Validation"),
    ("p", "Table VI summarises the recorded software verification results. The "
          "backend suite ran 477 tests across 38 test modules and reported 477 "
          "passed, 0 failed and one warning in 130.24 s. The frontend suite ran 31 "
          "test files and reported 212 tests passed; TypeScript type checking "
          "exited with status 0 and the production build succeeded. A local "
          "production-mode deployment check passed 22 of 22 checks, and a restart "
          "persistence check passed 10 of 10. These results verify software "
          "contracts, persistence, authentication, queue bounds and UI behaviour. "
          "They are not model-accuracy measurements."),
    ("table", {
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

    ("h2", "F. Accuracy and Evaluation Limitations"),
    ("p", "Real-world accuracy has not yet been measured because a labelled CCTV "
          "ground-truth dataset is not currently available. The API reports "
          "accuracy_status as NOT YET MEASURED until a verified test split exists. "
          "No detection precision, recall, F1, mAP, ROC-AUC, tracking HOTA, IDF1 or "
          "anomaly confusion matrix is reported in this paper, because reporting any "
          "of them without labelled experiments would be inaccurate."),
    ("p", "The implemented evaluation framework is ready for that work. Ground "
          "truth uses an object-centric JSON schema, and predictions are "
          "frame-centric with track identifier, box, level and optional category. "
          "Matching is one-to-one per frame at IoU >= 0.5 by default. The framework "
          "computes detection precision, recall and F1, mean matched IoU, anomaly "
          "confusion matrix, anomaly precision, recall, F1 and false-positive rate, "
          "ROC curve and ROC-AUC when valid labels exist, mAP when class-labelled "
          "ground truth is supplied, tracking IDF1, HOTA, identity switches and track "
          "fragmentation. The presence of code for a metric is not a result. The "
          "only defensible statement is that the framework can measure these "
          "quantities once lawful, annotated test data is provided."),
]
