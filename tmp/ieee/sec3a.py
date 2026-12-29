"""Section III (part A) - Proposed work: formulation, architecture, input, detection, tracking."""

BLOCKS = [
    ("h1", "III. PROPOSED WORK"),

    ("h2", "A. Problem Formulation"),
    ("p", "Let a video source provide frames F_t for t = 1, ..., n at frame rate f. "
          "Each frame is an image of width W and height H. A detector produces a set "
          "of detections D_t = {d_1, ..., d_m}, where each detection d_j has a "
          "bounding box (x, y, w, h), a centroid c = (x + w/2, y + h/2), an optional "
          "class label and confidence. Tracking assigns each detection to an "
          "identity k, so that the trajectory of object k is the ordered sequence "
          "T_k = {(t_i, c_i)}. For each confirmed trajectory, the system computes a "
          "movement feature vector at frame t:"),
    ("eq", ("m_t = [ v_t, theta_t, a_t, delta_t, w_t, h_t ]",
            r"m_t = [v_t,\ \theta_t,\ a_t,\ \Delta_t,\ w_t,\ h_t]")),
    ("p", "where v_t is speed in pixels per second, theta_t is the bearing in "
          "degrees, a_t is acceleration in pixels per second squared, delta_t is the "
          "absolute heading change and (w_t, h_t) is the box size. The scene context "
          "is a baseline B learned online from the run, containing percentiles of "
          "speed, an eight-octant direction histogram and dominant directions. Three "
          "scoring functions map the movement and baseline to bounded values: "
          "S_rule(m_t, B), S_ML(m_t) and S_scene(m_t, B), each in [0, 1]. The final "
          "decision is:"),
    ("eq", ("S_fused = 0.45 S_rule + 0.35 S_ML + 0.20 S_scene",
            r"S_{\mathrm{fused}} = 0.45\,S_{\mathrm{rule}} + 0.35\,S_{\mathrm{ML}} + 0.20\,S_{\mathrm{scene}}")),
    ("p", "The class label is Normal when S_fused < 0.40, Suspicious when "
          "0.40 <= S_fused < 0.75, and Irregular when S_fused >= 0.75. The output of "
          "the system is the tuple (level, fused score, channel scores, rule signals, "
          "explanation, track identity, frame index). The objective is to produce this "
          "tuple for every observation with predictable latency, and to persist it "
          "with the source session. S_fused is an anomaly score, not a calibrated "
          "probability that an act is criminal."),

    ("h2", "B. Overall System Architecture"),
    ("p", "Fig. 1 shows the implemented architecture. A source adapter provides "
          "frames either from a bundled sample, an uploaded video job, a browser "
          "webcam session or an RTSP capture. Every frame passes through the same "
          "preprocessing and detection interface. A detection router chooses the "
          "appropriate detector, the track manager associates detections across "
          "frames, and the feature extractor produces per-observation and "
          "per-trajectory descriptors. The calibrator observes the run and builds "
          "the scene baseline. The rule engine, Isolation Forest and scene-relative "
          "scorer evaluate each confirmed object, and the fusion component combines "
          "the three scores. Zone logic adds entry, exit, dwell and repeat events. "
          "Evidence is persisted in SQLite, served by FastAPI and displayed in the "
          "React console. The pipeline scores the current frame before it updates "
          "calibration with that frame, which prevents the current observation from "
          "defining its own baseline."),
    ("figure", {"file": "fig01_system_architecture.png", "width": 7.0, "full": True,
                "caption": "Fig. 1. Complete NEURAL COMMAND system architecture, "
                           "from video inputs through the three detection routes, "
                           "tracking, calibration, three anomaly channels and "
                           "weighted fusion to persistence and the analytics console."}),

    ("h2", "C. Video Acquisition and Preprocessing"),
    ("p", "Recorded video enters through a job API. Uploads are validated by file "
          "extension, MIME type, magic bytes, container match and a real decode "
          "check before a job is accepted. Bundled files under samples/ are marked "
          "as synthetic demonstration inputs. A non-synthetic file is probed on its "
          "first 12 frames with YOLO; if any allow-listed object is found, the run "
          "uses YOLO, otherwise it falls back to the colour/contour engine. Browser "
          "webcam frames are captured with getUserMedia over HTTPS or localhost and "
          "posted to the live API. RTSP capture is a separate path that reads frames "
          "with OpenCV and adds moving-foreground candidates. The demo videos are "
          "generated synthetic clips and are not a CCTV benchmark."),
    ("p", "Preprocessing is shared. OpenCV decodes each frame as uint8 BGR, a "
          "Gaussian blur with kernel 5 reduces sensor noise, and HSV and grayscale "
          "representations are produced. For colour segmentation, morphological "
          "opening with a 3 x 3 kernel removes thin noise and small blobs below "
          "150 px are dropped. Detection-specific preparation then applies a "
          "512 x 512 blob for YOLO, an HSV threshold mask for colour detection or "
          "a KNN foreground mask for live motion. Preprocessing reduces spurious "
          "candidates and gives every detector a consistent input (Fig. 2)."),
    ("figure", {"file": "fig02_acquisition_preprocessing.png", "width": 3.15,
                "caption": "Fig. 2. Video acquisition and shared preprocessing "
                           "workflow, including the frame-validity check."}),

    ("h2", "D. Object Detection"),
    ("h3", "1) Pretrained YOLOv4-tiny"),
    ("p", "The real-footage detector loads models/yolov4-tiny.weights, "
          "models/yolov4-tiny.cfg and models/coco.names with "
          "OpenCV [20] cv2.dnn.readNetFromDarknet and runs on CPU by default. The model was "
          "trained on COCO by its original authors; this project performs no "
          "training and no fine-tuning. Each frame is converted with blobFromImage "
          "at 512 x 512 input with RGB channel order and 1/255 scaling. The network "
          "output is filtered as follows. A detection is confident at score >= 0.25, "
          "kept as an uncertain observation with no class name when 0.15 <= score < "
          "0.25, and discarded below 0.15. Boxes smaller than 16 px per side or "
          "larger than 95 percent of the frame are rejected. Non-maximum suppression "
          "uses IoU threshold 0.45, at most 40 boxes are kept, and only the "
          "12-class surveillance allow-list is reported: person, backpack, handbag, "
          "suitcase, umbrella, chair, bench, car, truck, bus, motorbike and bicycle. "
          "A missing model file is non-fatal; the run falls back to colour/contour "
          "detection and readiness reports the model as unavailable."),
    ("h3", "2) HSV Colour and Contour Detection"),
    ("p", "Synthetic samples and fallback runs use HSV colour thresholding. Six "
          "colour ranges are configured in ColorDetectionConfig: red (with hue "
          "wrap-around near 0), orange, yellow, green, magenta and blue. "
          "cv2.inRange produces a binary mask per range, the red range is built as "
          "the union of two intervals, and contours are extracted from each cleaned "
          "mask. Contours with area below 120 px or above 120000 px are rejected. "
          "Shape classification uses cv2.approxPolyDP with epsilon equal to 0.02 "
          "times the contour perimeter, a circularity test 4 pi A / P^2 >= 0.80 for "
          "circles, three vertices for triangles, four vertices for squares or "
          "rectangles by aspect ratio, and a polygon label otherwise. This route "
          "reports colour and shape only, with no semantic class. It exists for "
          "synthetic demonstration and as a fallback when YOLO finds no allowed "
          "object."),
    ("h3", "3) KNN Motion Detection"),
    ("p", "Live webcam and RTSP sessions add cv2.createBackgroundSubtractorKNN "
          "moving-foreground masks. Connected regions become candidate boxes that "
          "are merged with detector boxes, with duplicate suppression at IoU 0.35. "
          "KNN is used only on these live paths; file jobs use YOLO or colour/contour "
          "depending on the probe result. The three routes are not identical "
          "detectors, and every reported result identifies which route produced it "
          "(Fig. 3)."),
    ("figure", {"file": "fig03_object_detection.png", "width": 3.15,
                "caption": "Fig. 3. Object-detection route selection and candidate "
                           "handling for synthetic samples, uploaded files and live sources."}),

    ("h2", "E. Multi-Object Tracking"),
    ("p", "Tracking associates detections over time and maintains one identity per "
          "object. The tracker has four parts: a Kalman prediction, a cost matrix, "
          "Hungarian assignment and a track life cycle. Each new track receives a "
          "6-dimensional constant-velocity state:"),
    ("eq", ("X = [cx, cy, w, h, vx, vy]^T",
            r"\mathbf{X} = [c_x,\ c_y,\ w,\ h,\ v_x,\ v_y]^{\mathsf{T}}")),
    ("p", "The transition matrix adds velocity to position with dt = 1 frame and "
          "leaves size and velocity states in place. Prediction and update follow "
          "the standard linear Kalman equations:"),
    ("eq", ("X_pred = F X,  P_pred = F P F^T + Q",
            r"\mathbf{X}^{-} = \mathbf{F}\mathbf{X},\quad \mathbf{P}^{-} = \mathbf{F}\mathbf{P}\mathbf{F}^{\mathsf{T}} + \mathbf{Q}")),
    ("eq", ("K = P_pred H^T (H P_pred H^T + R)^-1;  X = X_pred + K (Z - H X_pred)",
            r"\mathbf{K} = \mathbf{P}^{-}\mathbf{H}^{\mathsf{T}}(\mathbf{H}\mathbf{P}^{-}\mathbf{H}^{\mathsf{T}} + \mathbf{R})^{-1}")),
    ("p", "The measurement is Z = [cx, cy, w, h], H selects the four measured "
          "states, R is 12 times the identity and the process noise Q is diagonal "
          "0.1 with velocity variance 2.0. The initial covariance is 20 times the "
          "identity. The filter smooths box jitter and predicts a plausible position "
          "when a detection is missed. It follows Kalman's linear formulation [10]."),
    ("p", "Association is solved per frame. For every live track i and detection j "
          "the cost is:"),
    ("eq", ("C_ij = d(c_i, c_j) - 20 IoU(i, j) + 25 d_hist(h_i, h_j)",
            r"C_{ij} = d(c_i,c_j) - 20\,\mathrm{IoU}(i,j) + 25\,d_{\mathrm{hist}}(h_i,h_j)")),
    ("p", "where d is the centroid distance in pixels, IoU rewards box overlap and "
          "d_hist is half the L1 distance between normalised 12-bin HSV histograms "
          "of the box interior (8 hue bins and 4 saturation bins). "
          "Hungarian assignment [11] through scipy.optimize.linear_sum_assignment "
          "finds the minimum-cost one-to-one assignment. Matching uses two stages: confident detections (confidence "
          ">= 0.45, or no score for colour/motion candidates) are associated first "
          "with a 120 px gate; remaining tracks are then matched to weak detections "
          "(confidence >= 0.15) with a gate of max(20, 0.75 x 120) = 90 px. A pair "
          "beyond the gate is rejected even if the solver selected it."),
    ("p", "The life cycle is explicit. A new track starts with one hit; a matched "
          "frame increments hits and resets misses; an unmatched frame increments "
          "misses. A track is confirmed after 3 consecutive hits in file runs or 2 "
          "in live runs, and is archived after more than 12 missed frames while its "
          "predicted box continues to coast. The class label is the majority vote of "
          "matched detections, and confidence decays slowly so one poor frame does "
          "not rename a track. A duplicate-box guard prevents an overlapping "
          "unmatched detection from starting a second identity at IoU > 0.35. "
          "Trajectories store at most 400 positions. When a confirmed track is lost, "
          "a short-gap re-identification step may recover it: the dead track and the "
          "new detection must both have an appearance descriptor, the gap must be at "
          "most 45 frames, the centroid distance must be at most 240 px, the "
          "histogram distance at most 0.35, and the class names must be compatible "
          "when both are known. The candidate with the smallest similarity plus "
          "normalised distance is recovered (Fig. 4)."),
    ("figure", {"file": "fig04_tracking.png", "width": 3.15,
                "caption": "Fig. 4. Multi-object tracking workflow: Kalman prediction, "
                           "two-stage association, Hungarian assignment, life cycle and "
                           "appearance-assisted Re-ID."}),
]
