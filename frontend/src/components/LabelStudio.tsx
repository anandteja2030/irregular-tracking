import { useState } from "react";
import { api, describeError } from "../lib/api";
import { useResource } from "../hooks/useResource";
import { classLabel, formatTrackId } from "../lib/tracks";
import { formatNumber } from "../lib/format";
import { EmptyState, ErrorState, LoadingRows } from "./StateViews";
import { LevelBadge } from "./SessionBits";
import { EvaluationIcon } from "./icons";

interface LabelStudioProps {
  sessionId: string;
  /** Called after labels change so the evaluation payload can be re-read. */
  onChanged: () => void;
}

type Busy = number | "clear" | null;

/**
 * Curated labels are written, never inferred. Each action labels every
 * persisted observation of one object; the API matches those rows to
 * predictions and reports the resulting metrics.
 */
export function LabelStudio({ sessionId, onChanged }: LabelStudioProps) {
  const tracks = useResource(
    (signal) => api.tracks(sessionId, { sort: "anomalies", limit: 100 }, signal),
    { key: sessionId },
  );
  const [busy, setBusy] = useState<Busy>(null);
  const [feedback, setFeedback] = useState<{ tone: "ok" | "bad"; message: string } | null>(
    null,
  );

  async function writeLabels(trackIds: number[], label: "Normal" | "Anomaly") {
    setBusy(trackIds.length === 1 ? trackIds[0] : null);
    setFeedback(null);
    try {
      const result = await api.saveLabels(sessionId, { track_ids: trackIds, label });
      setFeedback({
        tone: "ok",
        message: `Stored ${formatNumber(result.saved)} observation labels as ${label}. ${
          result.evaluation.computable
            ? "Agreement scores can now be computed above."
            : result.evaluation.reason ?? "Both classes are needed before metrics are computed."
        }`,
      });
      onChanged();
    } catch (error) {
      setFeedback({ tone: "bad", message: describeError(error) });
    } finally {
      setBusy(null);
    }
  }

  async function clearLabels() {
    setBusy("clear");
    setFeedback(null);
    try {
      const result = await api.clearLabels(sessionId);
      setFeedback({
        tone: "ok",
        message:
          result.cleared === 0
            ? "This session had no stored labels."
            : `Removed ${formatNumber(result.cleared)} stored labels from this session.`,
      });
      onChanged();
    } catch (error) {
      setFeedback({ tone: "bad", message: describeError(error) });
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="label-studio">
      <p className="label-studio__lead">
        Choose the ground truth for a whole object: <strong>Normal</strong> when its behaviour
        in this run is expected, <strong>Anomaly</strong> when the object itself is the anomaly.
        Every persisted observation of that object is stored with the label, and the scores
        above are recomputed from it. Labels are only ever written here, from this choice.
      </p>

      {tracks.status === "error" ? (
        <ErrorState
          error={tracks.error}
          onRetry={tracks.reload}
          compact
          title="Track list unavailable"
        />
      ) : tracks.status === "loading" && !tracks.data ? (
        <LoadingRows rows={4} label="Loading objects to label" />
      ) : (tracks.data?.tracks.length ?? 0) === 0 ? (
        <EmptyState
          compact
          title="No objects to label"
          body="This session has no persisted tracks, so there is nothing to label."
          glyph={<EvaluationIcon width={17} height={17} />}
        />
      ) : (
        <ul className="label-studio__list">
          {(tracks.data?.tracks ?? []).map((track) => {
            const label = classLabel(track.appearance ?? { color: null, shape: null });
            const working = busy === track.track_id;
            return (
              <li className="label-studio__row" key={track.track_id}>
                <span className="label-studio__object">
                  <span className="mono">{formatTrackId(track.track_id)}</span>
                  {label && <span className="label-studio__class">{label}</span>}
                  <span className="label-studio__meta mono">
                    {formatNumber(track.observed.observations)} obs.
                  </span>
                  <LevelBadge level={track.observed.worst_level} />
                </span>
                <span className="label-studio__actions">
                  <button
                    type="button"
                    className="btn btn--quiet btn--sm"
                    disabled={busy !== null}
                    onClick={() => void writeLabels([track.track_id], "Normal")}
                  >
                    {working ? "Saving…" : "Normal"}
                  </button>
                  <button
                    type="button"
                    className="btn btn--quiet btn--sm"
                    disabled={busy !== null}
                    onClick={() => void writeLabels([track.track_id], "Anomaly")}
                  >
                    {working ? "Saving…" : "Anomaly"}
                  </button>
                </span>
              </li>
            );
          })}
        </ul>
      )}

      {feedback && (
        <p className={`label-studio__feedback label-studio__feedback--${feedback.tone}`} role="status">
          {feedback.message}
        </p>
      )}

      <div className="label-studio__foot">
        <button
          type="button"
          className="btn btn--quiet btn--sm"
          disabled={busy !== null}
          onClick={() => void clearLabels()}
        >
          {busy === "clear" ? "Clearing…" : "Clear stored labels"}
        </button>
        <span className="label-studio__hint">
          Clearing removes this session's labels; nothing is relabelled automatically.
        </span>
      </div>
    </div>
  );
}
