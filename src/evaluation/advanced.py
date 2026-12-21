"""Stage 12 additions: per-class detection, mAP, ROC-AUC, event-level anomaly
metrics, error analysis and condition breakdowns.

This module re-matches the same normalized annotations with the same documented
policy as :mod:`src.evaluation.evaluation` (one-to-one greedy IoU per frame).
It adds metrics only when the annotations carry the fields they need; every
unavailable metric returns ``None`` with a reason instead of a guess.
"""
from __future__ import annotations

import math
import statistics
from collections import defaultdict
from typing import Any

from .annotations import (
    POSITIVE_LEVELS,
    GroundTruthObject,
    GroundTruthVideo,
    Prediction,
    PredictionVideo,
    bbox_iou,
)

ERROR_LIMIT = 200
EVENT_GAP_FRAMES = 2
LOST_TRACK_COVERAGE = 0.5


def _round(value: float | None) -> float | None:
    return None if value is None else round(float(value), 4)


def _prf(tp: int, fp: int, fn: int) -> tuple[float | None, float | None,
                                             float | None]:
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    if precision is None or recall is None:
        f1 = None
    elif precision + recall == 0:
        f1 = 0.0
    else:
        f1 = 2 * precision * recall / (precision + recall)
    return precision, recall, f1


def _match_frame(frame_idx: int, gt_objects: list[GroundTruthObject],
                 predictions: tuple[Prediction, ...],
                 iou_threshold: float) -> list[tuple[GroundTruthObject,
                                                     Prediction, float]]:
    candidates: list[tuple[float, str, str, GroundTruthObject,
                           Prediction]] = []
    for gt_object in gt_objects:
        gt_box = gt_object.frames[frame_idx]
        for prediction in predictions:
            iou = bbox_iou(gt_box, prediction.bbox)
            if iou >= iou_threshold:
                candidates.append((iou, gt_object.object_id,
                                   prediction.track_id, gt_object, prediction))
    candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
    used_objects: set[str] = set()
    used_tracks: set[str] = set()
    matches: list[tuple[GroundTruthObject, Prediction, float]] = []
    for iou, _object_id, track_id, gt_object, prediction in candidates:
        if gt_object.object_id in used_objects or track_id in used_tracks:
            continue
        used_objects.add(gt_object.object_id)
        used_tracks.add(track_id)
        matches.append((gt_object, prediction, iou))
    return matches


def _episodes(frames: list[int], gap: int = EVENT_GAP_FRAMES) -> list[tuple[int, int]]:
    if not frames:
        return []
    ordered = sorted(set(frames))
    episodes: list[tuple[int, int]] = []
    start = previous = ordered[0]
    for frame in ordered[1:]:
        if frame - previous > gap + 1:
            episodes.append((start, previous))
            start = frame
        previous = frame
    episodes.append((start, previous))
    return episodes


def _average_precision(pairs: list[tuple[float, bool]],
                       total_gt: int) -> float | None:
    """All-point interpolated AP from confidence-ranked (score, hit) pairs."""
    if total_gt == 0:
        return None
    if not pairs:
        return 0.0
    ordered = sorted(pairs, key=lambda item: -item[0])
    tp = fp = 0
    points: list[tuple[float, float]] = []
    for _score, hit in ordered:
        if hit:
            tp += 1
        else:
            fp += 1
        points.append((tp / (tp + fp), tp / total_gt))
    # Precision envelope from the right.
    best = 0.0
    envelope: list[tuple[float, float]] = []
    for recall, precision in reversed(points):
        best = max(best, precision)
        envelope.append((recall, best))
    envelope.reverse()
    area = 0.0
    previous_recall = 0.0
    for recall, precision in envelope:
        area += (recall - previous_recall) * precision
        previous_recall = recall
    return area


