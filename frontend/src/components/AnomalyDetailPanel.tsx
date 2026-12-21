import { useState } from "react";
import { Link } from "react-router-dom";
import type { ResourceState } from "../hooks/useResource";
import type {
  AnomalyDetail,
  AnomalyItem,
  AnomalyReview,
  ReviewStatus,
  StructuredEvidence,
} from "../lib/types";
import { api, describeError, mediaUrl } from "../lib/api";
import { anomalyTypeLabel } from "../lib/anomalies";
import { formatNumber } from "../lib/format";
import { classLabel, formatTrackId, formatUtc } from "../lib/tracks";
import { EmptyState, ErrorState, LoadingRows } from "./StateViews";
import { LevelBadge } from "./SessionBits";
import { AnomalyIcon, ArrowRightIcon, ImageIcon, TrackIcon } from "./icons";
import { Panel } from "./Panel";

interface AnomalyDetailPanelProps {
  sessionId: string;
  selected: AnomalyItem | null;
  detail: ResourceState<AnomalyDetail>;
}

function trackUrl(sessionId: string, trackId: number, frame?: number): string {
  const params = new URLSearchParams({ session: sessionId, track: String(trackId) });
  if (frame !== undefined) params.set("frame", String(frame));
  return `/tracks?${params.toString()}`;
}

export function AnomalyDetailPanel({
  sessionId,
  selected,
  detail,
}: AnomalyDetailPanelProps) {
  return (
    <div id="anomaly-investigation" className="anomaly-investigation">
      <Panel
        title="Event investigation"
        sub="Persisted event, scores and retained evidence"
        actions={selected ? <span className="tag mono">E{selected.event_id}</span> : undefined}
      >
        {!selected ? (
          <EmptyState
            compact
            title="Select an event"
            body="Choose a ledger row, a timeline mark or a frequency bucket to inspect its rule, model and frame evidence."
            glyph={<AnomalyIcon width={17} height={17} />}
          />
        ) : detail.status === "error" ? (
          <ErrorState
            error={detail.error}
            onRetry={detail.reload}
            compact
            title="Event investigation unavailable"
          />
        ) : !detail.data ? (
          <>
            <div className="event-hero">
              <LevelBadge level={selected.level} />
              <span className="mono">E{selected.event_id}</span>
              <span className="mono">F{selected.frame}</span>
              <span>{formatUtc(selected.ts_utc)}</span>
            </div>
            <LoadingRows rows={7} label={`Loading event ${selected.event_id}`} />
          </>
        ) : (
          <EventBody event={detail.data} sessionId={sessionId} />
        )}
      </Panel>

      {selected && detail.data && (
        <FrameActions sessionId={sessionId} event={detail.data} />
      )}
    </div>
  );
}

/** Camera, video moment, box, path and baseline for one event.
 *
 * Every value is a stored measurement. A preview frame is the nearest
 * retained frame, and the panel says so; a box that was never persisted is
 * null with a reason instead of a guessed rectangle. */
