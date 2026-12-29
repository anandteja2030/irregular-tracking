"""Title, authors, abstract and keywords for the NEURAL COMMAND IEEE paper."""

TITLE = ("Intelligent Irregular Object Tracking and Scene-Aware Anomaly "
         "Detection Using Computer Vision")

AUTHORS = [
    {
        "name": "Dr. Divvela Srinivasa Rao",
        "role": "Associate Professor",
        "dept": "Dept. of Artificial Intelligence & Data Science",
        "org": "Lakireddy Bali Reddy College of Engineering",
        "place": "Mylavaram, Krishna District - 521230, A.P., India",
        "email": "srinivassowjanya2012@gmail.com",
        "extra": "Phone: 9492704500 | ORCID: 0000-0002-0717-4535",
    },
    {
        "name": "Dasari Anand Teja",
        "dept": "Dept. of Artificial Intelligence & Data Science",
        "org": "Lakireddy Bali Reddy College of Engineering (A)",
        "place": "Mylavaram, A.P., India",
        "email": "anandtejadasari52@gmail.com",
    },
    {
        "name": "Gudivada Mounika",
        "dept": "Dept. of Artificial Intelligence & Data Science",
        "org": "Lakireddy Bali Reddy College of Engineering (A)",
        "place": "Mylavaram, A.P., India",
        "email": "mounicagudivada@gmail.com",
    },
    {
        "name": "Vallabhapurapu Akshay Pavan",
        "dept": "Dept. of Artificial Intelligence & Data Science",
        "org": "Lakireddy Bali Reddy College of Engineering (A)",
        "place": "Mylavaram, A.P., India",
        "email": "akshayvallabhapurapu29@gmail.com",
    },
]

ABSTRACT = (
    "Surveillance cameras record long video streams, yet operators still watch them "
    "in real time and often react after an event. Fixed speed thresholds do not "
    "transfer between scenes because perspective, camera position and normal traffic "
    "flow differ. This paper presents NEURAL COMMAND, an integrated CPU-oriented "
    "video-analysis system that detects visible objects, keeps identities across "
    "frames, learns the normal movement of each scene online, and produces reviewable "
    "anomaly evidence. Detection combines pretrained YOLOv4-tiny (COCO) through "
    "OpenCV DNN, HSV colour and contour analysis, and KNN background subtraction. A "
    "constant-velocity Kalman filter and Hungarian assignment track objects, with a "
    "12-bin HSV histogram for appearance recovery. Movement features feed an online "
    "calibrator that estimates speed percentiles and an eight-octant direction "
    "histogram. Three channels (interpretable rules, Isolation Forest and "
    "scene-relative scoring) are fused as S_fused = 0.45 S_rule + 0.35 S_ML + 0.20 "
    "S_scene into Normal, Suspicious and Irregular bands. Evidence, trajectories and "
    "zone events persist in SQLite and reach a FastAPI and React console. On a "
    "two-core CPU environment, YOLOv4-tiny reached 12.47 inference FPS at 512 input "
    "on 1280x720 frames, and the synthetic colour/contour clips were processed at "
    "26.02 and 22.58 FPS. Software verification passed 477 backend and 212 frontend "
    "tests. Real-world accuracy has not yet been measured because a labelled CCTV "
    "ground-truth dataset is not currently available."
)

KEYWORDS = ("Computer vision, intelligent video surveillance, multi-object tracking, "
            "scene-aware anomaly detection, Isolation Forest, Kalman filter, "
            "Hungarian algorithm, explainable analytics")
