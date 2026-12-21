# Stage 4 — advanced movement intelligence

## Where it lives

`src/analysis/movement.py` is a new, additive layer. The tracking engine
(`TrackManager`, Kalman filter, Hungarian assignment) is unchanged. The
pipeline feeds every reported visible track to the analyzer once per frame and
saves one profile per track.

- Config: `config.MovementConfig`.
- Storage: `track_movement` table, one JSON document per `(session, track_id)`.
  Schema version 6. A re-save replaces the session's movement profiles.
- API: `GET /api/v1/sessions/{id}/tracks/{track_id}/movement`. The response
  says `available: false` and gives a reason when a session predates Stage 4.
- Console: **Movement intelligence** panel in Track Explorer.

## Measurements per track

Position: start and end point, net displacement, path length, extent.
Kinematics: mean / median / max speed, mean acceleration, max acceleration,
max deceleration, moving time, total stationary time, longest stationary run.
Events: sudden stops (speed before, speed after, deceleration, stopped time),
direction changes (from, to, change), trajectory segments.
Behaviour: erratic turn rate, repeated path, back-and-forth, circular movement,
loitering, long stationary, zone entry / exit / dwell / transitions, object
proximity, group movement, disappearance cause.

Every profile also stores `timestamp` (source, mean / min / max interval,
irregular flag, long-interval count) and a `limits` list.

## Measurement quality

- Speed is displacement divided by the **measured** time between samples.
  `VideoSource` now reports the container presentation time as
  `VideoFrame.ts_s`; the analyzer uses it when it is present and strictly
  increasing. Otherwise it uses frame index / fps and the profile reports
  `frame_index/fps`. Equal frame steps are never assumed.
- Live captures use the monotonic arrival time of each frame, so a slow or
  uneven network does not inflate speed.
- Speed and heading are exponential moving averages with a time constant in
  seconds, not frames. Heading is smoothed on the circle, so 359° → 1° is a
  2° change.
- The one-step speed jumps of integer pixel centroids are reduced by measuring
  speed over a 0.20 s window before smoothing.
- Everything is pixels and pixels per second. No metres per second are
  claimed: the cameras are not geometrically calibrated.

## Behaviour rules

- **Sudden stop**: the object was moving (measured peak >= 40 px/s in the
  4 s before the stop), its smoothed speed fell to <= 5 px/s, and it stayed
  stopped for at least 0.50 s. The stop is recorded once per stopped period.
  A dropout shorter than the persistence window is not a stop.
- **Direction change**: the smoothed heading moved at least 45° from the
  heading 0.35 s earlier, with a 0.60 s cooldown.
- **Erratic**: sustained turn rate >= 150°/s for at least 1.5 s with a real path
  length (>= max(2 × object size, 20 px)).
- **Repeated path**: the path is cut into 1.5 s legs. Two legs match only when
  the mean distance between their resampled polylines is <= max(18 px,
  0.35 × object size). The comparison follows travel direction. One similar
  earlier leg is one repeat.
- **Back-and-forth**: at least 2 reversals of at least max(20 px,
  0.75 × object size) along the dominant axis.
- **Circular**: measurable only with >= 12 samples, path length >=
  max(4 × object size, 40 px) and radius >= 8 px. Detected when the measured
  turn is >= 300° and net / path <= 0.60. The profile reports `measurable`
  separately, so a straight path is not called circular.
- **Loitering**: dwell >= 3 s and net displacement <= max(1.5 × object size,
  20 px).
- **Long stationary**: longest continuous stopped run >= 5 s.
- **Proximity**: a pixel distance between two visible tracks. A pair is listed
  when it was within 60 px; `sustained` needs >= 0.5 s. The profile states that
  distance does not show confrontation, theft, aggression or intent.
- **Group movement**: a pair qualifies while both tracks move, are within
  150 px, have headings within 30° and speeds within a 0.5 ratio. Members are
  the connected components of pairs that stayed qualified for >= 0.5 s. This
  is co-movement, not a claim that the objects belong together.
- **Zones**: entry, exit and dwell come from the existing zone lifecycle; a
  transition is a measured move from one zone to another.

## Disappearance

The classifier uses only measured evidence: last centroid, distance to the
frame border, smoothed heading, frames since the last match, last detector
confidence and whether another visible track was within
max(1.5 × object size, 30 px) of the last position after the track ended.

Causes: `left_view`, `occluded`, `detector_miss`, `tracker_loss`,
`uncertain_disappearance`. `evidence_strength` is a heuristic support value,
not a probability, and every possible cause stays listed in the profile.

## Tests

`tests/test_stage4_movement.py` uses synthetic, labelled trajectories:

- stationary object, straight movement, variable frame intervals, missing
  frame timestamps;
- sudden stop with persistence and a short dropout that must not fire;
- direction change and erratic vs straight movement;
- repeated path with shape similarity, one return that must not fire, circular
  movement;
- proximity without intent, group movement with a non-member track;
- left view, occlusion, detector miss, tracker loss and uncertain
  disappearance;
- two crossing tracks through the real `TrackManager`, with opposite headings;
- movement profile persistence and clearing.

## Limits

- No labelled real CCTV footage exists in this repository, so no accuracy,
  precision or recall figure is claimed for any behaviour flag. The synthetic
  tests check the defined measurement logic, not real-world accuracy.
- Thresholds are in pixels and pixels per second. They are scene-relative only
  where the object's own size is used; a distant object and a near object can
  produce different pixel speeds for the same real motion.
- Occlusion evidence is spatial and temporal, not a segmentation mask, so an
  occluded object and a detector miss on a covered object can be confused.
  The profile says so instead of asserting a cause.
- Group movement is a geometric cluster of tracks. It has no identity,
  relationship or intent model.
