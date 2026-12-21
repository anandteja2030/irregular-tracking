# Stage 5 — robust multi-object tracking

## What was kept

The Kalman filter (`src/tracking/kalman.py`) and Hungarian assignment
(`src/tracking/track_manager.py`) are unchanged in their mathematics. The
tracker still keeps track IDs, trajectory history, creation, termination,
occlusion coasting, duplicate suppression and confidence decay.

The Stage 5 changes are additive association and lifecycle steps around that
core.

## What was added

### Detection confidence tiers (ByteTrack-style)

Detections are split by score:

- **high**: score >= `tracking.high_confidence_threshold` (0.45), or a
  colour/shape candidate with no class score;
- **low**: `low_confidence_threshold` (0.15) <= score < high;
- **ignore**: below the low threshold.

High detections are matched first. Low detections are matched only against
tracks that are still unmatched, with a tighter position gate. A low detection
can continue an identity but can never create a new one. This recovers an
object through a weak detection without inventing tracks from noise.

### Appearance descriptor and re-identification

The pipeline now describes a box interior with 12 normalised bins: 8 hue bins
and 4 saturation bins. Hue carries identity; saturation separates a grey object
from a coloured one.

Appearance is used in two places:

1. It adds `tracking.appearance_weight` (25.0) times the L1 histogram distance
   to the association cost. It is a tie-breaker, never the primary gate.
2. `_reidentify` recovers a recently lost identity before a new ID is created.
   A match needs all of: an appearance descriptor on both sides, a compatible
   class, a gap <= `reid_max_gap_frames` (45), a distance <= twice the position
   gate, and histogram distance <= `reid_appearance_max` (0.35).

A re-identified track keeps its original ID and trajectory. Its history has a
time gap; the tracker does not draw synthetic points. `reid_count` records how
many times it was recovered.

### Lifecycle states

Each snapshot reports a measured state:

- `tentative`: fewer than `min_hits` matched frames;
- `confirmed`: confirmed and matched this frame;
- `coasting`: confirmed but unmatched this frame.

Termination still records `left_view`, `detector_miss` or `occluded` from the
last measured position and miss count.

### Duplicate track prevention

A new detection that overlaps an already matched detection, or another new
detection in the same frame, by more than 0.35 IoU is dropped instead of
starting a second identity.

## What was deliberately not added

There is no neural appearance embedding model and no new tracking dependency.
DeepSORT-style re-identification normally needs a trained embedding network; the
deployment runs OpenCV DNN on CPU and no labelled real tracking footage is
available to validate such a model. Adding it without evaluation would be a
bigger change with no measured benefit.

The existing constant-velocity Kalman prediction is kept. The two-stage
association, appearance re-ID, lifecycle state and duplicate rules are the
changes that fit the current detector and evaluation evidence.

## Tracking metrics

`src/evaluation/tracking_metrics.py` implements, over ground-truth and
predicted centroid trajectories:

- **IDF1** from global identity matching;
- **HOTA** at a distance threshold, with detection accuracy and association
  accuracy;
- **ID switches** between consecutive visible frames;
- **track fragmentation**;
- **track coverage**: mean per-track coverage, mostly tracked (>= 80%) and
  partly tracked (< 20%).

Matching is one-to-one per frame with the Hungarian algorithm, limited to the
configured pixel distance.

### Ground truth and honest availability

Ground truth is operator-supplied and stored separately from predictions in
`tracking_ground_truth`:

- `GET /api/v1/sessions/{id}/tracking-evaluation?distance_px=50`
- `POST /api/v1/sessions/{id}/tracking-ground-truth` with
  `{"points": [{"track_id", "frame", "x", "y"}, ...]}`
- `DELETE /api/v1/sessions/{id}/tracking-ground-truth`

The evaluation response is `available: false` with a reason when there is no
ground truth, the truth is empty, the session has no predicted points, or no
pair matches within the distance. No value is estimated from unrelated data.

The sample clip has no labelled tracking ground truth. Therefore this report
does **not** claim IDF1 or HOTA for it. A smoke test that posted 18 predicted
points as temporary truth returned IDF1 0.0334 and HOTA 0.1303 because there
were 1,060 predictions; those numbers describe that synthetic input only and
were deleted from the database afterwards.

## Tests

`tests/test_stage5_tracking.py` covers:

- weak detection continues an identity, weak detection never creates one;
- appearance re-ID keeps the ID after a loss, and is refused for a different
  appearance;
- duplicate detections make one track;
- tentative, confirmed and coasting states;
- IDF1, HOTA, ID switches, fragmentation, coverage, unmatched predictions;
- unavailable metrics without ground truth or without a match;
- ground-truth trajectory storage round trip.

## Limits

- The thresholds are tuned from synthetic sequences and the bundled samples,
  not from a labelled MOT benchmark.
- Appearance re-ID uses colour/saturation histograms. Two similarly coloured
  objects can look alike; a different crop or lighting can look different.
- A long loss beyond `reid_max_gap_frames` becomes a new ID by design; the
  tracker does not guess.
- IDF1/HOTA require a labelled dataset. Without one they stay unavailable.