def _roc_auc(scores: list[float], labels: list[bool]) -> tuple[float | None, str | None]:
    positives = sum(1 for label in labels if label)
    negatives = len(labels) - positives
    if not scores:
        return None, "No matched observation carried a continuous anomaly score."
    if positives == 0 or negatives == 0:
        return None, ("ROC-AUC needs both anomalous and normal matched "
                      "observations.")
    ranked = sorted(zip(scores, labels), key=lambda item: item[0])
    rank_sum = 0.0
    index = 0
    while index < len(ranked):
        end = index
        while end + 1 < len(ranked) and ranked[end + 1][0] == ranked[index][0]:
            end += 1
        average_rank = (index + end) / 2 + 1
        for position in range(index, end + 1):
            if ranked[position][1]:
                rank_sum += average_rank
        index = end + 1
    auc = (rank_sum - positives * (positives + 1) / 2) / (positives * negatives)
    return _round(auc), None


def analyze(ground_truth: tuple[GroundTruthVideo, ...],
            predictions: dict[str, PredictionVideo], *,
            iou_threshold: float,
            runtime: dict | None = None) -> dict:
    per_class_counts: dict[str, dict[str, int]] = defaultdict(
        lambda: {"tp": 0, "fp": 0, "fn": 0})
    class_confusion: dict[str, dict[str, int]] = defaultdict(
        lambda: defaultdict(int))
    class_correct = class_evaluated = 0
    class_pairs: dict[str, list[tuple[float, bool]]] = defaultdict(list)
    class_gt_totals: dict[str, int] = defaultdict(int)
    class_confidence_missing = False
    class_labels_present = False

    errors: dict[str, list[dict]] = {
        "missed_detections": [],
        "false_positives": [],
        "wrong_classes": [],
        "lost_tracks": [],
        "id_switches": [],
        "false_anomaly_alerts": [],
        "missed_anomalies": [],
        "duplicate_alerts": [],
    }
    error_counts = {key: 0 for key in errors}
    truncated = False

    roc_scores: list[float] = []
    roc_labels: list[bool] = []
    event_tp = event_fp = event_fn = 0
    duplicate_events = 0
    delays: list[int] = []
    condition_stats: dict[str, dict[str, int]] = defaultdict(
        lambda: {"videos": 0, "gt_observations": 0, "matched": 0,
                 "missed_detections": 0, "false_positives": 0,
                 "id_switches": 0, "false_alerts": 0,
                 "missed_anomalies": 0})

    def record(bucket: str, payload: dict) -> None:
        nonlocal truncated
        error_counts[bucket] += 1
        if len(errors[bucket]) < ERROR_LIMIT:
            errors[bucket].append(payload)
        else:
            truncated = True

    for video in ground_truth:
        prediction_video = predictions.get(
            video.video_id, PredictionVideo(video.video_id, {}))
        gt_by_frame: dict[int, list[GroundTruthObject]] = {}
        for gt_object in video.objects:
            for frame_idx in gt_object.frames:
                gt_by_frame.setdefault(frame_idx, []).append(gt_object)
        matched_by_object: dict[str, dict[int, str]] = {}
        matched_by_track: dict[str, dict[int, str]] = defaultdict(dict)
        track_gt_votes: dict[str, dict[str, int]] = defaultdict(
            lambda: defaultdict(int))
        conditions = video.conditions or ("untagged",)
        for condition in conditions:
            condition_stats[condition]["videos"] += 1
            condition_stats[condition]["gt_observations"] += sum(
                len(obj.frames) for obj in video.objects)

        for frame_idx in sorted(set(gt_by_frame) | set(prediction_video.frames)):
            gt_objects = gt_by_frame.get(frame_idx, [])
            frame_predictions = prediction_video.frames.get(frame_idx, ())
            matches = _match_frame(frame_idx, gt_objects, frame_predictions,
                                   iou_threshold)
            matched_objects = {gt.object_id for gt, _, _ in matches}
            matched_tracks = {pred.track_id for _, pred, _ in matches}
            for gt_object, prediction, _iou in matches:
                matched_by_object.setdefault(
                    gt_object.object_id, {})[frame_idx] = prediction.track_id
                matched_by_track[prediction.track_id][frame_idx] = \
                    gt_object.object_id
                track_gt_votes[prediction.track_id][gt_object.object_id] += 1
                for condition in conditions:
                    condition_stats[condition]["matched"] += 1

                gt_class = gt_object.object_class
                pred_class = prediction.object_class
                if gt_class is not None:
                    class_labels_present = True
                    class_gt_totals[gt_class] += 1
                    per_class_counts[gt_class]["tp"] += 1
                if gt_class is not None and pred_class is not None:
                    class_evaluated += 1
                    class_confusion[gt_class][pred_class] += 1
                    if gt_class == pred_class:
                        class_correct += 1
                    else:
                        record("wrong_classes", {
                            "video_id": video.video_id,
                            "frame": frame_idx,
                            "object_id": gt_object.object_id,
                            "track_id": prediction.track_id,
                            "ground_truth_class": gt_class,
                            "predicted_class": pred_class,
                        })
                if prediction.anomaly_score is not None:
                    roc_scores.append(float(prediction.anomaly_score))
                    roc_labels.append(gt_object.label == "Anomaly")

            for gt_object in gt_objects:
                if gt_object.object_id in matched_objects:
                    continue
                for condition in conditions:
                    condition_stats[condition]["missed_detections"] += 1
                record("missed_detections", {
                    "video_id": video.video_id,
                    "frame": frame_idx,
                    "object_id": gt_object.object_id,
                    "object_class": gt_object.object_class,
                    "label": gt_object.label,
                    "conditions": list(conditions),
                })
                if gt_object.object_class is not None:
                    class_labels_present = True
                    class_gt_totals[gt_object.object_class] += 1
                    per_class_counts[gt_object.object_class]["fn"] += 1
                if gt_object.label == "Anomaly":
                    record("missed_anomalies", {
                        "video_id": video.video_id,
                        "frame": frame_idx,
                        "object_id": gt_object.object_id,
                        "object_class": gt_object.object_class,
                    })
                    for condition in conditions:
                        condition_stats[condition]["missed_anomalies"] += 1

            for prediction in frame_predictions:
                if prediction.track_id in matched_tracks:
                    continue
                for condition in conditions:
                    condition_stats[condition]["false_positives"] += 1
                record("false_positives", {
                    "video_id": video.video_id,
                    "frame": frame_idx,
                    "track_id": prediction.track_id,
                    "object_class": prediction.object_class,
                    "confidence": prediction.confidence,
                    "level": prediction.level,
                })
                if prediction.object_class is not None:
                    class_labels_present = True
                    per_class_counts[prediction.object_class]["fp"] += 1
                if prediction.level in POSITIVE_LEVELS:
                    record("false_anomaly_alerts", {
                        "video_id": video.video_id,
                        "frame": frame_idx,
                        "track_id": prediction.track_id,
                        "level": prediction.level,
                        "reason": "positive prediction with no matching GT object",
                    })
                    for condition in conditions:
                        condition_stats[condition]["false_alerts"] += 1

        # --- identity errors and lost tracks ------------------------------
        for gt_object in video.objects:
            frame_indices = sorted(gt_object.frames)
            matches = matched_by_object.get(gt_object.object_id, {})
            matched_frames = [frame for frame in frame_indices if frame in matches]
            coverage = len(matched_frames) / len(frame_indices) if frame_indices else 0.0
            if coverage < LOST_TRACK_COVERAGE:
                record("lost_tracks", {
                    "video_id": video.video_id,
                    "object_id": gt_object.object_id,
                    "object_class": gt_object.object_class,
                    "coverage": _round(coverage),
                    "frames": len(frame_indices),
                    "matched_frames": len(matched_frames),
                })
            for previous, current in zip(frame_indices, frame_indices[1:]):
                if current != previous + 1:
                    continue
                before = matches.get(previous)
                after = matches.get(current)
                if before is not None and after is not None and before != after:
                    record("id_switches", {
                        "video_id": video.video_id,
                        "object_id": gt_object.object_id,
                        "frame": current,
                        "from_track": before,
                        "to_track": after,
                    })
                    for condition in conditions:
                        condition_stats[condition]["id_switches"] += 1

        # --- event-level anomaly evaluation -------------------------------
        gt_episodes: dict[str, list[tuple[int, int]]] = {}
        for gt_object in video.objects:
            if gt_object.label != "Anomaly":
                continue
            gt_episodes[gt_object.object_id] = _episodes(
                sorted(gt_object.frames))
        covered: set[tuple[str, int]] = set()
        predicted_events: list[dict] = []
        for track_id, frames in _track_positive_frames(prediction_video).items():
            for start, end in _episodes(frames):
                predicted_events.append({"track_id": track_id,
                                         "start": start, "end": end})
        for event in predicted_events:
            votes = track_gt_votes.get(event["track_id"], {})
            object_id = max(votes, key=votes.get) if votes else None
            overlap = None
            if object_id is not None:
                for index, (start, end) in enumerate(
                        gt_episodes.get(object_id, [])):
                    if event["start"] <= end and start <= event["end"]:
                        overlap = (object_id, index, start)
                        break
            if overlap is None:
                event_fp += 1
                record("false_anomaly_alerts", {
                    "video_id": video.video_id,
                    "track_id": event["track_id"],
                    "start_frame": event["start"],
                    "end_frame": event["end"],
                    "reason": "alert episode overlaps no GT anomaly",
                })
                for condition in conditions:
                    condition_stats[condition]["false_alerts"] += 1
                continue
            object_id, index, gt_start = overlap
            key = (object_id, index)
            if key in covered:
                duplicate_events += 1
                record("duplicate_alerts", {
                    "video_id": video.video_id,
                    "track_id": event["track_id"],
                    "start_frame": event["start"],
                    "end_frame": event["end"],
                    "object_id": object_id,
                    "reason": "a second alert episode covers the same GT anomaly",
                })
                continue
            covered.add(key)
            event_tp += 1
            delays.append(event["start"] - gt_start)
        for object_id, episodes in gt_episodes.items():
            for index, (start, end) in enumerate(episodes):
                if (object_id, index) in covered:
                    continue
                event_fn += 1
                record("missed_anomalies", {
                    "video_id": video.video_id,
                    "object_id": object_id,
                    "start_frame": start,
                    "end_frame": end,
                    "reason": "GT anomaly episode has no predicted alert",
                })
                for condition in conditions:
                    condition_stats[condition]["missed_anomalies"] += 1

    # --- per-class detection metrics --------------------------------------
    per_class: dict[str, dict] = {}
    for name, counts in sorted(per_class_counts.items()):
        precision, recall, f1 = _prf(counts["tp"], counts["fp"], counts["fn"])
        per_class[name] = {
            **counts,
            "precision": _round(precision),
            "recall": _round(recall),
            "f1": _round(f1),
        }

    # --- mAP@IoU from confidence-ranked predictions -----------------------
    map_value, map_reason = _mean_average_precision(
        ground_truth, predictions, iou_threshold)
    roc_auc, roc_reason = _roc_auc(roc_scores, roc_labels)
    event_precision, event_recall, event_f1 = _prf(
        event_tp, event_fp, event_fn)
    delay_block = {
        "available": bool(delays),
        "reason": None if delays else "No matched alert episode to measure.",
        "mean_frames": _round(statistics.fmean(delays)) if delays else None,
        "median_frames": _round(statistics.median(delays)) if delays else None,
        "min_frames": min(delays) if delays else None,
        "max_frames": max(delays) if delays else None,
        "negative_means_early": True,
    }

    condition_block = {}
    for name, stats in sorted(condition_stats.items()):
        gt_observations = stats["gt_observations"]
        condition_block[name] = {
            **stats,
            "detection_recall": _round(
                stats["matched"] / gt_observations if gt_observations else None),
        }

    processing = {
        "available": bool(runtime),
        "reason": None if runtime else (
            "The evaluation input carried no runtime measurement."),
        **(runtime or {}),
    }

    return {
        "detection": {
            "per_class": per_class,
            "class_labels_present": class_labels_present,
            "class_accuracy": _round(
                class_correct / class_evaluated if class_evaluated else None),
            "class_confusion": {
                gt: dict(sorted(preds.items()))
                for gt, preds in sorted(class_confusion.items())
            },
            "mean_average_precision": map_value,
            "mean_average_precision_reason": map_reason,
            "confidence_missing": class_confidence_missing,
        },
        "anomaly": {
            "roc_auc": roc_auc,
            "roc_auc_reason": roc_reason,
            "event_level": {
                "tp": event_tp,
                "fp": event_fp,
                "fn": event_fn,
                "precision": _round(event_precision),
                "recall": _round(event_recall),
                "f1": _round(event_f1),
                "duplicate_alerts": duplicate_events,
                "gap_frames": EVENT_GAP_FRAMES,
            },
            "detection_delay": delay_block,
        },
        "errors": {
            **errors,
            "counts": error_counts,
            "truncated": truncated,
            "limit_per_bucket": ERROR_LIMIT,
        },
        "conditions": condition_block,
        "processing": processing,
    }