function EventContext({ event }: { event: AnomalyDetail }) {
  const inspection = event.inspection;
  const baseline = event.baseline;
  const video = event.video;
  const box = inspection?.box ?? null;
  return (
    <section className="event-context" aria-label="Camera, moment and baseline">
      <div className="event-context__grid">
        <div className="event-context__cell">
          <span className="note__label">Camera and session</span>
          <p className="mono event-motion__value">
            {event.camera ?? "camera not recorded"}
          </p>
          <p className="mono dim">{video?.session ?? event.session}</p>
          <p className="mono dim">{video?.source_label ?? "source not recorded"}</p>
        </div>
        <div className="event-context__cell">
          <span className="note__label">Video moment</span>
          <p className="mono event-motion__value">
            frame {event.frame}
            {video?.moment_s !== null && video?.moment_s !== undefined
              ? ` · ${video.moment_s.toFixed(2)} s`
              : ""}
          </p>
          <p className="mono dim">{formatUtc(event.ts_utc)}</p>
          <p className="hint">{video?.note}</p>
        </div>
        <div className="event-context__cell">
          <span className="note__label">Bounding box</span>
          {box ? (
            <p className="mono event-motion__value">
              x {box.x} · y {box.y} · w {box.width} · h {box.height}
            </p>
          ) : (
            <p className="hint">{inspection?.box_reason ?? "Box not available."}</p>
          )}
          {box && !box.exact_frame && (
            <p className="hint">
              Measured at frame {box.frame}, the closest stored observation.
            </p>
          )}
        </div>
        <div className="event-context__cell">
          <span className="note__label">Trajectory</span>
          {inspection?.trajectory.available ? (
            <p className="mono event-motion__value">
              {formatNumber(inspection.trajectory.points)} stored points
            </p>
          ) : (
            <p className="hint">No trajectory points were stored for this track.</p>
          )}
        </div>
      </div>

      {inspection?.preview.available && inspection.preview.frame_url ? (
        <figure className="event-context__preview">
          <img
            src={mediaUrl(inspection.preview.frame_url)}
            alt={`Retained frame ${inspection.preview.frame} from this session`}
            loading="lazy"
          />
          <figcaption className="hint">
            Frame {inspection.preview.frame}
            {inspection.preview.distance_frames !== null
              ? ` · ${inspection.preview.distance_frames} frames from the event`
              : ""}
            . {inspection.preview.note}
          </figcaption>
        </figure>
      ) : (
        <p className="hint">
          {inspection?.preview.note ??
            "No preview frame is retained for this session."}
        </p>
      )}

      <div className="event-context__cell event-context__cell--wide">
        <span className="note__label">Normal baseline</span>
        {baseline?.available ? (
          <p className="mono event-motion__value">
            {baseline.ready ? "calibrated" : "calibration not ready"} · p50{" "}
            {baseline.speed_p50_px_s === null ||
            baseline.speed_p50_px_s === undefined
              ? "—"
              : `${baseline.speed_p50_px_s.toFixed(1)} px/s`}{" "}
            · p90{" "}
            {baseline.speed_p90_px_s === null ||
            baseline.speed_p90_px_s === undefined
              ? "—"
              : `${baseline.speed_p90_px_s.toFixed(1)} px/s`}
            {baseline.dominant_directions?.length
              ? ` · flow ${baseline.dominant_directions.join(", ")}`
              : ""}
          </p>
        ) : (
          <p className="hint">{baseline?.reason ?? "No baseline stored."}</p>
        )}
      </div>
    </section>
  );
}

