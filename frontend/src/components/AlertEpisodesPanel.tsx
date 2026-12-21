import { useEffect, useState } from "react";
import type { AlertItem, AlertReviewStatus } from "../lib/types";
import { api, describeError } from "../lib/api";
import { useResource } from "../hooks/useResource";
import { formatNumber } from "../lib/format";
import { formatUtc } from "../lib/tracks";
import { EmptyState, ErrorState, LoadingRows } from "./StateViews";
import { LevelBadge } from "./SessionBits";
import { Panel } from "./Panel";
import { Field, SelectField, TextareaField } from "./Field";
import { AnomalyIcon } from "./icons";

const REVIEW_ACTIONS: { status: AlertReviewStatus; label: string }[] = [
  { status: "confirmed", label: "Confirm alert" },
  { status: "false_alert", label: "False alert" },
  { status: "needs_review", label: "Needs review" },
  { status: "resolved", label: "Resolved" },
];

function statusLabel(status: string): string {
  return status.replace(/_/g, " ");
}

/** One alert per ongoing incident: grouped evidence, explanation and review. */
export function AlertEpisodesPanel({ sessionId }: { sessionId: string }) {
  const list = useResource(
    (signal) => api.alerts(sessionId, { limit: 100 }, signal),
    { key: sessionId },
  );
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [status, setStatus] = useState<AlertReviewStatus>("confirmed");
  const [note, setNote] = useState("");
  const [reviewer, setReviewer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setSelectedId(null);
    setNote("");
    setReviewer("");
    setError(null);
  }, [sessionId]);

  useEffect(() => {
    if (selectedId !== null || !list.data?.alerts.length) return;
    setSelectedId(list.data.alerts[0].alert_id);
  }, [list.data, selectedId]);

  const detail = useResource<AlertItem>(
    (signal) => api.alertDetail(sessionId, selectedId as string, signal),
    { enabled: Boolean(selectedId), key: `${sessionId}:${selectedId ?? "none"}` },
  );

  useEffect(() => {
    setNote(detail.data?.review?.note ?? "");
    setReviewer(detail.data?.review?.reviewer ?? "");
    setStatus((detail.data?.review?.status as AlertReviewStatus) ?? "confirmed");
  }, [detail.data]);

  const save = async () => {
    if (!selectedId) return;
    setBusy(true);
    setError(null);
    try {
      await api.reviewAlert(sessionId, selectedId, {
        status,
        note: note.trim() || undefined,
        reviewer: reviewer.trim() || undefined,
      });
      detail.reload();
      list.reload();
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel
      title="Alert episodes"
      sub="One alert per ongoing incident · AI result kept separate from the human review"
      actions={
        list.data ? (
          <span className="tag">{formatNumber(list.data.total)} alerts</span>
        ) : undefined
      }
    >
      {list.status === "error" ? (
        <ErrorState
          compact
          error={list.error}
          onRetry={list.reload}
          title="Alert episodes unavailable"
        />
      ) : !list.data ? (
        <LoadingRows rows={4} label="Loading alert episodes" />
      ) : list.data.alerts.length === 0 ? (
        <EmptyState
          compact
          title="No alerts for this session"
          body="No observation crossed the configured level. A normal run produces no alert, not a placeholder alert."
          glyph={<AnomalyIcon width={17} height={17} />}
        />
      ) : (
        <div className="alert-episodes">
          <ul className="alert-episodes__list">
            {list.data.alerts.map((alert) => (
              <li key={alert.alert_id}>
                <button
                  type="button"
                  className={`alert-episode${alert.alert_id === selectedId ? " is-selected" : ""}`}
                  onClick={() => setSelectedId(alert.alert_id)}
                >
                  <span className="mono">{alert.alert_id}</span>
                  <span className="alert-episode__type">
                    {statusLabel(alert.event_type)}
                  </span>
                  <span className="tag">{alert.severity ?? "—"}</span>
                  <span className="mono">
                    F{alert.start_frame}–{alert.end_frame}
                  </span>
                  <span className="mono">×{alert.repeated_count}</span>
                  <span className="tag">{statusLabel(alert.review_status)}</span>
                </button>
              </li>
            ))}
          </ul>

          {selectedId && detail.status === "error" ? (
            <ErrorState
              error={detail.error}
              onRetry={detail.reload}
              compact
              title="Alert detail unavailable"
            />
          ) : selectedId && !detail.data ? (
            <LoadingRows rows={5} label="Loading alert detail" />
          ) : detail.data ? (
            <div className="alert-detail">
              <div className="event-hero">
                <LevelBadge level={detail.data.classification} />
                <span className="mono">{detail.data.alert_id}</span>
                <span className="mono">
                  {formatUtc(detail.data.start_ts)}
                  {detail.data.end_ts && detail.data.end_ts !== detail.data.start_ts
                    ? ` → ${formatUtc(detail.data.end_ts)}`
                    : ""}
                </span>
                <span className="tag">{detail.data.status}</span>
              </div>

              <div className="event-motion">
                <div>
                  <span className="note__label">Object</span>
                  <p className="mono event-motion__value">
                    {detail.data.object_class ?? "unclassified"} ·{" "}
                    {formatNumber(detail.data.track_id)}
                  </p>
                </div>
                <div>
                  <span className="note__label">Camera</span>
                  <p className="mono event-motion__value">
                    {detail.data.camera ?? "not configured"}
                  </p>
                </div>
                <div>
                  <span className="note__label">Rule</span>
                  <p className="mono event-motion__value">
                    {detail.data.applicable_rule ?? "fused streams only"}
                  </p>
                </div>
                <div>
                  <span className="note__label">AI classification</span>
                  <p className="mono event-motion__value">
                    {detail.data.classification} · {detail.data.anomaly_score ?? "—"}
                  </p>
                </div>
              </div>

              <section className="event-evidence">
                <div className="event-section-head">
                  <span className="note__label">Explanation</span>
                  <span className="tag">{detail.data.event_type}</span>
                </div>
                <ul className="note-list">
                  {detail.data.explanation_lines.map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
                <p className="hint hint--flush">{detail.data.confidence_note}</p>
              </section>

              <section className="event-evidence">
                <div className="event-section-head">
                  <span className="note__label">Evidence measurements</span>
                </div>
                {detail.data.evidence_measurements.length ? (
                  <ul className="rule-list">
                    {detail.data.evidence_measurements.map((item, index) => (
                      <li className="rule-card" key={`${item.type}-${index}`}>
                        <div className="rule-card__head">
                          <span className="mono rule-card__name">{item.type}</span>
                          <span className="tag">{item.source}</span>
                        </div>
                        <p className="rule-card__description mono">
                          measured {item.measured ?? "—"} {item.unit} · expected{" "}
                          {item.expected ?? "not measured"}
                        </p>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="hint hint--flush">No measurement was recorded.</p>
                )}
              </section>

              <section className="event-evidence" aria-labelledby="alert-review-title">
                <div className="event-section-head">
                  <span className="note__label" id="alert-review-title">
                    Human review
                  </span>
                  <span className="tag">
                    {statusLabel(detail.data.review_status)}
                  </span>
                </div>
                <div className="field-grid">
                  <SelectField
                    id="alert-review-decision"
                    label="Decision"
                    value={status}
                    onChange={(event) =>
                      setStatus(event.target.value as AlertReviewStatus)
                    }
                  >
                    {REVIEW_ACTIONS.map((action) => (
                      <option key={action.status} value={action.status}>
                        {action.label}
                      </option>
                    ))}
                  </SelectField>
                  <Field
                    id="alert-review-reviewer"
                    label="Reviewer"
                    value={reviewer}
                    onChange={(event) => setReviewer(event.target.value)}
                    placeholder="operator name or id"
                  />
                </div>
                <TextareaField
                  id="alert-review-note"
                  label="Operator note"
                  rows={2}
                  value={note}
                  onChange={(event) => setNote(event.target.value)}
                />
                <button
                  type="button"
                  className="btn btn--sm"
                  onClick={save}
                  disabled={busy}
                >
                  {busy ? "Saving…" : "Save review"}
                </button>
                {detail.data.review?.updated_ts && (
                  <p className="hint hint--flush">
                    Reviewed {formatUtc(detail.data.review.updated_ts)}
                    {detail.data.review.reviewer
                      ? ` by ${detail.data.review.reviewer}`
                      : ""}
                  </p>
                )}
                {error && <p className="hint hint--warn">{error}</p>}
              </section>
            </div>
          ) : null}
        </div>
      )}
    </Panel>
  );
}
