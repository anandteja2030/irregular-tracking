"""Section IV (part C) - real application screenshots and walkthrough."""

BLOCKS = [
    ("h2", "H. Interface and Evidence Walkthrough"),
    ("p", "The following figures are authentic captures of the NEURAL COMMAND "
          "console. They were not generated or edited for this paper. Each capture "
          "comes from the repository's own QA and review artifacts, and the exact "
          "source path and dimensions are listed in the screenshot inventory file "
          "of the research evidence folder. The "
          "screens show the anomaly_clip.mp4 demonstration run and related QA "
          "sessions; they are interface evidence, not accuracy evidence."),
    ("figure", {"file": "fig11_dashboard.png", "width": 3.25,
                "caption": "Fig. 11. Command Overview dashboard for anomaly_clip.mp4: "
                           "4 tracked objects, 1,060 observations, 1,031 elevated rows "
                           "and the Normal/Suspicious/Irregular summary."}),
    ("p", "Fig. 11 shows the Command Overview. It identifies the source "
          "(samples/anomaly_clip.mp4, 1280x720 at 30 fps), the processed frame "
          "count (420), the object count (4), the observation count (1,060) and the "
          "level mix (29 Normal, 993 Suspicious, 38 Irregular). The page also shows "
          "runtime readiness and operational counters. This is the main entry point "
          "for a reviewer who wants to know what a session contains before opening "
          "individual tracks."),
    ("figure", {"file": "fig12_video_studio.png", "width": 3.15,
                "caption": "Fig. 12. Video Studio after an uploaded-video analysis, "
                           "showing source selection, job state and the handoff to "
                           "session results."}),
    ("p", "Fig. 12 shows Video Studio, where a user selects a sample or uploads a "
          "video. The page validates the file, starts a bounded background job, "
          "reports progress and opens the completed session. The sample route and "
          "the upload route share the same validation and persistence layer, which "
          "is why the dashboard, track explorer and anomaly views work identically "
          "for both."),
    ("figure", {"file": "fig13_annotated_frame.png", "width": 3.05,
                "caption": "Fig. 13. Annotated frame 414 of anomaly_clip.mp4: "
                           "bounding boxes, track identifiers, speeds, tracks, "
                           "classification labels and calibration badge."}),
    ("p", "Fig. 13 demonstrates the annotated output. Boxes are drawn around the "
          "detected colour shapes, with track identifiers, speed in pixels per "
          "second, short trail lines and a level label. A calibration badge shows "
          "whether the scene baseline was ready at that frame. This overlay is "
          "produced by the pipeline; it is not a separately edited illustration."),
    ("figure", {"file": "fig14_tracking_movement.png", "width": 3.3,
                "caption": "Fig. 14. Track Explorer movement view with trajectory, "
                           "speed and heading over time, telemetry and frame evidence."}),
    ("figure", {"file": "fig15_anomaly_center.png", "width": 3.25,
                "caption": "Fig. 15. Anomaly Center for anomaly_clip.mp4: summary "
                           "counters, mean and peak fused score, level playbook and "
                           "objects behind the events."}),
    ("p", "Figs. 14 and 15 show tracking and anomaly review. The Track Explorer "
          "presents the trajectory, movement plots and telemetry of one identity; "
          "the Anomaly Center summarises the run with observations, elevated "
          "events, affected objects, mean fused score 0.56 and peak fused score "
          "0.86. Its level playbook states the exact thresholds used by the code. "
          "The figures show how an analyst moves from a session summary to one "
          "object and then to the frames that caused its score."),
    ("figure", {"file": "fig16_scene_intelligence.png", "width": 3.25,
                "caption": "Fig. 16. Scene Intelligence page showing the selected "
                           "run, scene-relative deviation and elevated event list."}),
    ("figure", {"file": "fig17_track_explorer.png", "width": 3.25,
                "caption": "Fig. 17. Track Explorer with an Irregular track selected, "
                           "showing identity, speed, evidence and related objects."}),
    ("p", "Fig. 16 shows the Scene Intelligence surface, which connects the learned "
          "scene baseline with the objects and elevated events that deviate from "
          "it. Fig. 17 shows a selected Irregular track with its identity, speed, "
          "evidence and related objects. Together they illustrate the intended "
          "review loop: inspect the scene baseline, select an object, then read the "
          "evidence that caused its level."),
    ("figure", {"file": "fig18_event_evidence.png", "width": 2.25,
                "caption": "Fig. 18. Anomaly event evidence card: fused score 0.91, "
                           "Irregular classification, track T14 and channel explanation."}),
    ("p", "Fig. 18 is an evidence card for an Irregular event. It shows the fused "
          "score 0.91, the classification, the track and the contributing channel "
          "values. The card uses the same stored evidence record that the API "
          "returns, so the explanation shown to the reviewer is the explanation "
          "written by the pipeline."),
    ("figure", {"file": "fig19_evaluation.png", "width": 2.35,
                "caption": "Fig. 19. Evaluation and Reports interface in its "
                           "no-dataset state; real-world accuracy is not claimed."}),
    ("p", "Fig. 19 shows Evaluation and Reports without a labelled dataset. The "
          "interface exposes the evaluation workflow but does not display invented "
          "metrics. This is the correct behaviour until real ground truth is "
          "supplied: the project treats accuracy as NOT YET MEASURED."),
    ("figure", {"file": "fig20_overview_alerts.png", "width": 3.25,
                "caption": "Fig. 20. Operational overview showing tracked objects, "
                           "unusual tracks, alerts and the current engine state."}),
    ("p", "Fig. 20 shows the operational overview with alert counters and current "
          "engine state. These counters are analytical aids for the operator. They "
          "summarise stored records and do not imply that an alert is proof of "
          "misconduct. A reviewer can open the alert, read its evidence, and record "
          "a review decision."),
    ("p", "The screenshot collection shows that the analytical claims in Section "
          "III are reachable from the user interface. It does not measure model "
          "quality. A visual check of the console is not a substitute for labelled "
          "accuracy evaluation, and the two forms of evidence should remain "
          "separate."),
]
