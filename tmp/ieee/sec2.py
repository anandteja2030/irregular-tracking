"""Section II - Literature survey and Table I."""

BLOCKS = [
    ("h1", "II. LITERATURE SURVEY"),

    ("h2", "A. Traditional Surveillance and Background Subtraction"),
    ("p", "Early automated surveillance relied on background modelling. Stauffer and "
          "Grimson [1] represented each pixel with a mixture of Gaussian distributions "
          "and updated the model online, which allowed a scene to tolerate small "
          "changes while detecting moving regions. Viola and Jones [2] showed that "
          "boosted cascades of simple features could detect faces in real time, which "
          "made classical detection practical on ordinary hardware. These methods are "
          "fast and interpretable, but background subtraction provides no class or "
          "identity, and handcrafted cascade features generalise poorly to new object "
          "categories. NEURAL COMMAND still uses a background-subtraction branch "
          "(OpenCV KNN) for live and RTSP motion candidates, but it treats those "
          "candidates as one input to a larger tracking and reasoning pipeline."),

    ("h2", "B. Deep Object Detection"),
    ("p", "Single-stage convolutional detectors changed detection practice. Redmon "
          "et al. [3] introduced YOLO, which predicts boxes and class scores in one "
          "network pass and runs at high speed. Redmon and Farhadi [4] added "
          "anchors, batch normalisation and multi-scale training in YOLO9000. "
          "Bochkovskiy et al. [5] released YOLOv4 and its lightweight variant "
          "YOLOv4-tiny, which reduces the backbone cost for CPU and edge use. COCO "
          "[6] is the large 80-class dataset on which the pretrained weights used "
          "here were trained. The present project does not train or fine-tune this "
          "model. It loads the published YOLOv4-tiny weights through OpenCV DNN, "
          "filters the output to a 12-class surveillance allow-list, and reports only "
          "that class information that the model actually provides. Real-CCTV "
          "detection accuracy is not claimed because no labelled CCTV test set is "
          "available."),

    ("h2", "C. Multi-Object Tracking"),
    ("p", "SORT [7] combined a Kalman filter with Hungarian assignment and became a "
          "standard real-time tracking baseline. DeepSORT [8] added a learned "
          "appearance descriptor to reduce identity switches after occlusion. "
          "ByteTrack [9] improved association by using low-confidence detections in a "
          "second matching stage instead of discarding them. NEURAL COMMAND follows "
          "these ideas at a smaller scale: a constant-velocity Kalman filter, "
          "Hungarian assignment through scipy, a two-stage confident/weak association "
          "rule, and a handcrafted 12-bin HSV appearance histogram instead of a deep "
          "embedding. The implementation includes a position gate, a duplicate-box "
          "guard and a short-gap re-identification rule. It is therefore a "
          "lightweight tracker in the SORT/ByteTrack family, not a reproduction of "
          "DeepSORT."),

    ("h2", "D. Statistical Anomaly Detection and Trajectory Analysis"),
    ("p", "Isolation Forest [12] isolates observations with random recursive splits "
          "and assigns an anomaly score from average path length, which makes it "
          "suitable for unsupervised tabular features. In this project it is fitted "
          "online during a run on three movement features (speed, heading change and "
          "acceleration), both globally and in a per-track rolling window. The "
          "model is small and CPU-friendly, but it can only judge what its input "
          "features describe, and its score is not a probability of crime or intent. "
          "Trajectory-based methods use paths and motion statistics to describe "
          "behaviour. Sun and Yang [22] use multi-timescale trajectory prediction for "
          "unsupervised video anomaly detection; that work trains a prediction "
          "network, while NEURAL COMMAND computes statistical trajectory summaries "
          "(straightness, revisit ratio, cumulative turn and stop time) and feeds "
          "them to transparent rules."),

    ("h2", "E. Deep Learning and Scene-Aware Video Anomaly Detection"),
    ("p", "Deep video anomaly detection learns a model of normal appearance or "
          "motion from training video. Hasan et al. [13] trained a convolutional "
          "autoencoder to reconstruct normal frames and flagged high reconstruction "
          "error. Liu et al. [14] predicted future frames and used prediction error "
          "as the anomaly signal. Sultani et al. [15] introduced a multiple-instance "
          "learning formulation for weakly labelled real-world surveillance video. "
          "Scene-aware work adds context: Sun and Gong [21] use hierarchical "
          "semantic contrast for scene-aware anomaly detection, and Cao et al. [23] "
          "learn scene-dependent prediction in a latent space. These methods report "
          "strong benchmark results but need training data, training time and "
          "substantially more computation than a CPU-only deployment usually has. "
          "NEURAL COMMAND does not implement any of these deep anomaly networks; it "
          "adopts the scene-conditioned idea in a statistical form through online "
          "calibration."),

    ("h2", "F. Explainability and Evaluation Metrics"),
    ("p", "Adadi and Berrada [18] review explainable artificial intelligence and "
          "stress that explanations are needed when decisions affect people. "
          "NEURAL COMMAND approaches explainability through model design rather than "
          "post-hoc attribution: every rule emits a named signal with a description, "
          "the Isolation Forest names the feature that deviates most, and the scene "
          "channel reports the ratio or angular deviation that caused its score. On "
          "the evaluation side, standard multi-object tracking metrics include the "
          "CLEAR measures, IDF1 [17] and HOTA [16]. The project implements an "
          "evaluation layer for detection precision, recall and F1, anomaly "
          "confusion metrics, ROC analysis, mAP, IDF1, HOTA, identity switches and "
          "fragmentation. The presence of that layer is not evidence that accuracy "
          "has been measured; it has not, because no labelled CCTV ground truth is "
          "supplied."),

    ("h2", "G. Comparative Summary"),
    ("p", "Table I compares fourteen representative approaches from the reviewed "
          "literature. The comparison is qualitative because the studies use "
          "different datasets, annotations, hardware and evaluation protocols. "
          "Numeric accuracy values from those papers are not reproduced here, and "
          "no direct numerical comparison with NEURAL COMMAND is possible until a "
          "common labelled benchmark is evaluated; Table VII makes that comparison "
          "explicit."),
    ("table", {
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

    ("h2", "H. Research Gap"),
    ("p", "The reviewed work shows a trade-off. Classical methods are transparent "
          "and cheap but weak at semantics and contextual judgement. Deep methods "
          "learn rich patterns but need training data, labeled or normal-only, and "
          "compute that small surveillance deployments may not have. Tracking "
          "research provides robust association ideas, yet many anomaly papers "
          "evaluate only frame-level labels and do not deliver a review workflow. "
          "The gap addressed here is an integrated pipeline that uses existing "
          "pretrained detection, learns scene statistics online, combines "
          "complementary transparent signals, and exposes evidence through a usable "
          "analytics console, while stating clearly that real-world accuracy remains "
          "unverified. The system is not presented as a superior anomaly detector; it "
          "is a reproducible engineering baseline for further evaluation."),
]
