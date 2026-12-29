"""Section III (part B) - features, calibration, channels, fusion, zones, evidence, integration."""

BLOCKS = [
    ("h2", "F. Movement Feature Extraction and Trajectory Analysis"),
    ("p", "For each tracked object the feature extractor computes a per-observation "
          "snapshot from the last two distinct trajectory positions. With "
          "displacement (dx, dy) and elapsed time dt between consecutive positions, "
          "speed and bearing are:"),
    ("eq", ("v = sqrt(dx^2 + dy^2) / dt;  theta = atan2(-dy, dx)",
            r"v = \frac{\sqrt{\Delta x^2 + \Delta y^2}}{\Delta t},\quad \theta = \mathrm{atan2}(-\Delta y,\Delta x)")),
    ("p", "Bearing follows the image convention: 0 degrees points right and angles "
          "increase counter-clockwise because image y grows downwards. Acceleration "
          "is computed from two windows of five frames to reduce pixel-quantisation "
          "noise: the mean speed of the most recent window minus the mean speed of "
          "the previous window, divided by the mean window duration. Heading change "
          "is the absolute wrapped difference between the current and previous "
          "bearing, in [0, 180]. These values form the vector in (1)."),
    ("p", "A second level summarises the whole trajectory. Path length L is the sum "
          "of segment lengths, net displacement D is the distance from first to last "
          "point, and straightness is D / L. Dwell time is the time between the first "
          "and last point, and stop time is the number of samples with speed below "
          "5 px/s divided by the frame rate. Revisit ratio is 1 minus unique cells "
          "over total cells on an 8 x 8 grid normalised to the track's own extent, "
          "which detects back-and-forth and circular paths without depending on "
          "camera distance. Cumulative turn is the sum of absolute heading changes. "
          "The movement analyser adds smoothed speed and heading, stops, turns, "
          "repeated paths, back-and-forth movement, circular motion, loitering, "
          "nearest-object distance, group movement, dwell time and an end reason "
          "(left view, detector miss or occlusion). These descriptors are "
          "interpretable by construction and feed the rules and explanations (Fig. 5)."),
    ("figure", {"file": "fig05_movement_features.png", "width": 3.15,
                "caption": "Fig. 5. Movement-feature extraction at per-observation "
                           "and trajectory level, and the downstream use of each feature set."}),

    ("h2", "G. Scene-Aware Online Calibration"),
    ("p", "ScenarioCalibrator observes the current run and learns what normal "
          "movement looks like in that scene. It stores positive speed samples in a "
          "bounded deque of at most 6000 values, records distinct track identifiers, "
          "accumulates observed seconds and counts headings in eight octants (E, NE, "
          "N, NW, W, SW, S, SE). Calibration becomes ready only when all three "
          "conditions hold: at least 2 distinct tracks, at least 12.0 observed "
          "seconds and at least 30 movement samples. The condition is deliberately "
          "conjunctive, so a long static video or a single fast object cannot produce "
          "a baseline by itself."),
    ("p", "The scene statistics are the 10th, 50th and 90th speed percentiles, mean, "
          "standard deviation, the normalised octant histogram, the moving fraction "
          "and the dominant directions. A direction is dominant when its octant "
          "share is at least 20 percent, and at most the two strongest directions "
          "are retained. Flow share is the total share of the dominant octants. The "
          "baseline is saved as a versioned JSON snapshot in calibration_snapshots "
          "together with the readiness parameters. Optional camera scene profiles "
          "store camera-level calibration records that can be built from samples or "
          "imported from a session."),
    ("p", "Scene-relative scoring compares one observation with the ready baseline. "
          "If speed exceeds 1.5 times p90 the score gains 0.4; if it exceeds 1.2 "
          "times p90 it gains 0.2; if it is below p50 / 4 and above 1 px/s it gains "
          "0.2. If the flow share is at least 0.30 and the heading is more than 70 "
          "degrees from every dominant heading, the score gains 0.3; if there is no "
          "strong dominant flow but the heading is more than 115 degrees from the "
          "nearest dominant heading, it gains 0.15. The contributions are summed "
          "and clamped to [0, 1]. Because calibration is per run, a new scene needs "
          "a short warm-up before scene scores become informative (Fig. 6)."),
    ("figure", {"file": "fig06_scene_calibration.png", "width": 3.15,
                "caption": "Fig. 6. Online scene-calibration workflow: sample "
                           "accumulation, readiness check, movement statistics, directional "
                           "flow estimation and versioned snapshot."}),

    ("h2", "H. Multi-Channel Anomaly Detection"),
    ("p", "Three independent channels score each confirmed observation. They use "
          "different evidence and fail in different ways, which is the reason for "
          "combining them. None of the channels is a trained deep anomaly network."),
    ("h3", "1) Rule-Based Anomaly Detection"),
    ("p", "The rule engine in src/anomaly/rules.py evaluates interpretable movement "
          "signals. Each fired signal has a name, a bounded severity in [0, 1] and a "
          "plain-text description. The implemented movement rules are:"),
    ("bull", [
        "excessive_speed: speed is at least 1.6 times the calibrated p90 when at "
        "least 20 samples exist; severity = min(1, 0.5 + 0.5 (ratio - 1.6) / 1.4).",
        "direction_against_flow: calibration is ready, flow share >= 0.30, the "
        "heading is more than 70 degrees from every dominant heading, and the "
        "object's own octant holds less than 25 percent of observations.",
        "erratic_heading: absolute heading change >= 45 degrees; severity rises "
        "linearly from 0.3 and saturates at 1.0.",
        "sudden_acceleration: absolute acceleration >= 1200 px/s^2; severity = "
        "min(1, |a| / 4000 + 0.25). The threshold is above detector-box jitter.",
        "loitering: dwell >= 3.0 s, net displacement <= 1.5 times the object size, "
        "and mean speed < 25 px/s; severity grows with dwell time.",
        "sudden_stop: mean speed >= 60 px/s in the track history, current speed <= "
        "5 px/s and stop time >= 1.0 s.",
        "repeated_passage: at least 12 points and revisit ratio >= 0.35; severity = "
        "min(1, 0.3 + revisit ratio).",
        "circular_motion: at least 12 points, cumulative turn >= 540 degrees and "
        "straightness < 0.5; severity = min(1, 0.3 + turn / 1800).",
        "close_proximity: nearest tracked object within 60 px; severity rises as "
        "distance falls.",
        "zone rules: zone_violation for configured dwell, plus restricted_entry, "
        "staff_only_presence, excessive_dwell, repeated_entry, zone_access_violation "
        "and zone_unusual_movement from the zone context.",
    ]),
    ("p", "Signals are sorted by descending severity and aggregated with a decay "
          "factor: S_rule = min(1, sum_i severity_i x 0.7^(i-1)). The strongest "
          "signal therefore dominates while additional signals add moderated "
          "support. The rule channel is transparent, but its thresholds are "
          "engineering defaults rather than learned optima."),
    ("h3", "2) Isolation Forest"),
    ("p", "The second channel uses scikit-learn [19] and its Isolation Forest [12] on three "
          "features: speed, heading change and acceleration. It is fitted online "
          "during the run, not on a labelled dataset. A global buffer holds at most "
          "2000 observations, and each track has a rolling window of 40 "
          "observations. The forest is refitted when at least 30 observations exist "
          "and either no model exists or 60 new observations have arrived. Fitting "
          "uses RobustScaler, 80 isolation trees, contamination 0.08 and "
          "random_state 0. The forest's decision_function value df is mapped to a "
          "global score:"),
    ("eq", ("S_global = clip(0.5 - df / 0.4 x 0.5, 0, 1)",
            r"S_{\mathrm{global}} = \mathrm{clip}\left(0.5 - \frac{\mathrm{df}}{0.4}\times 0.5,\ 0,\ 1\right)")),
    ("p", "A per-track score is computed when the track has at least 10 of its own "
          "samples. For each feature, the absolute deviation from the track median "
          "is divided by the track's interquartile range (floored at 1.0); the "
          "maximum robust deviation z_max is mapped as min(1, z_max / 4). The "
          "channel score is max(S_global, S_track). When the score is at least 0.35, "
          "the explanation names the feature with the largest robust deviation and "
          "whether it is above or below the learned median. This is online "
          "statistical model fitting, not neural-network training."),
    ("h3", "3) Scene-Relative Scoring"),
    ("p", "The third channel is the scene-relative score described in Section III-G. "
          "It contributes only when calibration is ready. It expresses how far the "
          "object's speed and heading depart from the learned scene envelope and "
          "dominant flow. A scene that has not calibrated receives a score of 0.0 "
          "with the note 'insufficient calibration', so the system does not assert an "
          "expected behaviour that it has not learned (Fig. 7)."),
    ("figure", {"file": "fig07_anomaly_channels.png", "width": 3.15,
                "caption": "Fig. 7. Multi-channel anomaly-detection workflow: three "
                           "independent channel scores, weighted fusion, classification and "
                           "evidence generation."}),

    ("h2", "I. Weighted Anomaly Fusion"),
    ("p", "AnomalyFusion combines the three bounded channel scores with fixed "
          "weights: 0.45 for rules, 0.35 for the Isolation Forest score and 0.20 for "
          "the scene-relative score (2). The weights are tunable defaults and are "
          "not learned from data. The fused score maps to three qualitative levels "
          "using thresholds 0.40 and 0.75:"),
    ("eq", ("Normal: S < 0.40;  Suspicious: 0.40 <= S < 0.75;  Irregular: S >= 0.75",
            r"\mathrm{Normal}: S<0.40;\ \mathrm{Suspicious}: 0.40\le S<0.75;\ \mathrm{Irregular}: S\ge 0.75")),
    ("p", "The interpretation is operational: a low score means that the observation "
          "is consistent with the learned baseline and the rule set, while a high "
          "score means that multiple or strong signals fired and the observation "
          "should be reviewed. The score is not the probability of a crime and it "
          "does not establish intent. As a numeric illustration, take channel scores "
          "S_rule = 0.90, S_ML = 0.20 and S_scene = 0.40. Then S_fused = 0.45 x 0.90 "
          "+ 0.35 x 0.20 + 0.20 x 0.40 = 0.405 + 0.070 + 0.080 = 0.555, which is "
          "Suspicious. With S_rule = 0.95, S_ML = 0.85 and S_scene = 0.75 the fused "
          "value is 0.4275 + 0.2975 + 0.1500 = 0.875, which is Irregular. The "
          "explanation generator then lists the highest-severity rule signals, the "
          "Isolation Forest note when S_ML > 0.40, and the scene note when S_scene > "
          "0.30 (Fig. 8)."),
    ("figure", {"file": "fig08_fusion.png", "width": 3.15,
                "caption": "Fig. 8. Weighted anomaly fusion: channel weights, "
                           "classification bands and a worked score calculation."}),

    ("h2", "J. Zone-Based Event Analysis"),
    ("p", "Zones are configured in relative frame coordinates and may be rectangles "
          "or polygons. A typed zone life cycle tracks entry, exit, dwell, repeated "
          "visits and movement inside the zone. Each event carries a session, zone, "
          "track, frame, time, dwell value, severity and structured payload in "
          "zone_events. Rectangular zones use simple coordinate containment; polygon "
          "zones use a point-in-polygon test. Zones are disabled by default and can "
          "be enabled and edited before a run."),
    ("p", "Zone policy is configurable. A zone may declare allowed object classes, "
          "a zone type such as monitored, restricted or staff_only, an entry alert, "
          "a dwell threshold and a cooldown. A class violation is reported as "
          "'object class is not in the allowed classes'; it is not described as an "
          "unauthorised person. Role-based authorization has no identity source in "
          "this build, so a role rule without a role source remains unverified and "
          "does not produce a violation. Dwell, repeated entry and unusual movement "
          "inside a zone can fire rules; per-zone cooldowns prevent one long dwell "
          "from emitting a signal on every frame. The system does not perform face "
          "recognition, employee identity verification or automatic authorization."),

    ("h2", "K. Evidence and Explainability"),
    ("p", "Every elevated observation can produce a structured evidence record in "
          "anomaly_evidence. The payload contains the classification, fused score, "
          "rule score, ML score, scene score, detector confidence, the applicable "
          "rule, observed behaviour, expected behaviour, a confidence note, "
          "measurements with units and sources, the object label, the camera or "
          "session name, an explanation line list and a recommended action. "
          "Expected behaviour is stated only when calibration or a zone threshold is "
          "available; otherwise the record says that no baseline was available. The "
          "confidence note states that all channel values are bounded anomaly "
          "scores, not probabilities."),
    ("p", "Elevated records are grouped into alert episodes in alert_episodes with "
          "a start and end frame, repeated count, severity, level and review status. "
          "Reviewers can mark anomalies or alerts as reviewed through the console; "
          "review rows are stored in anomaly_reviews and alert_reviews, and audit "
          "entries are stored in audit_log. Explanations are generated at the "
          "observation level and remain attached to reviewable records. This makes "
          "the decision traceable to a rule, a feature deviation or a scene "
          "deviation, while keeping the human reviewer in control."),

    ("h2", "L. Database and Application Integration"),
    ("p", "SQLite is the only supported store; a PostgreSQL URL is explicitly "
          "refused with an explanatory error. The schema (version 8) contains "
          "identity and configuration tables (users, auth_sessions, cameras, "
          "scene_profiles, zones, session_scene_bindings, camera_calibrations), run "
          "data (run_stats, track_summaries, track_points, track_movement, "
          "track_events, calibration_snapshots, detection_coverage), anomaly and "
          "review data (anomaly_evidence, anomaly_reviews, alert_episodes, "
          "alert_reviews, zone_events), evaluation data (ground_truth, "
          "tracking_ground_truth, evaluation_runs), and operational tables (audit_log, "
          "login_attempts, schema_migrations). A session write is performed in one "
          "transaction."),
    ("p", "FastAPI validates authentication, CSRF tokens and role permissions, and "
          "exposes routes for auth, sessions, tracks, anomalies, scene, zones, "
          "cameras, live, RTSP, jobs, evaluation, benchmarks, reports, backups, "
          "status and monitoring. The React 19 and TypeScript console calls the "
          "versioned API under /api/v1 and includes Command Overview, Video Studio, "
          "Track Explorer, Anomaly Center, Scene Intelligence, Zone Control, Camera "
          "Management, Scene Profiles, Evaluation and Reports, System Settings, "
          "Access and Audit, and System Status pages. The browser never accesses "
          "SQLite directly (Figs. 9 and 10). Table II summarises the functional "
          "modules."),
    ("table", {
        "caption": "TABLE II",
        "title": "NEURAL COMMAND FUNCTIONAL MODULES",
        "headers": ["Module", "Technique / Technology", "Primary Function", "Output"],
        "widths": [0.19, 0.25, 0.31, 0.25],
        "align": "llll",
        "fs": 6.7,
        "groups": [(0, "DETECTION AND INPUT"), (5, "TRACKING AND FEATURES"),
                   (7, "SCENE CALIBRATION"), (8, "ANOMALY ANALYSIS"),
                   (13, "STORAGE AND SERVICE"), (15, "VISUALIZATION")],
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
    ("figure", {"file": "fig09_end_to_end.png", "width": 3.15,
                "caption": "Fig. 9. Complete user-facing workflow from the dashboard "
                           "and video selection to stored results and dashboard visualization."}),
    ("figure", {"file": "fig10_integration.png", "width": 3.15,
                "caption": "Fig. 10. Integration of the React console, FastAPI backend, "
                           "engine services and SQLite database, with cross-cutting security "
                           "and operations."}),
]
