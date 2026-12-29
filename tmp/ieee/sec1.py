"""Section I - Introduction."""

BLOCKS = [
    ("h1", "I. INTRODUCTION"),

    ("h2", "A. Background of Intelligent Video Surveillance"),
    ("p", "Closed-circuit television (CCTV) is widely used to monitor entrances, "
          "corridors, parking areas, roads and public spaces. A camera produces a "
          "continuous stream of frames, but the meaning of that stream is usually "
          "established by a person who watches a screen. Intelligent video "
          "surveillance moves part of that work into software: the system detects "
          "objects, follows them over time, describes their movement and marks "
          "observations that deserve attention. The goal is not to replace the "
          "operator. The goal is to reduce the amount of video that a person must "
          "inspect and to present the reason why an observation was marked."),

    ("h2", "B. Challenges in Traditional CCTV Monitoring"),
    ("p", "Manual monitoring is limited by attention. An operator cannot watch many "
          "camera feeds for long periods without losing concentration, and many "
          "incidents are noticed only during a later review. Recorded video also "
          "grows quickly, so storage and search become difficult. A practical "
          "surveillance system must therefore process frames automatically, keep a "
          "usable record of what happened, and give the reviewer enough context to "
          "accept or reject a flagged event."),

    ("h2", "C. Limitations of Conventional Motion Detection"),
    ("p", "Motion detection is the simplest form of automation. Frame differencing "
          "or background subtraction marks pixels that changed, and a large changed "
          "region becomes an alert. This approach is fast and needs no training, but "
          "it answers only a weaker question: did something change? It does not say "
          "what the object is, whether it is the same object seen before, how it "
          "moved, or whether that movement is unusual for this camera. Light changes, "
          "shadows, rain and camera shake also produce changes that are not objects."),

    ("h2", "D. Importance of Object Detection and Multi-Object Tracking"),
    ("p", "Object detection turns pixels into candidate objects with bounding boxes "
          "and optional class names. A detector is still evaluated frame by frame, "
          "so the same physical object receives a new box in every frame. "
          "Multi-object tracking links these boxes into tracks and assigns an "
          "identity that survives short misses and overlaps. Tracking enables "
          "properties that a detector cannot provide on its own: trajectory, speed, "
          "direction, turns, dwell time and repeated visits. In NEURAL COMMAND, "
          "detection and tracking are separate stages, and the tracker reports a "
          "stable identifier only after the track collects enough support."),

    ("h2", "E. Need for Scene-Aware Behaviour Analysis"),
    ("p", "A movement that is normal in one scene can be suspicious in another. A "
          "vehicle moving quickly along a road is expected, while the same pixel "
          "speed in a pedestrian corridor is unusual. Perspective also changes pixel "
          "speed: a near object crosses the frame faster than a far object moving at "
          "the same real speed. A single global threshold therefore produces false "
          "alerts in busy or close scenes and misses events in distant ones. "
          "NEURAL COMMAND addresses this problem with online scene calibration. The "
          "system learns the speed range and the dominant direction of movement from "
          "the current run, then compares each object with that learned baseline. The "
          "baseline is statistical and descriptive; it is not a physical camera "
          "calibration in metres."),

    ("h2", "F. Research Problem"),
    ("p", "The problem studied in this work is to build an end-to-end surveillance "
          "pipeline that can operate on ordinary CPU hardware, use available "
          "pretrained models without claiming a new trained detector, and still "
          "produce a useful alert signal with an explanation. Formally, the system "
          "receives a video V = {F_1, F_2, ..., F_n} and must output, for every "
          "confirmed track and frame, a movement description, a calibrated scene "
          "context and an anomaly decision in the set {Normal, Suspicious, "
          "Irregular}. The decision must be accompanied by the evidence that caused "
          "it and must be stored for later review. A second requirement is honesty: "
          "the system must not report an accuracy value when no labelled ground "
          "truth has been evaluated."),

    ("h2", "G. Research Gap"),
    ("p", "Published work already provides strong detectors, trackers and anomaly "
          "detectors, and deep methods report good results on benchmark datasets. "
          "Several practical gaps remain for small, explainable deployments. First, "
          "fixed thresholds do not adapt to a new camera view. Second, many anomaly "
          "models are trained on large labelled or normal-only datasets that a small "
          "site does not have. Third, many systems return a label without a "
          "structured reason, which makes human review difficult. Fourth, detection, "
          "tracking, scoring, storage and visual analysis are often described as "
          "separate components rather than as one reproducible pipeline. NEURAL "
          "COMMAND targets these gaps with an integrated, CPU-oriented and "
          "evidence-first design. It does not claim state-of-the-art accuracy or a "
          "new mathematical algorithm."),

    ("h2", "H. Proposed Solution"),
    ("p", "NEURAL COMMAND is implemented as a Python engine, a FastAPI service, a "
          "SQLite database and a React surveillance console. The engine decodes "
          "sample, uploaded or live frames, preprocesses them, and selects a "
          "detection route. Real footage uses pretrained YOLOv4-tiny weights trained "
          "on COCO through OpenCV DNN. Synthetic demonstration clips use HSV colour "
          "segmentation and contour shape analysis. Live webcam and RTSP paths add "
          "KNN moving-foreground candidates. Detections enter a Kalman and Hungarian "
          "tracker with a 12-bin HSV appearance descriptor for recovery after short "
          "losses. Movement features feed an online calibrator and three anomaly "
          "channels: interpretable rules, an Isolation Forest fitted online, and a "
          "scene-relative comparison. The channels are fused into one bounded score. "
          "Zone events, explanations and alerts are stored in SQLite and shown in "
          "the console."),

    ("h2", "I. Main Contributions"),
    ("p", "The contributions of this work are engineering and integration "
          "contributions, supported by a working implementation and measured "
          "processing performance:"),
    ("bull", [
        "An integrated video-processing and multi-object tracking pipeline that "
        "combines pretrained deep detection, classical colour/contour detection and "
        "live motion candidates behind one frame interface.",
        "A Kalman-filter and Hungarian-assignment tracker with two-stage confident "
        "and weak association, a position gate, appearance-assisted re-identification "
        "and explicit track life-cycle rules.",
        "An online scene-calibration mechanism that learns speed percentiles, an "
        "eight-octant flow histogram and dominant directions from each run, with "
        "explicit readiness conditions and versioned snapshots.",
        "A hybrid anomaly architecture that combines interpretable movement rules, "
        "an online Isolation Forest on speed, heading change and acceleration, and "
        "scene-relative deviation scoring.",
        "A weighted fusion step that maps the three channel scores to Normal, "
        "Suspicious and Irregular levels, together with rule-level, track-level and "
        "event-level explanations.",
        "An evidence-oriented analytics platform with SQLite persistence, a FastAPI "
        "service, zone events, alert episodes, human review states and a React "
        "console with evaluation and report surfaces.",
    ]),
    ("p", "The rest of this paper is organised as follows. Section II reviews "
          "related work and identifies the gap. Section III describes the implemented "
          "methodology, including all formulas and thresholds used by the code. "
          "Section IV reports the experimental environment, measured processing "
          "performance, software verification, interface evidence and evaluation "
          "limits. Section V concludes and lists future work."),
]
