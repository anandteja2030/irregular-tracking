import type { MovementProfile, MovementResponse } from "../lib/types";
import { formatNumber } from "../lib/format";
import { ErrorState, LoadingRows } from "./StateViews";
import { MetricCard, MetricGrid } from "./MetricCard";

interface MovementIntelligenceProps {
  movement: MovementResponse | null;
  status: "idle" | "loading" | "ready" | "error";
  error?: unknown;
  onRetry?: () => void;
}

const FLAG_LABELS: { key: string; label: string }[] = [
  { key: "sudden_stop", label: "Sudden stop" },
  { key: "direction_change", label: "Direction change" },
  { key: "erratic", label: "Erratic movement" },
  { key: "repeated_path", label: "Repeated path" },
  { key: "back_and_forth", label: "Back-and-forth" },
  { key: "circular", label: "Circular movement" },
  { key: "loitering", label: "Loitering" },
  { key: "long_stationary", label: "Long stationary" },
  { key: "proximity", label: "Close proximity" },
  { key: "group_movement", label: "Group movement" },
];

function number(value: number | null | undefined, unit = "", digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${value.toFixed(digits)}${unit ? ` ${unit}` : ""}`;
}

export function MovementIntelligence({ movement, status, error, onRetry }: MovementIntelligenceProps) {
  if (status === "error") {
    return <ErrorState error={error as never} onRetry={onRetry} compact title="Movement profile unavailable" />;
  }
  if (status === "loading" && !movement) {
    return <LoadingRows rows={5} label="Loading movement profile" />;
  }
  if (!movement || !movement.available || !movement.profile) {
    return (
      <p className="hint hint--flush">
        {movement?.reason
          ?? "No movement profile is stored for this track. The session may predate Stage 4 or the track had too few observations."}
      </p>
    );
  }
  return <ProfileBody profile={movement.profile} />;
}

function ProfileBody({ profile }: { profile: MovementProfile }) {
  const kin = profile.kinematics;
  const timing = profile.timestamp;
  const detections = FLAG_LABELS.map((flag) => ({
    ...flag,
    detected: Boolean(profile.flags[flag.key]),
  }));

  return (
    <div className="stack gap-14">
      <MetricGrid columns={3} label="Movement measurements">
        <MetricCard label="Mean speed" value={number(kin.mean_speed)} unit={kin.speed_unit} />
        <MetricCard label="Max speed" value={number(kin.max_speed)} unit={kin.speed_unit} />
        <MetricCard
          label="Max deceleration"
          value={number(kin.max_deceleration)}
          unit={kin.acceleration_unit}
          tone={kin.max_deceleration !== null ? "warn" : undefined}
        />
        <MetricCard label="Longest stationary" value={number(kin.longest_stationary_seconds)} unit="s" />
        <MetricCard label="Samples" value={formatNumber(profile.n_points)} hint={`${number(profile.duration_s, "s", 2)} observed`} />
        <MetricCard label="Object size" value={number(profile.object_size)} hint="px diagonal (median)" />
      </MetricGrid>

      <div className="rows rows--tight">
        <div className="row">
          <span className="row__key">Timestamp source</span>
          <span className="row__value mono">{timing.source}</span>
        </div>
        <div className="row">
          <span className="row__key">Mean frame interval</span>
          <span className="row__value mono">
            {timing.mean_interval_s === null ? "—" : `${timing.mean_interval_s.toFixed(4)} s`}
            {timing.irregular ? ` · irregular, ${timing.long_intervals} long` : " · regular"}
          </span>
        </div>
        <div className="row">
          <span className="row__key">Path / net</span>
          <span className="row__value mono">
            {number(profile.position.path_length, "px")} / {number(profile.position.net_displacement, "px")}
          </span>
        </div>
        <div className="row">
          <span className="row__key">Disappearance</span>
          <span className="row__value mono">
            {profile.disappearance.cause.replaceAll("_", " ")} · evidence {profile.disappearance.evidence_strength.toFixed(2)}
          </span>
        </div>
        <div className="row">
          <span className="row__key">Nearest object</span>
          <span className="row__value mono">
            {profile.proximity.nearest_px === null
              ? "—"
              : `${profile.proximity.nearest_px.toFixed(1)} px · T${profile.proximity.nearest_track_id ?? "—"}`}
          </span>
        </div>
        <div className="row">
          <span className="row__key">Zones</span>
          <span className="row__value mono">
            {profile.zones.entries} entries · {profile.zones.exits} exits
            {profile.zones.current ? ` · now in ${profile.zones.current}` : ""}
          </span>
        </div>
      </div>

      <div className="cluster" role="list" aria-label="Measured movement behaviours">
        {detections.map((flag) => (
          <span key={flag.key} className={`tag${flag.detected ? " tag--ok" : ""}`} role="listitem">
            {flag.label}: {flag.detected ? "measured" : "not measured"}
          </span>
        ))}
      </div>

      <div className="rows rows--tight">
        <div className="row">
          <span className="row__key">Repeated path</span>
          <span className="row__value mono">
            {profile.repeated_path.similar_pairs} similar of {profile.repeated_path.compared_pairs} leg pairs
            {" · "}threshold {profile.repeated_path.threshold_px.toFixed(1)} px
          </span>
        </div>
        <div className="row">
          <span className="row__key">Back-and-forth</span>
          <span className="row__value mono">
            {profile.back_and_forth.reversals} reversals
            {profile.back_and_forth.axis_deg === null ? "" : ` · axis ${profile.back_and_forth.axis_deg.toFixed(0)}°`}
          </span>
        </div>
        <div className="row">
          <span className="row__key">Circular</span>
          <span className="row__value mono">
            {profile.circular.measurable ? "measurable" : "not measurable"}
            {" · "}{profile.circular.total_turn_deg.toFixed(0)}° turn
            {" · "}radius {profile.circular.radius_px.toFixed(1)} px
          </span>
        </div>
        <div className="row">
          <span className="row__key">Erratic</span>
          <span className="row__value mono">
            {profile.erratic.turn_rate_deg_s.toFixed(0)}°/s turn rate · {profile.erratic.reversals} reversals
          </span>
        </div>
        <div className="row">
          <span className="row__key">Loitering</span>
          <span className="row__value mono">
            {profile.loitering.dwell_s.toFixed(1)} s dwell · net {profile.loitering.net_displacement_px.toFixed(1)} px
          </span>
        </div>
      </div>

      {profile.events.sudden_stops.length > 0 && (
        <div className="stack gap-10">
          <span className="mini-label">Sudden stops ({profile.events.sudden_stops.length})</span>
          {profile.events.sudden_stops.slice(-5).map((stop) => (
            <div className="row" key={`${stop.frame}-${stop.ts_s}`}>
              <span className="row__key mono">F{stop.frame}</span>
              <span className="row__value mono">
                {number(Number(stop.from_speed_px_s))} → {number(Number(stop.to_speed_px_s))} px/s
                {" · "}{number(Number(stop.deceleration_px_s2))} px/s²
                {" · "}{number(Number(stop.stationary_s))} s stopped
              </span>
            </div>
          ))}
        </div>
      )}

      {profile.events.direction_changes.length > 0 && (
        <div className="stack gap-10">
          <span className="mini-label">Direction changes ({profile.events.direction_changes.length})</span>
          {profile.events.direction_changes.slice(-5).map((change) => (
            <div className="row" key={`${change.frame}-${change.ts_s}`}>
              <span className="row__key mono">F{change.frame}</span>
              <span className="row__value mono">
                {number(Number(change.from_deg))}° → {number(Number(change.to_deg))}°
                {" · "}{number(Number(change.change_deg))}° change
              </span>
            </div>
          ))}
        </div>
      )}

      <div className="rows rows--tight">
        <div className="row">
          <span className="row__key">Zone transitions</span>
          <span className="row__value mono">
            {profile.zones.transitions.length === 0
              ? "none measured"
              : profile.zones.transitions
                  .slice(-3)
                  .map((transition) => `${transition.from} → ${transition.to} @F${transition.frame}`)
                  .join(" · ")}
          </span>
        </div>
        <div className="row">
          <span className="row__key">Group</span>
          <span className="row__value mono">
            {profile.group.detected
              ? `T${profile.group.members.join(", T")} · ${number(profile.group.duration_s, "s", 2)} · separation ${number(profile.group.mean_separation_px, "px")}`
              : "no sustained co-movement"}
          </span>
        </div>
      </div>

      <div className="stack gap-6">
        <span className="mini-label">Why the track ended</span>
        <ul className="hint hint--flush">
          {profile.disappearance.reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
        <span className="hint hint--flush">
          Possible causes stay listed: {profile.disappearance.possible_causes.map((cause) => cause.replaceAll("_", " ")).join(", ")}.
        </span>
      </div>

      <p className="note-line">
        <span className="dot" />
        {profile.timestamp.note} {profile.proximity.note}
      </p>
      <details>
        <summary className="hint hint--flush">Measurement limits</summary>
        <ul className="hint hint--flush">
          {profile.limits.map((limit) => (
            <li key={limit}>{limit}</li>
          ))}
        </ul>
      </details>
    </div>
  );
}