function EventBody({
  event,
  sessionId,
}: {
  event: AnomalyDetail;
  sessionId: string;
}) {
  const evidence = event.evidence;
  const noStructuredEvidence = !evidence.available;
  const retainedNoRules = evidence.available && evidence.rules.length === 0;

  return (
    <div className="event-detail">
      <div className="event-hero">
        <LevelBadge level={event.level} />
        <span className="mono">E{event.event_id}</span>
        <span className="mono">F{event.frame}</span>
        <span>{formatUtc(event.ts_utc)}</span>
        <Link className="event-hero__track mono" to={trackUrl(sessionId, event.track_id)}>
          <TrackIcon width={11} height={11} />
          {formatTrackId(event.track_id)}
        </Link>
      </div>

      <p className="event-explanation">
        {event.summary || "No persisted explanation was recorded for this event."}
      </p>

      <div className="event-score-grid">
        {(
          [
            ["Fused", event.scores.fused],
            ["Rule", event.scores.rule],
            ["ML", event.scores.ml],
            ["Scene", event.scores.scene],
          ] as const
        ).map(([label, value]) => (
          <div className="event-score" key={label}>
            <span className="event-score__label">{label}</span>
            <span className="event-score__value mono">
              {value === null ? "—" : value.toFixed(3)}
            </span>
            <span className="event-score__track" aria-hidden="true">
              <span
                className={`event-score__fill ${label === "Fused" ? "is-fused" : ""}`.trim()}
                style={{ width: value === null ? "0%" : `${Math.max(0, Math.min(1, value)) * 100}%` }}
              />
            </span>
            <span className="event-score__missing">
              {value === null ? "not recorded" : "persisted"}
            </span>
          </div>
        ))}
      </div>

      <div className="event-motion">
        <div>
          <span className="note__label">Event type</span>
          <p className="mono event-motion__value">{anomalyTypeLabel(event)}</p>
        </div>
        <div>
          <span className="note__label">Speed</span>
          <p className="mono event-motion__value">
            {event.motion.speed_px_s === null
              ? "—"
              : `${formatNumber(event.motion.speed_px_s, 1)} px/s`}
          </p>
        </div>
        <div>
          <span className="note__label">Direction</span>
          <p className="mono event-motion__value">
            {event.motion.direction_deg === null
              ? "—"
              : `${formatNumber(event.motion.direction_deg, 1)}°`}
          </p>
        </div>
      </div>

      <EventContext event={event} />

      <section className="event-evidence" aria-labelledby="event-evidence-title">
        <div className="event-section-head">
          <span className="note__label" id="event-evidence-title">
            Structured evidence
          </span>
          <span className={`tag ${noStructuredEvidence ? "tag--warn" : ""}`.trim()}>
            {noStructuredEvidence ? "not retained" : evidence.source}
          </span>
        </div>

        {noStructuredEvidence ? (
          <div className="evidence-state evidence-state--missing">
            <p className="evidence-state__title">Rule-level evidence is missing for this session</p>
            <p className="evidence-state__body">
              The persisted event keeps its explanation and scores, but rule names, per-rule
              severity and ML/scene notes were not written to the database. This is missing
              evidence, not evidence that no rule fired.
            </p>
          </div>
        ) : evidence.rules.length > 0 ? (
          <ul className="rule-list">
            {evidence.rules.map((rule, index) => (
              <li className="rule-card" key={`${rule.rule}-${index}`}>
                <div className="rule-card__head">
                  <span className="mono rule-card__name">{rule.rule}</span>
                  <span className="tag">
                    severity{" "}
                    {typeof rule.severity === "number"
                      ? rule.severity.toFixed(2)
                      : "—"}
                  </span>
                </div>
                <p className="rule-card__description">
                  {rule.description || "No description was recorded for this rule trigger."}
                </p>
              </li>
            ))}
          </ul>
        ) : (
          <p className="hint hint--flush">No rule trigger recorded.</p>
        )}

        {evidence.available && (
          <div className="evidence-notes">
            <div>
              <span className="note__label">ML note</span>
              <p>{evidence.ml_note || "No ML note was recorded for this event."}</p>
            </div>
            <div>
              <span className="note__label">Scene note</span>
              <p>{evidence.scene_note || "No scene note was recorded for this event."}</p>
            </div>
            {(evidence.zone || evidence.zone_dwell_s !== null) && (
              <div>
                <span className="note__label">Zone</span>
                <p>
                  {evidence.zone ?? "Zone unavailable"}
                  {evidence.zone_dwell_s === null
                    ? ""
                    : ` · ${formatNumber(evidence.zone_dwell_s, 2)} s dwell`}
                </p>
              </div>
            )}
          </div>
        )}
        {retainedNoRules && evidence.ml_note === null && evidence.scene_note === null && (
          <p className="hint hint--flush">No rule, ML or scene note recorded.</p>
        )}
      </section>

      {event.structured_evidence && (
        <StructuredEvidenceSection evidence={event.structured_evidence} />
      )}

      <ReviewControls
        sessionId={sessionId}
        eventId={event.event_id}
        initial={event.review ?? null}
      />

      <section className="event-track-context" aria-labelledby="event-track-title">
        <div className="event-section-head">
          <span className="note__label" id="event-track-title">
            Associated track
          </span>
          <span className="tag mono">{formatTrackId(event.track_id)}</span>
        </div>
        {event.track ? (
          <>
            <div className="event-track-facts">
              <span>{formatNumber(event.track.observations)} observations</span>
              <span>{formatNumber(event.track.anomalies)} elevated events</span>
              <span>{event.track.worst_level}</span>
              <span>
                F{event.track.first_frame ?? "—"}–F{event.track.last_frame ?? "—"}
              </span>
              <span>
                {classLabel({
                  class_name: event.track.class_name,
                  color: event.track.color,
                  shape: event.track.shape,
                }) ??
                  `${event.track.color ?? "colour —"} · ${event.track.shape ?? "shape —"}`}
              </span>
            </div>
            <Link className="row-link" to={trackUrl(sessionId, event.track.track_id)}>
              <span>Open {formatTrackId(event.track.track_id)} in Track Explorer</span>
              <ArrowRightIcon width={12} height={12} />
            </Link>
          </>
        ) : (
          <p className="hint hint--flush">
            No track aggregate for {formatTrackId(event.track_id)}.
          </p>
        )}
      </section>

      {event.notes.length > 0 && (
        <div className="event-notes">
          <span className="note__label">Evidence limits</span>
          <ul className="note-list">
            {event.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function StructuredEvidenceSection({
  evidence,
}: {
  evidence: StructuredEvidence;
}) {
  return (
    <section className="event-evidence" aria-labelledby="structured-evidence-title">
      <div className="event-section-head">
        <span className="note__label" id="structured-evidence-title">
          Evidence record
        </span>
        <span className="tag">{evidence.severity}</span>
      </div>
      <p className="event-explanation">{evidence.reason}</p>
      <div className="event-motion">
        <div>
          <span className="note__label">Camera</span>
          <p className="mono event-motion__value">
            {evidence.camera ?? "not recorded"}
          </p>
        </div>
        <div>
          <span className="note__label">Expected baseline</span>
          <p className="mono event-motion__value">
            {evidence.expected.scene_ready
              ? `p90 ${formatNumber(evidence.expected.speed_p90_px_s, 1)} px/s`
              : "scene not calibrated"}
          </p>
        </div>
        <div>
          <span className="note__label">Recommended action</span>
          <p className="event-motion__value">{evidence.recommended_action}</p>
        </div>
      </div>
      {evidence.measurements.length > 0 ? (
        <ul className="rule-list">
          {evidence.measurements.map((item, index) => (
            <li className="rule-card" key={`${item.type}-${index}`}>
              <div className="rule-card__head">
                <span className="mono rule-card__name">{item.type}</span>
                <span className="tag">{item.source}</span>
              </div>
              <p className="rule-card__description mono">
                measured {item.measured ?? "—"} {item.unit}
                {" · expected "}
                {item.expected ?? "not measured"}
                {item.expected === null ? "" : ` ${item.unit}`}
              </p>
            </li>
          ))}
        </ul>
      ) : (
        <p className="hint hint--flush">No measurement was recorded.</p>
      )}
    </section>
  );
}

const REVIEW_LABELS: { status: ReviewStatus; label: string }[] = [
  { status: "confirm", label: "Confirm event" },
  { status: "false_positive", label: "Mark false positive" },
  { status: "needs_review", label: "Needs further review" },
];

function ReviewControls({
  sessionId,
  eventId,
  initial,
}: {
  sessionId: string;
  eventId: number;
  initial: AnomalyReview | null;
}) {
  const [review, setReview] = useState<AnomalyReview | null>(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const setStatus = async (status: ReviewStatus) => {
    setBusy(true);
    setError(null);
    try {
      const result = await api.reviewAnomaly(sessionId, eventId, { status });
      setReview(result.review ?? null);
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="event-evidence" aria-labelledby="review-title">
      <div className="event-section-head">
        <span className="note__label" id="review-title">
          Human review
        </span>
        <span className="tag">{review?.status ?? "unreviewed"}</span>
      </div>
      <div className="event-frame-actions__buttons">
        {REVIEW_LABELS.map((item) => (
          <button
            key={item.status}
            className="btn btn--quiet btn--sm"
            onClick={() => setStatus(item.status)}
            disabled={busy}
          >
            {item.label}
          </button>
        ))}
      </div>
      {review?.updated_ts && (
        <p className="hint hint--flush">
          Reviewed {formatUtc(review.updated_ts)}
          {review.reviewer ? ` by ${review.reviewer}` : ""}
        </p>
      )}
      {error && <p className="hint hint--warn">{error}</p>}
    </section>
  );
}

function FrameActions({
  sessionId,
  event,
}: {
  sessionId: string;
  event: AnomalyDetail;
}) {
  return (
    <div className="event-frame-actions">
      <div>
        <span className="note__label">Frame evidence</span>
        <p>
          {event.frame_info.media_available
            ? `A retained preview for F${event.frame_info.index} is available below.`
            : "No retained preview is available for this frame in the current API process."}
        </p>
      </div>
      <div className="event-frame-actions__buttons">
        <a className="btn btn--quiet btn--sm" href="#anomaly-frame-evidence">
          <span className="btn__icon">
            <ImageIcon width={12} height={12} />
          </span>
          View frame evidence
        </a>
        <Link
          className="btn btn--quiet btn--sm"
          to={trackUrl(sessionId, event.track_id, event.frame)}
        >
          <span className="btn__icon">
            <TrackIcon width={12} height={12} />
          </span>
          Open frame in Track Explorer
        </Link>
      </div>
    </div>
  );
}
