import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useResource } from "../hooks/useResource";
import { formatNumber, truncateMiddle } from "../lib/format";
import type { ObservationItem } from "../lib/types";
import { Panel } from "./Panel";
import { MetricCard, MetricGrid } from "./MetricCard";
import { StatusPill } from "./StatusPill";
import { LevelBadge } from "./SessionBits";
import { ErrorState, LoadingRows } from "./StateViews";

function trackUrl(sessionId: string, object: ObservationItem): string {
  const params = new URLSearchParams({
    session: sessionId,
    track: String(object.track_id),
    frame: String(object.frame),
  });
  return `/tracks?${params.toString()}`;
}

/** Answers the dashboard's operational questions from stored measurements. */
export function OperationsBoard({ sessionId }: { sessionId?: string | null }) {
  const operations = useResource(
    (signal) => api.operations(sessionId, signal),
    { key: sessionId ?? "", pollMs: 20_000 },
  );
  const data = operations.data;

  if (operations.status === "loading" && !data) {
    return (
      <Panel title="Operations" sub="Reading cameras and the newest run">
        <LoadingRows rows={5} label="Loading operations" />
      </Panel>
    );
  }
  if (operations.status === "error" && !data) {
    return (
      <Panel title="Operations" sub="Live operational state">
        <ErrorState
          compact
          error={operations.error}
          onRetry={operations.reload}
          title="Operational state unavailable"
        />
      </Panel>
    );
  }
  // A response without the documented blocks is not usable operational state.
  if (!data || !data.cameras || !data.movement || !data.baseline ||
      !Array.isArray(data.objects) || !Array.isArray(data.alerts)) {
    return null;
  }

  const objects = data.objects;
  const alerts = data.alerts;
  const baseline = data.baseline;

  return (
    <Panel
      title="Operations"
      sub="Cameras, current objects and the alerts from the newest run"
      actions={
        <StatusPill tone={data.cameras.streaming > 0 ? "ok" : "neutral"} size="sm">
          {formatNumber(data.cameras.streaming)} streaming
        </StatusPill>
      }
      foot={<span className="hint">{data.notes[0]}</span>}
    >
      <MetricGrid columns={5} label="Operational totals">
        <MetricCard
          label="Cameras"
          value={formatNumber(data.cameras.total)}
          hint={`${formatNumber(data.cameras.streaming)} streaming`}
          tone="accent"
        />
        <MetricCard
          label="Processing"
          value={formatNumber(data.cameras.processing)}
          hint="cameras with active work"
        />
        <MetricCard
          label="Active captures"
          value={formatNumber(data.active.count)}
          hint="jobs, webcam and RTSP"
          tone="accent-2"
        />
        <MetricCard
          label="Objects now"
          value={formatNumber(objects.length)}
          hint="newest observation per track"
        />
        <MetricCard
          label="Alerts"
          value={formatNumber(alerts.length)}
          hint={`${formatNumber(data.movement.unusual_tracks)} unusual tracks`}
          tone={alerts.length > 0 ? "warn" : undefined}
        />
      </MetricGrid>

      <div className="ops-cameras">
        {data.cameras.items.length === 0 ? (
          <p className="hint">
            No cameras are registered. Add one in{" "}
            <Link to="/cameras">Camera Management</Link> and bind it to a scene
            profile.
          </p>
        ) : (
          data.cameras.items.map((camera) => (
            <Link key={camera.camera_id} to="/cameras" className="ops-camera">
              <span className="ops-camera__name">
                {camera.label || camera.camera_id}
              </span>
              <span className="mono dim">
                {camera.kind} · {camera.connection}
              </span>
              <span className="mono dim">
                {camera.calibration_status.replace(/_/g, " ")}
                {camera.calibration_allowed ? "" : " · capped at Suspicious"}
              </span>
            </Link>
          ))
        )}
      </div>

      <div className="ops-columns">
        <div>
          <h3 className="note__label">What each object is doing</h3>
          {objects.length === 0 ? (
            <p className="hint">
              {data.session_id
                ? "The newest session has no stored observations."
                : "No session has been persisted yet. Analyse a clip or a live capture."}
            </p>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Track</th>
                    <th>Class</th>
                    <th>Level</th>
                    <th>Speed</th>
                    <th>Heading</th>
                    <th>Recorded behaviour</th>
                  </tr>
                </thead>
                <tbody>
                  {objects.slice(0, 12).map((object) => (
                    <tr key={`${object.track_id}-${object.frame}`}>
                      <td className="mono">
                        {data.session_id ? (
                          <Link to={trackUrl(data.session_id, object)}>
                            T{object.track_id}
                          </Link>
                        ) : (
                          `T${object.track_id}`
                        )}
                      </td>
                      <td>{object.object_class ?? "not reported"}</td>
                      <td>
                        <LevelBadge level={object.level} />
                      </td>
                      <td className="mono">
                        {object.motion.speed_px_s === null
                          ? "—"
                          : `${object.motion.speed_px_s.toFixed(1)} px/s`}
                      </td>
                      <td className="mono">
                        {object.motion.direction_deg === null
                          ? "—"
                          : `${object.motion.direction_deg.toFixed(0)}°`}
                      </td>
                      <td>{truncateMiddle(object.summary, 90)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div>
          <h3 className="note__label">Alerts and their reasons</h3>
          {alerts.length === 0 ? (
            <p className="hint">No alert episode is stored for this run.</p>
          ) : (
            <ul className="ops-alerts">
              {alerts.map((alert) => (
                <li key={alert.alert_id} className="ops-alert">
                  <div className="ops-alert__head">
                    <LevelBadge level={alert.classification} />
                    <span className="mono">T{alert.track_id}</span>
                    <span className="mono dim">
                      F{alert.start_frame}–{alert.end_frame}
                    </span>
                    <Link
                      className="mono"
                      to={data.session_id
                        ? `/tracks?session=${encodeURIComponent(data.session_id)}&track=${alert.track_id}`
                        : "/tracks"}
                    >
                      inspect
                    </Link>
                  </div>
                  <p className="ops-alert__why">
                    {truncateMiddle(
                      alert.explanation ||
                        alert.evidence_summary ||
                        alert.observed_behavior ||
                        "No explanation stored.",
                      180,
                    )}
                  </p>
                </li>
              ))}
            </ul>
          )}
          <div className="ops-baseline">
            <span className="note__label">Normal baseline</span>
            {baseline.available ? (
              <p className="mono dim">
                {baseline.ready ? "ready" : "not ready"} ·{" "}
                {formatNumber(baseline.samples ?? 0)} samples · p90{" "}
                {baseline.speed_p90_px_s === null ||
                baseline.speed_p90_px_s === undefined
                  ? "—"
                  : `${baseline.speed_p90_px_s.toFixed(1)} px/s`}
                {baseline.dominant_directions?.length
                  ? ` · flow ${baseline.dominant_directions.join(", ")}`
                  : ""}
              </p>
            ) : (
              <p className="hint">{baseline.reason}</p>
            )}
          </div>
        </div>
      </div>
    </Panel>
  );
}
