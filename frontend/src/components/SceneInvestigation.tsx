import { Link } from "react-router-dom";
import type { ResourceState } from "../hooks/useResource";
import type { SceneResponse, TrackList } from "../lib/types";
import { sceneScoredEvents, type LoadedSceneEvents } from "../lib/scene";
import { formatNumber } from "../lib/format";
import { classLabel, formatTrackId } from "../lib/tracks";

import { LevelBadge } from "./SessionBits";
import { MetricCard, MetricGrid } from "./MetricCard";
import { Panel } from "./Panel";
import { EmptyState, ErrorState, LoadingRows } from "./StateViews";
import { AnomalyIcon, ArrowRightIcon, TrackIcon } from "./icons";

interface SceneInvestigationProps {
  sessionId: string;
  scene: SceneResponse;
  events: ResourceState<LoadedSceneEvents>;
  tracks: ResourceState<TrackList>;
}

function eventUrl(sessionId: string, eventId: number): string {
  return `/anomalies?session=${encodeURIComponent(sessionId)}&event=${eventId}`;
}

function trackUrl(sessionId: string, trackId: number): string {
  return `/tracks?session=${encodeURIComponent(sessionId)}&track=${trackId}`;
}

/** A persisted scene score is bounded 0–1; the meter only visualises it. */
function scoreWidth(score: number | null | undefined): number {
  if (score === null || score === undefined || !Number.isFinite(score)) return 0;
  return Math.max(0, Math.min(100, score * 100));
}

