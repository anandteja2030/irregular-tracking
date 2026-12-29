# Figure descriptions

Paper figure numbers follow document order. Figures 1-10 (architecture
and flowcharts) and Figures 11-20 (analytical plots) are generated as
vector PDF and SVG files plus 600 dpi PNG files by
`tmp/ieee/build_diagrams.py` and `tmp/ieee/build_figures.py`.
Figures 21-30 are authentic PNG captures copied from the repository.
See `screenshot_inventory.json`.

## Fig. 1. `fig01_system_architecture.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: implemented module flow and code parameters)
- Caption: Fig. 1. Complete NEURAL COMMAND system architecture, from video inputs through the three detection routes, tracking, calibration, three anomaly channels and weighted fusion to persistence and the analytics console.

## Fig. 2. `fig02_acquisition_preprocessing.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: implemented module flow and code parameters)
- Caption: Fig. 2. Video acquisition and shared preprocessing workflow, including the frame-validity check.

## Fig. 3. `fig03_object_detection.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: implemented module flow and code parameters)
- Caption: Fig. 3. Object-detection route selection and candidate handling for synthetic samples, uploaded files and live sources.

## Fig. 4. `fig04_tracking.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: implemented module flow and code parameters)
- Caption: Fig. 4. Multi-object tracking workflow: Kalman prediction, two-stage association, Hungarian assignment, life cycle and appearance-assisted Re-ID.

## Fig. 5. `fig05_movement_features.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: implemented module flow and code parameters)
- Caption: Fig. 5. Movement-feature extraction at per-observation and trajectory level, and the downstream use of each feature set.

## Fig. 6. `fig06_scene_calibration.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: implemented module flow and code parameters)
- Caption: Fig. 6. Online scene-calibration workflow: sample accumulation, readiness check, movement statistics, directional flow estimation and versioned snapshot.

## Fig. 7. `fig07_anomaly_channels.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: implemented module flow and code parameters)
- Caption: Fig. 7. Multi-channel anomaly-detection workflow: three independent channel scores, weighted fusion, classification and evidence generation.

## Fig. 8. `fig08_fusion.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: implemented module flow and code parameters)
- Caption: Fig. 8. Weighted anomaly fusion: channel weights, classification bands and a worked score calculation.

## Fig. 9. `fig09_end_to_end.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: implemented module flow and code parameters)
- Caption: Fig. 9. Complete user-facing workflow from the dashboard and video selection to stored results and dashboard visualization.

## Fig. 10. `fig10_integration.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: implemented module flow and code parameters)
- Caption: Fig. 10. Integration of the React console, FastAPI backend, engine services and SQLite database, with cross-cutting security and operations.

## Fig. 11. `fig21_throughput.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: measured report or SQLite data)
- Caption: Fig. 11. Measured end-to-end processing throughput for the two synthetic colour/contour clips.

## Fig. 12. `fig22_yolo_performance.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: measured report or SQLite data)
- Caption: Fig. 12. Pretrained YOLOv4-tiny CPU inference: (a) FPS and (b) milliseconds per frame for four configurations.

## Fig. 13. `fig23_resources.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: measured report or SQLite data)
- Caption: Fig. 13. Measured resource use: (a) CPU as percent of one core and (b) peak resident memory for each workload.

## Fig. 14. `fig24_score_distribution.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: measured report or SQLite data)
- Caption: Fig. 14. Distribution of fused anomaly scores stored for anomaly_clip.mp4, with the 0.40 and 0.75 decision boundaries.

## Fig. 15. `fig25_score_over_time.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: measured report or SQLite data)
- Caption: Fig. 15. Per-frame maximum and mean fused anomaly score for anomaly_clip.mp4 with decision boundaries.

## Fig. 16. `fig26_scene_speed.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: measured report or SQLite data)
- Caption: Fig. 16. Scene speed statistics from the stored live session: (a) observed speed distribution and (b) learned p10, p50 and p90 percentiles.

## Fig. 17. `fig27_direction_flow.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: measured report or SQLite data)
- Caption: Fig. 17. Eight-octant direction histogram learned by online scene calibration.

## Fig. 18. `fig28_trajectories.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: measured report or SQLite data)
- Caption: Fig. 18. Recorded trajectories for the stored live session, plotted in image coordinates with the origin at the top left.

## Fig. 19. `fig29_channel_comparison.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: measured report or SQLite data)
- Caption: Fig. 19. Mean rule, Isolation Forest, scene-relative and fused scores over the frames of anomaly_clip.mp4.

## Fig. 20. `fig30_track_events.png`

- Type / provenance: generated diagram/plot (vector PDF/SVG + 600 dpi PNG; source: measured report or SQLite data)
- Caption: Fig. 20. Stored elevated events per track for anomaly_clip.mp4, split into Suspicious and Irregular.

## Fig. 21. `fig11_dashboard.png`

- Type / provenance: authentic project screenshot (source: stage11-dashboard.png)
- Caption: Fig. 21. Command Overview dashboard for anomaly_clip.mp4: 4 tracked objects, 1,060 observations, 1,031 elevated rows and the Normal/Suspicious/Irregular summary.

## Fig. 22. `fig12_video_studio.png`

- Type / provenance: authentic project screenshot (source: artifacts/phase6/studio/review/05_complete.png)
- Caption: Fig. 22. Video Studio after an uploaded-video analysis, showing source selection, job state and the handoff to session results.

## Fig. 23. `fig13_annotated_frame.png`

- Type / provenance: authentic project screenshot (source: artifacts/frame414-annotated.png)
- Caption: Fig. 23. Annotated frame 414 of anomaly_clip.mp4: bounding boxes, track identifiers, speeds, tracks, classification labels and calibration badge.

## Fig. 24. `fig14_tracking_movement.png`

- Type / provenance: authentic project screenshot (source: artifacts/phase7/tracks/05_movement_and_frames.png)
- Caption: Fig. 24. Track Explorer movement view with trajectory, speed and heading over time, telemetry and frame evidence.

## Fig. 25. `fig15_anomaly_center.png`

- Type / provenance: authentic project screenshot (source: stage9-anomalies.png)
- Caption: Fig. 25. Anomaly Center for anomaly_clip.mp4: summary counters, mean and peak fused score, level playbook and objects behind the events.

## Fig. 26. `fig16_scene_intelligence.png`

- Type / provenance: authentic project screenshot (source: artifacts/page-scene.png)
- Caption: Fig. 26. Scene Intelligence page showing the selected run, scene-relative deviation and elevated event list.

## Fig. 27. `fig17_track_explorer.png`

- Type / provenance: authentic project screenshot (source: artifacts/page-tracks.png)
- Caption: Fig. 27. Track Explorer with an Irregular track selected, showing identity, speed, evidence and related objects.

## Fig. 28. `fig18_event_evidence.png`

- Type / provenance: authentic project screenshot (source: artifacts/review-frame-evidence.png)
- Caption: Fig. 28. Anomaly event evidence card: fused score 0.91, Irregular classification, track T14 and channel explanation.

## Fig. 29. `fig19_evaluation.png`

- Type / provenance: authentic project screenshot (source: stage12-evaluation.png)
- Caption: Fig. 29. Evaluation and Reports interface in its no-dataset state; real-world accuracy is not claimed.

## Fig. 30. `fig20_overview_alerts.png`

- Type / provenance: authentic project screenshot (source: stage9-dashboard.png)
- Caption: Fig. 30. Operational overview showing tracked objects, unusual tracks, alerts and the current engine state.
