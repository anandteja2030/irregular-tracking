"""Section V - Conclusion, future work and references."""

BLOCKS = [
    ("h1", "V. CONCLUSION AND FUTURE WORK"),
    ("p", "This paper described NEURAL COMMAND, an integrated surveillance "
          "video-analysis system for irregular object tracking and scene-aware "
          "anomaly review. The implementation processes recorded video, uploaded "
          "video and supported live streams. It detects objects with pretrained "
          "YOLOv4-tiny COCO weights through OpenCV DNN, with HSV colour and contour "
          "detection for synthetic and fallback use and KNN foreground candidates on "
          "live paths. A constant-velocity Kalman filter and Hungarian assignment "
          "maintain object identities with a 12-bin HSV appearance descriptor for "
          "short-gap recovery. Movement features describe speed, direction, "
          "acceleration, heading change and trajectory shape. Online calibration "
          "learns scene speed percentiles and an eight-octant direction "
          "distribution. Interpretable rules, an online Isolation Forest and "
          "scene-relative scoring are combined into one bounded anomaly score with "
          "Normal, Suspicious and Irregular bands. Results, evidence, zone events and "
          "review states are persisted in SQLite and presented through a FastAPI "
          "service and a React console."),
    ("p", "The system is original in its combination and engineering rather than in "
          "individual mathematical components. It reuses established algorithms, "
          "states their limits, and adds scene-relative calibration, transparent "
          "multi-channel fusion and an evidence workflow that are directly tied to "
          "the implementation. Measured on a two-core CPU environment, the "
          "pretrained detector reached 12.47 inference frames per second at 512 "
          "input on 1280x720 frames, and the synthetic colour/contour clips were "
          "processed at 26.02 and 22.58 frames per second. Software verification "
          "passed 477 backend tests, 212 frontend tests, TypeScript type checking, "
          "the production build and the local deployment and restart checks. These "
          "numbers describe throughput and software correctness. They are not "
          "accuracy results."),
    ("p", "The main limitation is empirical. Real-world detection, tracking and "
          "anomaly accuracy has not yet been measured because a labelled CCTV "
          "ground-truth dataset is not currently available. The project includes an "
          "annotation guide, a dataset manifest schema and an evaluation layer for "
          "detection, tracking and anomaly metrics, but the framework is ready "
          "rather than validated. The anomaly outputs are review signals, not proof "
          "of criminal activity or human intent. The system performs no face "
          "recognition, weapon detection or role-based authorization."),

    ("h2", "Future Work"),
    ("p", "The next step is evaluation rather than more features. Work should "
          "proceed in the following order:"),
    ("bull", [
        "Collect lawfully obtained, labelled real CCTV clips with a documented "
        "annotation protocol and report detection, tracking and anomaly metrics "
        "separately on an independent test split.",
        "Benchmark detection and tracking accuracy with precision, recall, F1, mAP, "
        "IDF1 and HOTA, and report the exact hardware, input size and thresholds.",
        "Replace the handcrafted HSV appearance descriptor with a learned "
        "re-identification embedding and evaluate identity switches under occlusion.",
        "Improve small-object detection through a larger or CCTV-adapted detector "
        "and measure the accuracy and latency trade-off honestly.",
        "Make colour and illumination handling adaptive, or move synthetic/fallback "
        "detection to a learned model that is evaluated on real footage.",
        "Extend scene calibration to camera-level reuse, homography or metric "
        "calibration, and test how quickly a baseline transfers between views.",
        "Evaluate temporal deep anomaly models such as autoencoders, future-frame "
        "prediction and scene-conditioned prediction under the same labelled "
        "protocol used for this baseline.",
        "Measure GPU and edge hardware acceleration, multi-camera scaling, larger "
        "storage backends and longer-duration deployment with retention and backup "
        "policies.",
        "Conduct user studies with operators to test whether the evidence and review "
        "workflow improves review time and trust without increasing false alarms.",
    ]),
    ("p", "These are future possibilities, not implemented features. Until the "
          "labelled evaluation is complete, NEURAL COMMAND should be presented as a "
          "working, explainable surveillance analytics baseline with measured "
          "processing performance and unmeasured real-world accuracy."),

    ("h1", "REFERENCES"),
    ("refs", [
        "[1] C. Stauffer and W. E. L. Grimson, \"Adaptive background mixture models "
        "for real-time tracking,\" in Proc. IEEE Conf. Computer Vision and Pattern "
        "Recognition (CVPR), vol. 2, 1999, pp. 246-252, doi: 10.1109/CVPR.1999.784637.",
        "[2] P. Viola and M. Jones, \"Rapid object detection using a boosted cascade "
        "of simple features,\" in Proc. IEEE Computer Society Conf. Computer Vision "
        "and Pattern Recognition (CVPR), vol. 1, 2001, pp. 511-518, doi: "
        "10.1109/CVPR.2001.990517.",
        "[3] J. Redmon, S. Divvala, R. Girshick, and A. Farhadi, \"You only look "
        "once: Unified, real-time object detection,\" in Proc. IEEE Conf. Computer "
        "Vision and Pattern Recognition (CVPR), 2016, pp. 779-788, doi: "
        "10.1109/CVPR.2016.91.",
        "[4] J. Redmon and A. Farhadi, \"YOLO9000: Better, faster, stronger,\" in "
        "Proc. IEEE Conf. Computer Vision and Pattern Recognition (CVPR), 2017, "
        "pp. 7263-7271, doi: 10.1109/CVPR.2017.690.",
        "[5] A. Bochkovskiy, C.-Y. Wang, and H.-Y. M. Liao, \"YOLOv4: Optimal speed "
        "and accuracy of object detection,\" arXiv:2004.10934, 2020, doi: "
        "10.48550/arXiv.2004.10934.",
        "[6] T.-Y. Lin, M. Maire, S. Belongie, J. Hays, P. Perona, D. Ramanan, "
        "P. Dollar, and C. L. Zitnick, \"Microsoft COCO: Common objects in "
        "context,\" in Computer Vision - ECCV 2014, LNCS 8693, 2014, pp. 740-755, "
        "doi: 10.1007/978-3-319-10602-1_48.",
        "[7] A. Bewley, Z. Ge, L. Ott, F. Ramos, and B. Upcroft, \"Simple online and "
        "realtime tracking,\" in Proc. IEEE Int. Conf. Image Processing (ICIP), "
        "2016, pp. 3464-3468, doi: 10.1109/ICIP.2016.7533003.",
        "[8] N. Wojke, A. Bewley, and D. Paulus, \"Simple online and realtime "
        "tracking with a deep association metric,\" in Proc. IEEE Int. Conf. Image "
        "Processing (ICIP), 2017, pp. 3645-3649, doi: 10.1109/ICIP.2017.8296962.",
        "[9] Y. Zhang, P. Sun, Y. Jiang, D. Yu, F. Weng, Z. Yuan, P. Luo, W. Liu, "
        "and X. Wang, \"ByteTrack: Multi-object tracking by associating every "
        "detection box,\" in Computer Vision - ECCV 2022, LNCS 13682, 2022, "
        "pp. 1-21, doi: 10.1007/978-3-031-20047-2_1.",
        "[10] R. E. Kalman, \"A new approach to linear filtering and prediction "
        "problems,\" Journal of Basic Engineering, vol. 82, no. 1, pp. 35-45, 1960, "
        "doi: 10.1115/1.3662552.",
        "[11] H. W. Kuhn, \"The Hungarian method for the assignment problem,\" Naval "
        "Research Logistics Quarterly, vol. 2, nos. 1-2, pp. 83-97, 1955, doi: "
        "10.1002/nav.3800020109.",
        "[12] F. T. Liu, K. M. Ting, and Z.-H. Zhou, \"Isolation forest,\" in Proc. "
        "2008 Eighth IEEE Int. Conf. Data Mining (ICDM), 2008, pp. 413-422, doi: "
        "10.1109/ICDM.2008.17.",
        "[13] M. Hasan, J. Choi, J. Neumann, A. K. Roy-Chowdhury, and L. S. Davis, "
        "\"Learning temporal regularity in video sequences,\" in Proc. IEEE Conf. "
        "Computer Vision and Pattern Recognition (CVPR), 2016, pp. 733-742, doi: "
        "10.1109/CVPR.2016.86.",
        "[14] W. Liu, W. Luo, D. Lian, and S. Gao, \"Future frame prediction for "
        "anomaly detection - A new baseline,\" in Proc. IEEE/CVF Conf. Computer "
        "Vision and Pattern Recognition (CVPR), 2018, pp. 6536-6545, doi: "
        "10.1109/CVPR.2018.00684.",
        "[15] W. Sultani, C. Chen, and M. Shah, \"Real-world anomaly detection in "
        "surveillance videos,\" in Proc. IEEE/CVF Conf. Computer Vision and Pattern "
        "Recognition (CVPR), 2018, pp. 6479-6488, doi: 10.1109/CVPR.2018.00678.",
        "[16] J. Luiten, A. Osep, P. Dendorfer, P. Torr, A. Geiger, L. Leal-Taixe, "
        "and B. Leibe, \"HOTA: A higher order metric for evaluating multi-object "
        "tracking,\" International Journal of Computer Vision, vol. 129, no. 2, "
        "pp. 548-578, 2021, doi: 10.1007/s11263-020-01375-2.",
        "[17] E. Ristani, F. Solera, R. Zou, R. Cucchiara, and C. Tomasi, "
        "\"Performance measures and a data set for multi-target, multi-camera "
        "tracking,\" in Computer Vision - ECCV 2016 Workshops, LNCS 9914, 2016, "
        "pp. 17-35, doi: 10.1007/978-3-319-48881-3_2.",
        "[18] A. Adadi and M. Berrada, \"Peeking inside the black-box: A survey on "
        "explainable artificial intelligence (XAI),\" IEEE Access, vol. 6, "
        "pp. 52138-52160, 2018, doi: 10.1109/ACCESS.2018.2870052.",
        "[19] F. Pedregosa et al., \"Scikit-learn: Machine learning in Python,\" "
        "Journal of Machine Learning Research, vol. 12, no. 85, pp. 2825-2830, 2011.",
        "[20] G. Bradski, \"The OpenCV library,\" Dr. Dobb's Journal of Software "
        "Tools, vol. 25, no. 11, pp. 120-125, Nov. 2000.",
        "[21] S. Sun and X. Gong, \"Hierarchical semantic contrast for scene-aware "
        "video anomaly detection,\" in Proc. IEEE/CVF Conf. Computer Vision and "
        "Pattern Recognition (CVPR), 2023, pp. 22846-22856, doi: "
        "10.1109/CVPR52729.2023.02188.",
        "[22] Q. Sun and Y. Yang, \"Unsupervised video anomaly detection based on "
        "multi-timescale trajectory prediction,\" Computer Vision and Image "
        "Understanding, vol. 227, Art. no. 103615, 2023, doi: "
        "10.1016/j.cviu.2022.103615.",
        "[23] C. Cao, H. Zhang, Y. Lu, P. Wang, and Y. Zhang, \"Scene-dependent "
        "prediction in latent space for video anomaly detection and anticipation,\" "
        "IEEE Transactions on Pattern Analysis and Machine Intelligence, vol. 47, "
        "no. 1, pp. 224-239, Jan. 2025, doi: 10.1109/TPAMI.2024.3461718.",
    ]),
]
