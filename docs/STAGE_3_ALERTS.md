# Stage 3 — Structured anomaly evidence and alerts

## Alert record

Every elevated observation enters `AlertTracker` (`src/analysis/alerts.py`).
One ongoing incident becomes one alert episode. The record stores:

`alert_id`, `session`, `camera`, `track_id`, `object_class`,
`object_confidence`, `start_frame`, `end_frame`, `start_ts`, `end_ts`,
`start_s`, `end_s`, `duration_s`, `event_type`, `applicable_rule`, `severity`,
`severity_score`, `classification`, `anomaly_score`, `rule_score`, `ml_score`,
`scene_score`, `observed_behavior`, `expected_behavior`, `evidence_summary`,
`evidence_measurements`, `scene_profile`, `model_confidence`,
`confidence_note`, `explanation`, `explanation_lines`, `recommended_action`,
`review_status`, `repeated_count`, `peak_score`, `status`, `created_ts`,
`updated_ts`.

The explanation is built from these values. A 95 s dwell against a 45 s
threshold produces `95.0`, `45.0` and the 50 s difference in the text. A
direction alert uses the measured heading and the learned dominant directions
from the scene baseline, for example `250.0 degrees` against `east`. The
alert type and applicable rule come from the strongest rule, so the label,
observed behaviour and measurement card agree. There is no hardcoded alert
result: when a value is absent, the explanation says it is not asserted.
`evidence_measurements` holds one row per measured value, including the
strongest rule severity from the rule engine.

## Grouping and suppression

- Key: track + zone + behaviour family.
- Continuation window: 15 s. Consecutive elevated observations update the
  open alert (`end_frame`, `duration_s`, `repeated_count`, `peak_score`).
- Cooldown: 30 s. A repeat of the same behaviour after the episode closed but
  inside the cooldown is suppressed as the same incident.
- Different track, different behaviour family, or a repeat after the cooldown
  creates a new alert.
- `finalize()` closes open episodes at the end of a run.

## Classification and confidence

The Normal / Suspicious / Irregular levels are unchanged. Rule severity,
anomaly score, model score and detector confidence stay separate. The record
states: **all scores are bounded anomaly scores, not probabilities**.
`model_confidence.uncertainty` is `1 - detector confidence` when the detector
reported a confidence, else `null`.

## Review

`alert_reviews` stores the human decision separately from the AI payload:
`confirmed`, `false_alert`, `needs_review`, `resolved`, with `note`,
`reviewer` and `updated_ts`. The AI classification, severity and scores are
never overwritten by a review.

Endpoints:

- `GET /api/v1/sessions/{id}/alerts`
- `GET /api/v1/sessions/{id}/alerts/{alert_id}`
- `POST /api/v1/sessions/{id}/alerts/{alert_id}/review`

## Storage

Schema version 5 adds `alert_episodes` and `alert_reviews`, and an `alert_id`
column on `track_events`. The column is added with `ALTER TABLE` only when it
is absent; existing rows are kept.

A re-save of the same session clears its `alert_episodes` and
`anomaly_evidence` rows first, so an alert from an older run cannot linger.
`alert_reviews` is not cleared: a stored review is re-attached to the new
alert when the alert id matches.

## Limits

- No labelled real CCTV footage exists here, so no accuracy figure is claimed.
- A role-based access rule still reports `role_not_verified` without a role
  source; it is never treated as a violation.
- The reviewer field is free text until authentication supplies an identity.
- `camera` currently uses the analysis session id when no separate camera id
  is configured.
