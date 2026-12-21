"""Phase 6 - full pipeline orchestration.

`TrackingPipeline` is the single integration point of the whole system:

  VideoSource -> Preprocessor -> HSV colour/contour detection
              -> TrackManager (Kalman + Hungarian)
              -> TrackFeatureExtractor (speed/direction/accel)
              -> ScenarioCalibrator (self-calibrated scene baseline)
              -> RuleEngine + IsolationForest + scene-relative scoring
              -> AnomalyFusion (Normal / Suspicious / Irregular)
              -> ResultLogger (SQLite) + visualization

While the video runs it also answers "explain THIS object in words".
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import cv2
import numpy as np

from config.config import load_config
from src.analysis.alerts import AlertTracker, build_explanation
from src.analysis.calibration import ScenarioCalibrator
from src.analysis.coverage import CoverageTracker
from src.analysis.episodes import EpisodeGrouper
from src.analysis.evidence import build_evidence
from src.analysis.features import TrackFeatureExtractor, TrajectoryFeatures
from src.analysis.movement import TrackMovementAnalyzer
from src.anomaly.fusion import AnomalyFusion, explain
from src.zones import ZoneEventTracker, load_enabled_zones
from src.ui.visualization import (draw_calibration_badge, draw_tracked_objects,
                                  draw_zone_models, draw_zones)
from src.tracking.track_manager import TrackManager, TrackedObject
from src.video.detection import ContourDetector, HSVColorDetector, ShapeDetector
from src.video.preprocessing import Preprocessor


def gate_level(level: str, gate: dict | None) -> tuple[str, bool]:
    """Apply a camera calibration gate to one conclusion level.

    An insufficiently calibrated camera may report at most `Suspicious`. The
    second value says whether the level was reduced, so the why text and the
    evidence can state the real reason.
    """
    if (gate is not None and not gate.get("allowed", True)
            and level == "Irregular"):
        return "Suspicious", True
    return level, False


@dataclass
class FrameResult:
    """Everything produced for one frame."""
    frame_idx: int
    annotated_bgr: np.ndarray
    entries: list[dict]           # one dict per tracked object (viz/logging)
    n_detections: int
    calibrated: bool


class TrackingPipeline:
    """Stateful streaming pipeline; instantiate once per video/session."""

    def __init__(self, session: str = "session0", logger=None, detector=None,
                 motion_augment: bool = False,
                 use_object_detector: bool = False,
                 report_candidates: bool = False,
                 tracking_min_hits: int | None = None,
                 render_every: int = 1,
                 conclusion_gate: dict | None = None,
                 inference_stride: int = 1):
        cfg = load_config()
        self.cfg = cfg
        self.session = session
        self.camera = session          # override with a stable camera id if known
        self.preprocessor = Preprocessor(cfg.preprocess)
        self.color_detector = HSVColorDetector(cfg.color)
        self.shape_detector = ShapeDetector(cfg.shape)
        self.contour_detector = ContourDetector(
            color_cfg=cfg.color, shape_cfg=cfg.shape,
            color_detector=self.color_detector, shape_detector=self.shape_detector)
        self.tracker = TrackManager(cfg.tracking, min_hits=tracking_min_hits)
        # Live sessions report an identity from its first measured frame (as an
        # explicitly unconfirmed candidate) instead of hiding it until the
        # debounce finishes, so a new object is visible immediately.
        self.report_candidates = bool(report_candidates)
        # Stage 7: a camera profile that is not sufficiently calibrated may
        # not produce strong (Irregular) conclusions. The gate is resolved by
        # the caller from that camera's own calibration; None means the run is
        # not bound to a scene profile and behaves as before.
        self.conclusion_gate = conclusion_gate or None
        # Live frames are only annotated for the thumbnail samples that will be
        # persisted, so the per-frame drawing cost is skipped in between.
        self.render_every = max(1, int(render_every))
        # Stage 13: optional model-inference stride. 1 (default) runs the real
        # detector on every frame. N > 1 runs it on every Nth frame; other
        # frames fall back to the colour/motion candidates (live/RTSP) or
        # coast the tracker (file runs). It is opt-in and must be measured on
        # labelled clips before it is used for accuracy-sensitive work.
        self.inference_stride = max(1, int(inference_stride))
        self.inference_frames = 0
        self.peak_active_tracks = 0
        self.feature_extractor = TrackFeatureExtractor(cfg.features)
        # Stage 4: independent, additive movement measurements. The tracker
        # still owns identity and trajectory; this layer only measures them.
        self.movement = TrackMovementAnalyzer(cfg.movement)
        self._movement_now: dict[int, dict] = {}
        # Stage 6: measured frame and detection coverage for this run.
        self.coverage = CoverageTracker()
        self.calibrator = ScenarioCalibrator(cfg.calibration)
        if detector is None:                     # shared detector + rules engine
            fusion = AnomalyFusion()
        else:
            fusion = AnomalyFusion(detector=detector)
        self.fusion = fusion
        self.logger = logger                     # optional ResultLogger
        self.n_frames = 0
        self._zone_dwell: dict[int, float] = {}  # track_id -> seconds inside a zone
        self._frame_size: tuple[int, int] = (1, 1)   # (w, h) of the current frame
        # Zone v2: typed zones from the database (legacy config as fallback),
        # a lifecycle tracker, and the events/evidence this run produced.
        self.zones = load_enabled_zones(cfg.paths.db, camera=self.camera)
        self.zone_tracker = ZoneEventTracker(self.zones)
        self.zone_events: list[dict] = []
        self.evidence: list[dict] = []
        self.alerts = AlertTracker()
        self.episodes = EpisodeGrouper()
        self._zone_context: dict[int, list[dict]] = {}
        self._nearest: dict[int, float] = {}
        # Live-only: add a background-subtraction mask so real-world moving
        # objects are found even when they are dark, grey or low-saturation.
        # File runs keep the calibrated colour path unchanged.
        self.motion_augment = bool(motion_augment)
        # Real-camera runs use the pretrained COCO detector so tracks carry a
        # real class (car / truck / person) instead of a colour-shape guess.
        # Synthetic samples and the live colour/motion path keep the tracker's
        # original candidate source.
        self.object_detector = None
        if use_object_detector and cfg.detector.enabled:
            from src.video.object_detector import get_object_detector
            candidate = get_object_detector()
            self.object_detector = candidate if candidate.available else None
        # KNN keeps a full moving silhouette where MOG2 leaves two thin edge
        # bands, so a dull object is detected as one box instead of slivers.
        self._bg = (cv2.createBackgroundSubtractorKNN(
            history=120, dist2Threshold=400, detectShadows=False)
            if self.motion_augment else None)
        self._bg_frames = 0
        # A per-pixel background model only reports the edges of a moving
        # region (the interior adapts first), which is a thin band rather than
        # an object. Unioning a few recent masks covers the whole swept body.
        self._motion_history: deque[np.ndarray] = deque(maxlen=4)

    # ---------------------------------------------------------------- facet
    def process_frame(self, bgr: np.ndarray, frame_idx: int, fps: float,
                      ts_s: float | None = None) -> FrameResult:
        self.n_frames += 1
        h, w = bgr.shape[:2]
        self._frame_size = (w, h)
        self.tracker.frame_size = (w, h)

        pm = self.preprocessor.process(bgr)
        if self.object_detector is not None:
            # The pretrained model names real objects (person, car, ...).
            if self.inference_stride > 1 and (frame_idx % self.inference_stride):
                dets = []
            else:
                dets = self.object_detector.detect(bgr, frame_idx)
                self.inference_frames += 1
            if self.motion_augment:
                # A camera sees things the 80 COCO classes do not cover and can
                # miss small or partly hidden ones. Live sessions therefore add
                # colour/motion candidates the model did not already report, so
                # an unrecognised object is still detected and tracked.
                extras = self._candidate_detections(pm, frame_idx)
                dets = self._merge_detections(dets, extras, pm.bgr.shape[0]
                                              * pm.bgr.shape[1])
        else:
            dets = self._candidate_detections(pm, frame_idx)
        for det in dets:
            det.appearance = self._appearance_hist(bgr, det.bbox)
        dead_before = len(self.tracker.dead_tracks)
        tracked = self.tracker.update(dets, frame_idx)
        self.peak_active_tracks = max(self.peak_active_tracks,
                                      len(self.tracker.tracks))
        losses = max(0, len(self.tracker.dead_tracks) - dead_before)
        self.coverage.record(
            frame_idx, ts_s, detections=len(dets),
            uncertain=sum(1 for d in dets if getattr(d, "uncertain", False)),
            tracking_losses=losses)
        if self.report_candidates:
            # Observed identities only: a Kalman coast is not a visible object.
            tracked = [o for o in tracked if o.confirmed or o.misses == 0]
        else:
            # File runs keep the debounce: a track is only reported after
            # `min_hits`, so one-frame false detections never reach the results.
            tracked = [o for o in tracked if o.confirmed]
        scene_stats = self.calibrator.stats()

        # Zone lifecycle runs on every reported object. `tick` closes a
        # presence only after the miss tolerance, so one dropped detection
        # does not create a false exit/entry pair.
        self.zone_events.extend(self.zone_tracker.tick(frame_idx, fps))
        self._zone_context = {}
        for obj in tracked:
            events = self.zone_tracker.update(
                obj.track_id, obj.centroid, frame_idx, fps, (w, h),
                class_name=obj.class_name, box_wh=obj.box_wh)
            self.zone_events.extend(events)
            self._zone_context[obj.track_id] = self.zone_tracker.context(
                obj.track_id, frame_idx, fps)
        self._nearest = self._nearest_distances(tracked)
        movement_zones = {
            tid: (ctx[0]["zone_name"] if ctx else None)
            for tid, ctx in self._zone_context.items()}
        for obj in tracked:
            movement_zones.setdefault(obj.track_id, None)
        self._movement_now = self.movement.observe_frame(
            tracked, frame_idx, fps, ts_s=ts_s, zones=movement_zones)

        entries = [self._observe_and_classify(o, fps, scene_stats, frame_idx)
                   for o in tracked]
        # calibration learns AFTER scoring this frame's objects
        self.calibrator.update([e["snapshot"] for e in entries], frame_idx, fps)

        if self.render_every <= 1 or frame_idx % self.render_every == 0:
            annotated = draw_zones(bgr, self.cfg.zone.zones
                                   if self.cfg.zone.enabled else [])
            annotated = draw_zone_models(annotated, self.zones)
            annotated = draw_tracked_objects(annotated, entries)
            annotated = draw_calibration_badge(annotated, scene_stats.ready,
                                               scene_stats.n_samples)
        else:
            annotated = bgr
        if self.logger is not None:
            for e in entries:
                self.logger.log_event(frame_idx, e)
        return FrameResult(frame_idx=frame_idx, annotated_bgr=annotated,
                           entries=entries, n_detections=len(dets),
                           calibrated=scene_stats.ready)

    # ------------------------------------------------ candidate detection
    def _candidate_detections(self, pm, frame_idx: int) -> list:
        """Colour and motion candidates for this frame.

        The two masks are contoured separately: a background model reports the
        whole frame as foreground while it warms up, and unioning that into the
        colour mask would swallow every real object into one rejected blob.
        Motion candidates are then added only where no colour object already
        sits, so one object never gets two boxes.
        """
        hsv = pm.hsv
        # Colour candidates: high-saturation pixels. That covers every
        # configured range (each needs S >= 90) without six separate masks, and
        # the configured masks are only computed once, for naming the blobs.
        s, v = hsv[:, :, 1], hsv[:, :, 2]
        color_mask = ((s > 60) & (v > 60)).astype(np.uint8) * 255
        color_mask = self.preprocessor.clean_mask(color_mask)
        masks = self.contour_detector._color_masks(hsv)
        colour = self.contour_detector.detect(frame_idx, hsv, color_mask,
                                              masks=masks)
        if not self.motion_augment:
            return colour

        motion_mask = self.preprocessor.clean_mask(self._motion_mask(pm.gray))
        motion = self.contour_detector.detect(frame_idx, hsv, motion_mask,
                                              masks=masks)
        motion = self._merge_aligned_motion(motion, pm.bgr.shape[1])
        return self._merge_detections(colour, motion,
                                      pm.bgr.shape[0] * pm.bgr.shape[1])

    @classmethod
    def _merge_aligned_motion(cls, dets: list, frame_width: int) -> list:
        """Re-join the two edge bands a motion mask leaves on one object.

        Two colourless candidates that share a vertical span and sit close
        together horizontally are the leading and trailing edge of the same
        moving body, not two objects; they become one candidate whose centre
        is the real object. Colour detections are never merged.
        """
        motion = [d for d in dets if d.color is None]
        if len(motion) < 2:
            return dets
        others = [d for d in dets if d.color is not None]
        motion.sort(key=lambda d: d.bbox[0])
        merged: list = []
        for det in motion:
            if merged:
                prev = merged[-1]
                px, py, pw, ph = prev.bbox
                x, y, w, h = det.bbox
                gap = x - (px + pw)
                same_band = (abs(py - y) <= 0.25 * max(ph, h)
                             and abs(ph - h) <= 0.35 * max(ph, h))
                if same_band and 0 <= gap <= max(0.15 * frame_width,
                                                 3 * max(pw, w)):
                    x1 = min(px, x)
                    y1 = min(py, y)
                    x2 = max(px + pw, x + w)
                    y2 = max(py + ph, y + h)
                    from src.video.detection import ObjectDetection
                    merged[-1] = ObjectDetection(
                        frame_idx=det.frame_idx,
                        bbox=(x1, y1, x2 - x1, y2 - y1),
                        centroid=((x1 + x2) / 2.0, (y1 + y2) / 2.0),
                        area=float((x2 - x1) * (y2 - y1)),
                        color=None, shape="rectangle",
                        aspect=(x2 - x1) / max(y2 - y1, 1))
                    continue
            merged.append(det)
        return others + merged

    # Extra candidates allowed per frame, so a noisy camera cannot turn the
    # whole scene into tracks.
    MAX_AUGMENT_CANDIDATES = 16
    MIN_CANDIDATE_AREA_FRACTION = 0.0004   # 0.04% of the frame
    MAX_CANDIDATE_ASPECT = 6.0             # a long thin sliver is not an object

    @staticmethod
    def _box_iou(a, b) -> float:
        ax1, ay1, ax2, ay2 = a.xyxy
        bx1, by1, bx2, by2 = b.xyxy
        ix = max(0, min(ax2, bx2) - max(ax1, bx1))
        iy = max(0, min(ay2, by2) - max(ay1, by1))
        inter = float(ix * iy)
        union = (a.bbox[2] * a.bbox[3] + b.bbox[2] * b.bbox[3] - inter)
        return inter / max(union, 1e-6)

    def _merge_detections(self, primary: list, extras: list,
                          frame_area: int) -> list:
        """Add fallback candidates the detector did not already cover.

        A detector box wins wherever the two agree (IoU or the candidate's
        centroid sitting inside a detected object), so one object never gets
        two boxes. Tiny slivers and duplicate patches are dropped.
        """
        if not extras:
            return primary
        min_area = max(1.0, self.MIN_CANDIDATE_AREA_FRACTION * max(frame_area, 1))
        kept = list(primary)
        added = 0
        for candidate in extras:
            if added >= self.MAX_AUGMENT_CANDIDATES:
                break
            x, y, w, h = candidate.bbox
            if w * h < min_area:
                continue
            if w / max(h, 1) > self.MAX_CANDIDATE_ASPECT \
                    or h / max(w, 1) > self.MAX_CANDIDATE_ASPECT:
                continue
            cx, cy = candidate.centroid
            duplicate = False
            for other in primary:
                if self._box_iou(candidate, other) > 0.30:
                    duplicate = True
                    break
                ox, oy, ow, oh = other.bbox
                if ox <= cx <= ox + ow and oy <= cy <= oy + oh:
                    duplicate = True
                    break
            if duplicate:
                continue
            kept.append(candidate)
            added += 1
        kept.sort(key=lambda d: (d.bbox[1], d.bbox[0]))
        return kept

    # ---------------------------------------------------- motion support
    def _motion_mask(self, gray: np.ndarray) -> np.ndarray:
        """Moving-foreground mask from a per-pixel background model.

        MOG2 adapts each pixel separately, so a vacated position stops being
        reported after a couple of frames instead of leaving a ghost track,
        while a slow object is not absorbed into the background as quickly as a
        single running average would be. The first frame only seeds the model,
        so a captured stream never invents motion on its opening frame. The
        mask is unioned with the colour mask, so saturated objects are still
        detected while stationary and unsaturated objects while moving.
        """
        if self._bg is None:
            return np.zeros_like(gray)
        self._bg_frames += 1
        mask = self._bg.apply(gray)
        if self._bg_frames <= 1:
            return np.zeros_like(gray)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        self._motion_history.append(mask)
        accumulated = (mask if len(self._motion_history) == 1
                       else np.bitwise_or.reduce(list(self._motion_history)))
        # Bridge the remaining gap between the leading and trailing edge so one
        # moving object is one candidate, not two. The radius scales with the
        # frame, so the same rule holds for 320px and 1280px inputs.
        h, w = gray.shape[:2]
        radius = max(5, round(min(h, w) / 120))
        kernel = cv2.getStructuringElement(
            cv2.MORPH_ELLIPSE, (radius * 2 + 1, radius * 2 + 1))
        return cv2.dilate(accumulated, kernel, iterations=1)

    # ------------------------------------------------------- zone state
    def _zone_state(self, track_id: int, centroid: tuple[float, float],
                    fps: float) -> tuple[str, float] | None:
        """Accumulate dwell time inside a configured zone; None when outside.

        Coordinates are stored relative (0..1) so zones scale with any input
        resolution. Dwell resets to 0 as soon as the object leaves.
        """
        zc = self.cfg.zone
        if not zc.enabled or not zc.zones:
            self._zone_dwell.pop(track_id, None)
            return None
        fw, fh = self._frame_size
        hit = None
        for z in zc.zones:
            x1, y1 = float(z["x1"]) * fw, float(z["y1"]) * fh
            x2, y2 = float(z["x2"]) * fw, float(z["y2"]) * fh
            if min(x1, x2) <= centroid[0] <= max(x1, x2) and \
                    min(y1, y2) <= centroid[1] <= max(y1, y2):
                hit = str(z.get("name", "zone"))
                break
        if hit is None:
            self._zone_dwell.pop(track_id, None)
            return None
        dwell = self._zone_dwell.get(track_id, 0.0) + 1.0 / max(fps, 1e-6)
        self._zone_dwell[track_id] = dwell
        return (hit, dwell)

    # ------------------------------------------------------------------
    def _observe_and_classify(self, obj: TrackedObject, fps: float,
                              scene_stats, frame_idx: int) -> dict:
        snap = self.feature_extractor.observe(obj, fps)
        traj_stats = TrajectoryFeatures.from_track(list(obj.trajectory), fps,
                                                   obj.track_id)
        zone_hit = self._zone_state(obj.track_id, obj.centroid, fps)
        zone_context = self._zone_context.get(obj.track_id, [])
        signals = self.fusion.rule_engine.evaluate(
            snap, scene_stats, traj=traj_stats, zone=zone_hit,
            zone_context=zone_context,
            nearest_px=self._nearest.get(obj.track_id))
        ml_score, ml_why = self.fusion.detector.score(snap)
        scene_score, scene_why = self.calibrator.scene_relative(snap, scene_stats)
        verdict = self.fusion.fuse(signals, ml_score, scene_score)
        explain(verdict, extra_signal_texts=[ml_why, scene_why])
        # detector stream learns normal patterns (after scoring)
        self.fusion.detector.observe(snap)

        gate = self.conclusion_gate
        gate_status = gate.get("status") if gate else None
        level, calibration_limited = gate_level(verdict.level, gate)
        why = verdict.why
        if calibration_limited:
            why = (f"{why} [calibration insufficient for this camera: "
                   f"{gate.get('note') or gate_status}; conclusion limited to "
                   f"Suspicious]")
        episode_id = self.episodes.assign(obj.track_id, frame_idx, level)
        zone_name = zone_context[0]["zone_name"] if zone_context else (
            zone_hit[0] if zone_hit else None)
        zone_id = zone_context[0]["zone_id"] if zone_context else None
        severity = (zone_context[0]["severity"] if zone_context
                    else ("high" if level == "Irregular" else
                          "medium" if level == "Suspicious" else
                          "informational"))
        entry = {
            "frame_idx": frame_idx,
            "track_id": obj.track_id,
            "misses": int(getattr(obj, "misses", 0)),
            "confirmed": bool(getattr(obj, "confirmed", True)),
            "centroid": obj.centroid,
            "bbox_wh": obj.box_wh,
            "color": obj.color,
            "shape": obj.shape,
            "class_name": obj.class_name,
            "confidence": round(float(getattr(obj, "confidence", 0.0)), 3),
            # No class means no class score: a contour track reports neither.
            "class_confidence": (None if obj.class_name is None
                                 and not float(getattr(obj, "class_confidence", 0.0))
                                 else round(float(getattr(obj, "class_confidence", 0.0)), 3)),
            "class_uncertain": bool(getattr(obj, "uncertain_class", False)),
            "track_state": str(getattr(obj, "state", "confirmed")),
            "reid_count": int(getattr(obj, "reid_count", 0)),
            "speed_px_s": round(snap.speed_px_s, 1),
            "direction_deg": (None if snap.direction_deg is None
                              else round(snap.direction_deg, 1)),
            "trajectory": list(obj.trajectory),
            "level": level,
            "fused_score": verdict.fused_score,
            "rule_score": verdict.signal_score,
            "ml_score": verdict.ml_score,
            "scene_score": verdict.scene_score,
            "why": why,
            "calibration_limited": calibration_limited,
            "calibration_status": gate_status,
            "calibration_version": (gate.get("version")
                                    if gate else None),
            # structured evidence for the investigation UI / DB
            "rules": [{"rule": s.rule, "severity": round(s.severity, 3),
                       "description": s.description} for s in signals],
            "ml_note": ml_why,
            "scene_note": scene_why,
            "in_zone": zone_name,
            "zone_dwell_s": (round(zone_hit[1], 2) if zone_hit else 0.0),
            "zone_id": zone_id,
            "zones": zone_context,
            "zone_events": [e for e in self.zone_events
                            if e["track_id"] == obj.track_id
                            and e["frame_idx"] == frame_idx],
            "camera": self.session,
            "movement": self._movement_now.get(obj.track_id, {}),
            "severity": severity,
            "category": (signals[0].rule if signals else None),
            "episode_id": episode_id,
            "snapshot": snap,
        }
        if level != "Normal":
            evidence = build_evidence(
                entry, session=self.session, camera=self.session,
                scene_stats=scene_stats, zones=zone_context)
            alert = self.alerts.observe(entry, evidence, fps)
            if alert is not None:
                alert_id = alert["alert_id"]
                entry["alert_id"] = alert_id
                evidence["alert_id"] = alert_id
                evidence["explanation"] = build_explanation(
                    entry, evidence, alert_id)
                evidence["explanation_lines"] = evidence[
                    "explanation"].split("\n")
                evidence["observed_behavior"] = alert["observed_behavior"]
                evidence["expected_behavior"] = alert["expected_behavior"]
                evidence["applicable_rule"] = alert["applicable_rule"]
                evidence["event_type"] = alert["event_type"]
                evidence["review_status"] = alert["review_status"]
            self.evidence.append(evidence)
        return entry

    # ---------------------------------------------------------- zone helpers
    def finalize_zones(self, fps: float) -> list[dict]:
        """Close open zone presences at end of video and return all events."""
        self.zone_events.extend(
            self.zone_tracker.finalize(self.n_frames, fps))
        return self.zone_events

    def finalize_alerts(self) -> list[dict]:
        """Close open alert episodes and return every alert for this run."""
        return self.alerts.finalize()

    def coverage_payload(self, expected_frames: int | None = None) -> dict:
        """Measured detection coverage; complete only when nothing was lost."""
        return self.coverage.payload(expected_frames)

    def movement_profiles(self) -> list[dict]:
        """Measured Stage 4 movement profile for every track in this run.

        Call after `finalize_zones`, so the zone evidence is complete. Every
        value comes from the observations the tracker reported; a track with
        no evidence is simply absent instead of being guessed.
        """
        end_info: dict[int, dict] = {}
        for track in self.tracker.all_time_tracks():
            end_info[track.id] = {
                "end_reason": track.end_reason,
                "last_frame": track.last_frame,
                "gap_frames": max(0, self.n_frames - 1 - track.last_frame),
                "confidence": track.confidence,
            }
        self.movement.note_zone_events(self.zone_events)
        return self.movement.profiles(frame_size=self._frame_size,
                                      end_info=end_info)

    @staticmethod
    def _appearance_hist(bgr: np.ndarray, bbox) -> tuple | None:
        x, y, w, h = (int(v) for v in bbox)
        x, y = max(0, x), max(0, y)
        crop = bgr[y:y + max(1, h), x:x + max(1, w)]
        if crop.size == 0:
            return None
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        # Hue carries identity; saturation separates a grey object from a
        # coloured one. Each channel is normalised on its own, so the two parts
        # stay comparable for a blank or grey crop.
        hue = cv2.calcHist([hsv], [0], None, [8], [0, 180]).flatten()
        sat = cv2.calcHist([hsv], [1], None, [4], [0, 256]).flatten()
        hue_total = float(hue.sum()) or 1.0
        sat_total = float(sat.sum()) or 1.0
        return tuple([round(float(v) / hue_total, 4) for v in hue]
                     + [round(float(v) / sat_total, 4) for v in sat])

    @staticmethod
    def _nearest_distances(tracked: list[TrackedObject]) -> dict[int, float]:
        out: dict[int, float] = {}
        for i, a in enumerate(tracked):
            best = None
            for j, b in enumerate(tracked):
                if i == j:
                    continue
                d = float(np.hypot(a.centroid[0] - b.centroid[0],
                                   a.centroid[1] - b.centroid[1]))
                best = d if best is None else min(best, d)
            if best is not None:
                out[a.track_id] = round(best, 1)
        return out

    # ------------------------------------------------------------- helpers
    def summarize_tracks(self, fps: float) -> list[dict]:
        """Aggregate summaries for all tracks seen so far (used at EOF & UI)."""
        out = []
        stats = self.calibrator.stats()
        for t in self.tracker.all_time_tracks():
            traj_stats = TrajectoryFeatures.from_track(
                list(t.positions), fps, t.id, min_positions=2)
            if traj_stats is None:
                continue
            out.append({
                "track_id": t.id, "color": t.color, "shape": t.shape,
                "class_name": t.class_name,
                "stats": traj_stats, "first_frame": t.first_frame,
                "last_frame": t.last_frame, "scene_ready": stats.ready,
                "end_reason": t.end_reason,
            })
            if self.logger is not None:
                self.logger.log_track_summary(traj_stats, t.color, t.shape,
                                              t.first_frame, t.last_frame)
        return out
