"""Evaluation metrics computed only from real measurements + real labels.

Design rules (scientific honesty):
  * ``classification_metrics`` returns ``None`` when evaluation is not
    valid - i.e. when no labels exist, or when the labels cover a single
    class (precision/recall/FPR would be undefined or meaningless).
  * Nothing is fabricated: every number derives from the passed vectors.
  * Tracking identity quality (ID switches vs. ground truth) needs labelled
    trajectories; none are collected here, so it is explicitly not reported.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field


def _score(value) -> float | None:
    """A real finite score, or None when the row carries no usable score."""
    if value is None:
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def ranked_auc(y_true: list[str], y_score: list) -> float | None:
    """ROC-AUC of the ranked anomaly score (Mann-Whitney U, ties = 0.5).

    Returns None when the inputs cannot support a ranking: missing or
    non-finite scores, mismatched lengths, or a single class.
    """
    if len(y_true) != len(y_score) or not y_true:
        return None
    scores = [_score(s) for s in y_score]
    if any(s is None for s in scores):
        return None
    pairs = sorted(zip(scores, (t == "Anomaly" for t in y_true)))
    n_pos = sum(1 for _, pos in pairs if pos)
    n_neg = len(pairs) - n_pos
    if n_pos == 0 or n_neg == 0:
        return None
    rank_sum_pos = 0.0
    i = 0
    while i < len(pairs):
        j = i
        while j + 1 < len(pairs) and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        average_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            if pairs[k][1]:
                rank_sum_pos += average_rank
        i = j + 1
    auc = (rank_sum_pos - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)
    return min(1.0, max(0.0, auc))


def roc_curve(y_true: list[str], y_score: list) -> list[dict]:
    """Measured ROC operating points, thresholded on the fused score."""
    if len(y_true) != len(y_score) or not y_true:
        return []
    points: list[tuple[bool, float]] = []
    for label, value in zip(y_true, y_score):
        score = _score(value)
        if score is None:
            return []
        points.append((label == "Anomaly", score))
    n_pos = sum(1 for pos, _ in points if pos)
    n_neg = len(points) - n_pos
    if n_pos == 0 or n_neg == 0:
        return []
    curve: list[dict] = [{"fpr": 0.0, "tpr": 0.0}]
    for threshold in sorted({score for _, score in points}, reverse=True):
        tp = sum(1 for pos, score in points if pos and score >= threshold)
        fp = sum(1 for pos, score in points if not pos and score >= threshold)
        point = {"fpr": round(fp / n_neg, 4), "tpr": round(tp / n_pos, 4)}
        if point != curve[-1]:
            curve.append(point)
    return curve


@dataclass
class ClassificationMetrics:
    tp: int
    fp: int
    fn: int
    tn: int
    precision: float
    recall: float
    f1: float
    fpr: float
    accuracy: float
    n_labeled: int
    roc_auc: float | None = None

    def as_dict(self) -> dict:
        return {
            "tp": self.tp, "fp": self.fp, "fn": self.fn, "tn": self.tn,
            "precision": round(self.precision, 4),
            "recall": round(self.recall, 4),
            "f1": round(self.f1, 4),
            "fpr": round(self.fpr, 4),
            "accuracy": round(self.accuracy, 4),
            "n_labeled": self.n_labeled,
            "roc_auc": (round(self.roc_auc, 4)
                        if self.roc_auc is not None else None),
        }


@dataclass
class EvaluationOutcome:
    """Either metrics or an honest reason why they cannot be computed."""
    metrics: ClassificationMetrics | None
    reason: str = ""
    n_labeled: int = 0
    n_predicted_positive: int = 0
    extras: dict = field(default_factory=dict)

    @property
    def computable(self) -> bool:
        return self.metrics is not None


def predicted_positive(level: str) -> bool:
    """Detector's decision rule: Suspicious or Irregular counts as positive."""
    return level in ("Suspicious", "Irregular")


def classification_metrics(y_true: list[str],
                           y_pred_level: list[str],
                           y_score: list | None = None) \
        -> ClassificationMetrics | None:
    """Binary metrics over labelled observations.

    Returns None when evaluation is undefined: empty input, mismatched
    lengths, missing predictions for some labels, or only one true class.
    ``y_score`` is the ranked anomaly score per observation; ROC-AUC is only
    reported when every scored row carries a finite score.
    """
    if not y_true or len(y_true) != len(y_pred_level):
        return None
    tp = fp = fn = tn = 0
    for t, p in zip(y_true, y_pred_level):
        t_pos = t == "Anomaly"
        p_pos = predicted_positive(p)
        if t_pos and p_pos:
            tp += 1
        elif not t_pos and p_pos:
            fp += 1
        elif t_pos and not p_pos:
            fn += 1
        else:
            tn += 1
    if (tp + fn) == 0 or (tn + fp) == 0:
        return None                    # single-class labels: not valid
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) \
        if (precision + recall) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    accuracy = (tp + tn) / (tp + fp + fn + tn)
    auc = (ranked_auc(y_true, y_score)
           if y_score is not None and len(y_score) == len(y_true) else None)
    return ClassificationMetrics(
        tp=tp, fp=fp, fn=fn, tn=tn, precision=precision, recall=recall,
        f1=f1, fpr=fpr, accuracy=accuracy, n_labeled=len(y_true),
        roc_auc=auc)


def evaluate(obs_rows: list[dict], labels: list[dict]) -> EvaluationOutcome:
    """Join observation predictions with ground-truth labels and score them.

    Only observations that carry a label are scored; unlabelled observations
    are reported separately so partial labelling stays honest.
    """
    if not labels:
        return EvaluationOutcome(metrics=None,
                                 reason="No ground-truth labels yet - store "
                                        "Normal and Anomaly labels for this "
                                        "session to enable evaluation.")
    label_map = {(int(r["frame_idx"]), int(r["track_id"])): r["label"]
                 for r in labels}
    y_true: list[str] = []
    y_pred: list[str] = []
    y_score: list = []
    unlabeled = 0
    for row in obs_rows:
        key = (int(row["frame"]), int(row["track_id"]))
        if key in label_map:
            y_true.append(label_map[key])
            y_pred.append(row["level"])
            y_score.append(row.get("score"))
        else:
            unlabeled += 1
    if not y_true:
        return EvaluationOutcome(metrics=None,
                                 reason="Labels exist but none match this "
                                        "session's observations.",
                                 n_labeled=0)
    m = classification_metrics(y_true, y_pred, y_score)
    n_pred_pos = sum(1 for p in y_pred if predicted_positive(p))
    if m is None:
        return EvaluationOutcome(
            metrics=None,
            reason=(f"{len(y_true)} labelled observations all belong to one "
                    "class - precision/recall/F1 would be undefined. Label "
                    "both a normal and an anomalous track."),
            n_labeled=len(y_true),
            n_predicted_positive=n_pred_pos)
    extras: dict = {"unlabeled_observations": unlabeled}
    if m.roc_auc is not None:
        extras["roc_curve"] = roc_curve(y_true, y_score)
        extras["roc_score_source"] = "fused_score"
    return EvaluationOutcome(metrics=m, n_labeled=len(y_true),
                             n_predicted_positive=n_pred_pos,
                             extras=extras)
