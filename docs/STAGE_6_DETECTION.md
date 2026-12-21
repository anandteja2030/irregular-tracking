# Stage 6 — detection and classification

## Current detector

The deployment runs **YOLOv4-tiny (COCO)** through the OpenCV DNN backend
(`cv2.dnn.readNetFromDarknet`), on CPU, with NMS. The model files are
`models/yolov4-tiny.cfg`, `models/yolov4-tiny.weights` and
`models/coco.names`.

`GET /api/v1/system` and `GET /api/v1/config/detector` now report the model's
real class list read from `coco.names`: 80 classes, plus the tracker allow-list.
The console shows both in **System Settings → Detector classes**.

### Real supported classes

The model supports exactly the 80 COCO names. The classes this system tracks by
default are the surveillance allow-list:

`person, backpack, handbag, suitcase, car, truck, bus, motorbike, bicycle,
umbrella, chair, bench`

A defect was found and fixed while checking the map: the allow-list said
`motorcycle`, but this model's class is `motorbike`. The mismatch meant
motorcycles could never be detected. It affected `config/config.py` and the
college campus / parking profile. The list now uses the model's own name.

There is no weapon, suspicious-package, banknote or identity class. COCO has no
such class and no separate model was trained. The system therefore never emits
those labels; an object the detector cannot classify stays `unknown`.

## Are the evaluated objects supported?

Class support is a property of the class list; actual detection is not claimed
without measured footage.

| Object | In model | In allow-list | Detection performance |
| --- | --- | --- | --- |
| Person | yes | yes | not measured on labelled footage |
| Backpack | yes | yes | not measured |
| Handbag | yes | yes | not measured |
| Suitcase | yes | yes | not measured |
| Vehicle (car, truck, bus, motorbike, bicycle) | yes | yes | not measured |
| Other COCO classes | yes (80 total) | only umbrella, chair, bench | not measured |
| Small / partial / occluded objects | class exists | yes | not measured; no labelled set |
| Low-light scenes | class exists | yes | not measured; no labelled set |

The bundled sample is synthetic motion footage. It shows the pipeline works,
not detector accuracy.

## Uncertain detections

`DetectorConfig.uncertain_confidence` (0.15) sets the floor below the normal
`confidence` (0.25):

- score >= `confidence`: normal detection with its class and score;
- `uncertain_confidence` <= score < `confidence`: the box is preserved with
  `uncertain=True`, `class_name=None` and its real score;
- below the floor: discarded.

The pipeline stores `class_name = unknown`, `class_confidence` = the real score,
and `class_uncertain = true`. The tracker may use such a box only to continue an
existing identity, never to create one; the console shows `unknown` and the
confidence. No nearby label or guess is substituted.

## Alternatives: what was compared and what was not

| Option | Fit here | Decision |
| --- | --- | --- |
| Keep YOLOv4-tiny (OpenCV DNN, CPU) | Already installed; no new dependency | kept |
| Newer YOLO-family model (ONNX/TensorRT) | Needs new weights, runtime and a labelled evaluation set; none present offline | not added |
| Other pretrained detector (e.g. DETR/EfficientDet) | Larger CPU cost and new runtime; no validation data here | not added |
| ONNX deployment | Practical in principle, but only the current Darknet weights exist and cannot be converted/validated here | documented, not enabled |

The project therefore reports what it can prove: the class list and the
structural behaviour. It does not claim a better detector without a
side-by-side measurement on labelled footage.

## Detection coverage

`src/analysis/coverage.py` records, per session:

- frames expected, processed, skipped and missing;
- frames with detections;
- total detections and uncertain detections;
- tracking losses;
- processing failures and notes;
- first/last frame index and source timestamps;
- `coverage_complete` and a plain-language statement.

`coverage_complete` is true only when every expected frame in the processed
range was delivered and processed. A run with skipped frames reports the ratio
and says so; it never reports complete coverage.

Stored in schema version 7 table `detection_coverage`, exposed at
`GET /api/v1/sessions/{id}/coverage`, and included in the live status payload.

Measured on `samples/anomaly_clip.mp4`: 420 expected frames, 420 processed,
0 skipped, 1,051 detections, 0 uncertain, 1 tracking loss, 0 failures,
coverage complete. Those are coverage facts, not detection accuracy.

## Tests

`tests/test_stage6_detection.py` covers: the 80-name model list and the
allow-list names, the system endpoint's real class report, weak detections
preserved as uncertain with no class, the uncertain floor, and coverage that is
incomplete when frames are skipped.

## Limits

- No labelled real CCTV footage exists, so person/bag/vehicle detection rates,
  small/partial/occluded performance and low-light performance are **not
  measured** and are not claimed.
- YOLOv4-tiny is a small model; it is expected to miss small and distant
  objects, but this repository holds no measurement to quantify that.
- A class appearing in `coco.names` means the model can output it, not that it
  detects it reliably in every scene.