def _track_positive_frames(prediction_video: PredictionVideo) -> dict[str, list[int]]:
    frames: dict[str, list[int]] = defaultdict(list)
    for frame_idx, predictions in prediction_video.frames.items():
        for prediction in predictions:
            if prediction.level in POSITIVE_LEVELS:
                frames[prediction.track_id].append(frame_idx)
    return frames


def _mean_average_precision(
        ground_truth: tuple[GroundTruthVideo, ...],
        predictions: dict[str, PredictionVideo],
        iou_threshold: float) -> tuple[float | None, str | None]:
    """mAP@IoU over classes that carry a class label and a confidence."""
    class_pairs: dict[str, list[tuple[float, bool]]] = defaultdict(list)
    class_gt_totals: dict[str, int] = defaultdict(int)
    missing_confidence = False
    classes_present = False
    for video in ground_truth:
        prediction_video = predictions.get(
            video.video_id, PredictionVideo(video.video_id, {}))
        gt_by_frame: dict[int, list[GroundTruthObject]] = {}
        for gt_object in video.objects:
            if gt_object.object_class is None:
                continue
            classes_present = True
            class_gt_totals[gt_object.object_class] += len(gt_object.frames)
            for frame_idx in gt_object.frames:
                gt_by_frame.setdefault(frame_idx, []).append(gt_object)
        for frame_idx in sorted(set(gt_by_frame) | set(prediction_video.frames)):
            gt_objects = gt_by_frame.get(frame_idx, [])
            frame_predictions = prediction_video.frames.get(frame_idx, ())
            for prediction in frame_predictions:
                if prediction.object_class is None:
                    continue
                if prediction.confidence is None:
                    missing_confidence = True
                    continue
                best_iou = 0.0
                for gt_object in gt_objects:
                    if gt_object.object_class != prediction.object_class:
                        continue
                    iou = bbox_iou(gt_object.frames[frame_idx],
                                   prediction.bbox)
                    best_iou = max(best_iou, iou)
                class_pairs[prediction.object_class].append(
                    (float(prediction.confidence), best_iou >= iou_threshold))
    if not classes_present:
        return None, ("Ground truth carries no object_class labels, so mAP "
                      "cannot be computed.")
    if missing_confidence:
        return None, ("Predictions carry no detector confidence, so a "
                      "confidence-ranked AP is not available.")
    aps = []
    for name, total in class_gt_totals.items():
        ap = _average_precision(class_pairs.get(name, []), total)
        if ap is not None:
            aps.append(ap)
    if not aps:
        return None, "No class had both ground-truth boxes and predictions."
    return _round(sum(aps) / len(aps)), None