export function SceneInvestigation({
  sessionId,
  scene,
  events,
  tracks,
}: SceneInvestigationProps) {
  const deviations = scene.deviations;
  const scoredEvents = sceneScoredEvents(events.data?.rows ?? []);
  const topEvents = scoredEvents.slice(0, 8);
  const positiveTracks = deviations.top_tracks.filter((track) => track.max_scene_score > 0);
  const eventTotal = events.data?.rows.length ?? 0;
  const trackById = new Map(
    (tracks.data?.tracks ?? []).map((track) => [track.track_id, track]),
  );
  const scoredSamples = deviations.scene_score.samples;
  const shareAbove20 =
    scoredSamples > 0 ? (deviations.above_0_2 / scoredSamples) * 100 : null;
  const shareAbove30 =
    scoredSamples > 0 ? (deviations.above_0_3 / scoredSamples) * 100 : null;

  return (
    <div className="scene-investigation">
      <MetricGrid columns={5} label="Scene deviation metrics" className="scene-deviation-metrics">
        <MetricCard
          label="Scene-scored observations"
          value={formatNumber(deviations.scene_score.samples)}
        />
        <MetricCard
          label="Mean scene score"
          value={formatNumber(deviations.scene_score.mean, 3)}
          meter={deviations.scene_score.mean}
          tone="accent"
        />
        <MetricCard
          label="Max scene score"
          value={formatNumber(deviations.scene_score.max, 3)}
          meter={deviations.scene_score.max}
          tone="warn"
        />
        <MetricCard
          label="Above 0.20 / 0.30"
          value={`${formatNumber(deviations.above_0_2)} / ${formatNumber(
            deviations.above_0_3,
          )}`}
        />
        <MetricCard
          label="Affected tracks"
          value={formatNumber(deviations.affected_tracks)}
          tone="bad"
        />
      </MetricGrid>

      <div className="scene-investigation__grid">
        <Panel
          title="Scene-sensitive events"
          sub="Elevated events with a positive persisted scene score"
          actions={
            events.data && events.data.rows.length > 0 ? (
              <Link
                className="btn btn--quiet btn--sm"
                to={`/anomalies?session=${encodeURIComponent(sessionId)}`}
              >
                Open Anomaly Center
                <span className="btn__icon">
                  <ArrowRightIcon width={11} height={11} />
                </span>
              </Link>
            ) : undefined
          }
          bodyClassName="panel__body--flush"
        >
          {events.status === "error" ? (
            <div className="panel__pad">
              <ErrorState
                error={events.error}
                onRetry={events.reload}
                compact
                title="Scene-sensitive events unavailable"
              />
            </div>
          ) : events.status === "loading" && !events.data ? (
            <div className="panel__pad">
              <LoadingRows rows={6} label="Loading scene-sensitive events" />
            </div>
          ) : topEvents.length > 0 ? (
            <>
              <div className="scene-event-list">
                {topEvents.map((event) => (
                  <Link
                    className={`scene-event-row scene-event-row--${String(
                      event.level,
                    ).toLowerCase()}`}
                    key={event.event_id}
                    to={eventUrl(sessionId, event.event_id)}
                  >
                    <LevelBadge level={event.level} />
                    <span className="scene-event-row__id mono">E{event.event_id}</span>
                    <span className="scene-event-row__frame mono">F{event.frame}</span>
                    <span className="scene-event-row__track mono">
                      {formatTrackId(event.track_id)}
                    </span>
                    <span className="scene-event-row__score mono">
                      <span className="scene-event-row__meter" aria-hidden="true">
                        <span
                          className="scene-event-row__meter-fill"
                          style={{ width: `${scoreWidth(event.scores.scene)}%` }}
                        />
                      </span>
                      scene {event.scores.scene?.toFixed(3)}
                    </span>
                    <span className="scene-event-row__score scene-event-row__score--fused mono">
                      fused {event.scores.fused === null ? "—" : event.scores.fused.toFixed(3)}
                    </span>
                    <ArrowRightIcon width={11} height={11} />
                  </Link>
                ))}
              </div>
            </>
          ) : (
            <div className="panel__pad">
              <EmptyState
                compact
                title={
                  eventTotal === 0
                    ? "No elevated events"
                    : "No scene-scored elevated events"
                }
                body={
                  eventTotal === 0
                    ? "This run has no persisted elevated events, so there is no event-level scene evidence to open."
                    : "Elevated events exist, but none carries a positive persisted scene score. No event is invented to fill the list."
                }
                glyph={<AnomalyIcon width={17} height={17} />}
              />
            </div>
          )}
        </Panel>

        <Panel
          title="Track deviations"
          sub="How unusual each object's scene context looked against this run's baseline"
          actions={
            <span className="tag">
              {formatNumber(positiveTracks.length)} of {formatNumber(deviations.affected_tracks)} objects
            </span>
          }
          bodyClassName="panel__body--flush"
        >
          {tracks.status === "error" ? (
            <div className="panel__pad">
              <ErrorState
                error={tracks.error}
                onRetry={tracks.reload}
                compact
                title="Track context unavailable"
              />
            </div>
          ) : (
            <>
              <div className="dev-explainer">
                <p className="dev-explainer__lead">
                  The <strong>scene score</strong> measures how much the surroundings and appearance
                  around an object differ from this run's calibrated scene baseline. It is not the
                  object's speed or heading, and it is not the fused anomaly score. It runs from{" "}
                  <span className="mono">0</span> (matches the baseline) to{" "}
                  <span className="mono">1</span> (strongly atypical).
                </p>
                <ul className="dev-explainer__rules">
                  <li>
                    <span className="mono">0.20</span> — unusual enough to review. This run has{" "}
                    {formatNumber(deviations.above_0_2)} observations at or above it
                    {shareAbove20 === null ? "" : ` (${shareAbove20.toFixed(1)}% of scored observations)`}.
                  </li>
                  <li>
                    <span className="mono">0.30</span> — a strong scene deviation. This run has{" "}
                    {formatNumber(deviations.above_0_3)} observations at or above it
                    {shareAbove30 === null ? "" : ` (${shareAbove30.toFixed(1)}%)`}.
                  </li>
                  <li>
                    A scene score alone does not make an event Suspicious or Irregular — that verdict
                    comes from the fused score. It is one input to it, so treat this table as context,
                    not a second verdict.
                  </li>
                </ul>
              </div>

              <div className="dev-stats">
                <div className="dev-stat">
                  <span className="dev-stat__label">Scored observations</span>
                  <span className="dev-stat__value mono">{formatNumber(scoredSamples)}</span>
                </div>
                <div className="dev-stat">
                  <span className="dev-stat__label">Mean scene score</span>
                  <span className="dev-stat__value mono">
                    {formatNumber(deviations.scene_score.mean, 3)}
                  </span>
                </div>
                <div className="dev-stat">
                  <span className="dev-stat__label">Peak scene score</span>
                  <span className="dev-stat__value mono">
                    {formatNumber(deviations.scene_score.max, 3)}
                  </span>
                </div>
                <div className="dev-stat">
                  <span className="dev-stat__label">Objects with deviations</span>
                  <span className="dev-stat__value mono">
                    {formatNumber(deviations.affected_tracks)}
                  </span>
                </div>
              </div>

              {positiveTracks.length > 0 ? (
                <div className="dev-table-wrap">
                  <table className="dev-table">
                    <caption className="sr-only">
                      Per-object peak scene deviation and scored observations for the objects
                      with a positive scene score; the fused level is shown only for reference
                    </caption>
                    <thead>
                      <tr>
                        <th scope="col">Object</th>
                        <th scope="col">Peak scene score</th>
                        <th scope="col">Scored obs.</th>
                        <th scope="col">Elevated</th>
                        <th scope="col">Fused level</th>
                        <th scope="col">
                          <span className="sr-only">Open track</span>
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {positiveTracks.map((track) => {
                        const aggregate = trackById.get(track.track_id);
                        const worst = aggregate?.observed.worst_level ?? null;
                        const label = classLabel(
                          aggregate?.appearance ?? { color: null, shape: null },
                        );
                        const elevated = aggregate?.observed.anomalies ?? null;
                        return (
                          <tr key={track.track_id}>
                            <td>
                              <Link className="dev-table__object" to={trackUrl(sessionId, track.track_id)}>
                                <TrackIcon width={12} height={12} />
                                <span className="mono">{formatTrackId(track.track_id)}</span>
                                {label && <span className="dev-table__class">{label}</span>}
                              </Link>
                            </td>
                            <td>
                              <span className="dev-table__score">
                                <span className="dev-meter" aria-hidden="true">
                                  <span
                                    className="dev-meter__fill"
                                    style={{ width: `${scoreWidth(track.max_scene_score)}%` }}
                                  />
                                </span>
                                <span className="mono">{track.max_scene_score.toFixed(3)}</span>
                              </span>
                            </td>
                            <td className="mono">{formatNumber(track.observations)}</td>
                            <td className="mono">
                              {elevated === null ? (
                                <span className="dim">not retained</span>
                              ) : (
                                <>
                                  {formatNumber(elevated)}{" "}
                                  <span className="dim">/ {formatNumber(aggregate?.observed.observations)}</span>
                                </>
                              )}
                            </td>
                            <td>{worst ? <LevelBadge level={worst} /> : <span className="dim">—</span>}</td>
                            <td className="dev-table__open">
                              <Link to={trackUrl(sessionId, track.track_id)} aria-label={`Open track ${track.track_id}`}>
                                <ArrowRightIcon width={11} height={11} />
                              </Link>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                  <p className="dev-table__note">
                    Scene scores only — the per-object explanation and fused verdict live in the
                    Anomaly Center. Showing the {formatNumber(positiveTracks.length)} object
                    {positiveTracks.length === 1 ? "" : "s"} with the highest peak scene score.
                    Open a track for its full observation history.
                  </p>
                </div>
              ) : (
                <div className="panel__pad">
                  <EmptyState
                    compact
                    title="No track deviations"
                    body="No object has a positive persisted scene score in this run, so every observed scene context matched the baseline. The threshold summary above remains available."
                    glyph={<TrackIcon width={17} height={17} />}
                  />
                </div>
              )}
            </>
          )}
        </Panel>
      </div>
    </div>
  );
}
