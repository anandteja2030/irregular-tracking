"""Section IV (part B) - result analysis, stored-data plots and Table VII."""

BLOCKS = [
    ("h2", "G. Experimental Result Analysis"),
    ("p", "The stored session anomaly_clip.mp4 in data/app_data.db contains 1,031 "
          "elevated evidence rows across four tracks (frames 3 to 419). The "
          "dashboard for the same run reports 1,060 total observations, split into "
          "29 Normal, 993 Suspicious and 38 Irregular observations. The difference "
          "is expected: the evidence table stores elevated observations, while the "
          "Normal count comes from the complete observation stream. This run is a "
          "synthetic colour/contour demonstration; it shows that the pipeline "
          "produces consistent, reviewable outputs, not that real CCTV anomalies "
          "are detected with any particular accuracy."),
    ("p", "Fig. 24 shows the distribution of the 1,031 stored fused scores. Values "
          "range from 0.416 to 0.860, with most observations in the Suspicious band "
          "and 38 observations at or above the 0.75 Irregular threshold. The "
          "distribution is unimodal around 0.55, which matches the dominant "
          "contribution of sustained rule signals in this clip. Fig. 25 shows the "
          "same scores over time. The per-frame maximum rises from about 0.42 at "
          "the start to roughly 0.55-0.60 in the early middle, reaches peaks near "
          "0.80 and 0.86 in later segments, and falls back between those episodes. "
          "The thresholds are decision boundaries, not observed class counts."),
    ("figure", {"file": "fig24_score_distribution.png", "width": 3.15,
                "caption": "Fig. 24. Distribution of fused anomaly scores stored for "
                           "anomaly_clip.mp4, with the 0.40 and 0.75 decision boundaries."}),
    ("figure", {"file": "fig25_score_over_time.png", "width": 3.15,
                "caption": "Fig. 25. Per-frame maximum and mean fused anomaly score "
                           "for anomaly_clip.mp4 with decision boundaries."}),
    ("p", "Scene calibration is illustrated in Figs. 26 and 27 using the stored "
          "calibration snapshot and 328 positive speed samples from the live "
          "session record. The learned percentiles are p10 = 0.9 px/s, p50 = 15.0 "
          "px/s and p90 = 101.1 px/s, with mean 42.3 px/s and standard deviation "
          "82.2 px/s. The distribution is strongly right-skewed, which is why the "
          "fast-envelope rule compares speed with p90 instead of using a symmetric "
          "z-score. The dominant direction is W with a share of 22.6 percent; the "
          "remaining octants range from 3.7 percent (SW) to 14.9 percent (NW). The "
          "flow share of 22.6 percent is below the 0.30 threshold used by the "
          "direction rule, so the system correctly avoids asserting a strong "
          "dominant flow in a scene with mixed movement."),
    ("figure", {"file": "fig26_scene_speed.png", "width": 3.15,
                "caption": "Fig. 26. Scene speed statistics from the stored live "
                           "session: (a) observed speed distribution and (b) learned p10, "
                           "p50 and p90 percentiles."}),
    ("figure", {"file": "fig27_direction_flow.png", "width": 3.15,
                "caption": "Fig. 27. Eight-octant direction histogram learned by "
                           "online scene calibration."}),
    ("p", "Fig. 28 plots the recorded trajectory points of the live session, which "
          "contains 31 track identities and 373 stored points over 1280x720 pixel "
          "space. Several tracks are short fragments, while others cross a "
          "substantial part of the frame. This visualisation is useful for checking "
          "continuity and fragmentation, but it also exposes a limitation: without "
          "a homography, pixel trajectories cannot be converted to real-world "
          "distances. Fig. 29 compares the mean channel scores over time for "
          "anomaly_clip.mp4. The rule channel stays near 1.0 for most frames, the "
          "Isolation Forest channel contributes a variable 0.2-0.6, the "
          "scene-relative channel is mostly zero with brief contributions near 0.13, "
          "and the fused score tracks the weighted combination between roughly 0.4 "
          "and 0.65. The scene channel is sparse because calibration was not ready "
          "at the start and the synthetic clip has a weak dominant flow."),
    ("figure", {"file": "fig28_trajectories.png", "width": 3.15,
                "caption": "Fig. 28. Recorded trajectories for the stored live "
                           "session, plotted in image coordinates with the origin at "
                           "the top left."}),
    ("figure", {"file": "fig29_channel_comparison.png", "width": 3.15,
                "caption": "Fig. 29. Mean rule, Isolation Forest, scene-relative "
                           "and fused scores over the frames of anomaly_clip.mp4."}),
    ("p", "Fig. 30 summarises elevated events per track for anomaly_clip.mp4. Track "
          "0 produced 405 events (393 Suspicious, 12 Irregular), track 1 produced "
          "406 events (all Suspicious), track 2 produced 46 events (45 Suspicious, 1 "
          "Irregular) and track 3 produced 174 events (149 Suspicious, 25 Irregular). "
          "The concentration on track 1 and track 0 reflects how those synthetic "
          "objects move; it is not a statement about real pedestrian behaviour. "
          "For interpretation, the total is consistent with the 1,031 elevated rows "
          "in the session."),
    ("figure", {"file": "fig30_track_events.png", "width": 3.15,
                "caption": "Fig. 30. Stored elevated events per track for "
                           "anomaly_clip.mp4, split into Suspicious and Irregular."}),
    ("p", "The overall result is modest but clear. Throughput is adequate for "
          "near-real-time CPU processing on the measured host at about 12.5 YOLO "
          "inference FPS, and the classical synthetic route reaches 22.6-26.0 "
          "processed FPS. The system maintains tracks, learns a scene baseline, "
          "produces three channel scores, explains them and persists the result. "
          "The measurements do not show that the detector or anomaly logic "
          "generalises to real CCTV. Claims of superiority over the methods in "
          "Table I would require a common labelled dataset, the same frame "
          "preprocessing and a fair protocol; none of these exists yet. Table VII "
          "gives a qualitative comparison of evaluation aspects."),
    ("table", {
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
]
