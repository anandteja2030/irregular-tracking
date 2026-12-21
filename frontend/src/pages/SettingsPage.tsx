import { useState } from "react";
import { api, describeError } from "../lib/api";
import { useResource } from "../hooks/useResource";
import { useSession } from "../app/SessionProvider";
import type { JobList, PurgedCounts } from "../lib/types";
import { PageHeader } from "../components/PageHeader";
import { Panel } from "../components/Panel";
import { SectionHeader } from "../components/SectionHeader";
import { RefreshIcon } from "../components/icons";
import { formatNumber } from "../lib/format";

interface JobActivity {
  queued: number;
  running: number;
  cancelling: number;
  active: number;
}

interface ArchStep {
  title: string;
  detail: string;
  options?: { label: string; engine: string }[];
}

interface ArchBlock {
  phase: string;
  note: string;
  steps: (ArchStep & { code?: string })[];
}

const ARCHITECTURE: ArchBlock[] = [
  {
    phase: "Ingest",
    note: "browser → API → frames",
    steps: [
      {
        title: "User opens application",
        detail: "The operator loads the console in a browser. Nothing is installed locally.",
      },
      {
        title: "React 19 frontend",
        detail: "Single-page console: dashboard, video studio, sessions, analytics and evaluation.",
      },
      {
        title: "FastAPI backend",
        detail: "Python 3.12 service validates each request, queues the analysis and serves JSON.",
      },
      {
        title: "Video upload / live frames",
        detail: "A stored clip or a live browser capture; frames are normalised to 1280 × 720.",
      },
      {
        title: "OpenCV frame processing",
        detail: "Gaussian blur, BGR → HSV conversion and KNN background subtraction per frame.",
      },
    ],
  },
  {
    phase: "Detect",
    note: "the source type picks the detector",
    steps: [
      {
        title: "Select detector",
        detail: "Both branches return the same candidate list, so tracking downstream is unchanged.",
        options: [
          { label: "Synthetic clip", engine: "HSV + contours" },
          { label: "Real footage / live", engine: "YOLOv4-tiny" },
        ],
      },
      {
        title: "Detections",
        detail:
          "Boxes with class and confidence, or contours with colour and shape; duplicates above IoU 0.35 are dropped.",
      },
    ],
  },
  {
    phase: "Track",
    note: "identity held over time",
    steps: [
      {
        title: "Kalman filter",
        detail: "Constant-velocity prediction and correction for every active track.",
      },
      {
        title: "Hungarian assignment",
        detail: "The gated cost matrix is solved for the best detection-to-track match each frame.",
      },
      {
        title: "Track IDs and trajectories",
        detail: "Stable IDs plus per-frame trajectory points, stored in world coordinates.",
      },
    ],
  },
  {
    phase: "Score",
    note: "three independent evidence streams",
    steps: [
      {
        title: "Movement features",
        detail: "Speed in px/s, dwell time, heading change and zone occupancy per track.",
      },
      {
        title: "Scene calibration",
        detail: "Dominant flow and zone baselines are learned from the session itself.",
      },
      {
        title: "Rules + Isolation Forest + scene score",
        detail:
          "Expert rule signals, an Isolation Forest outlier score and deviation from the scene's dominant flow.",
      },
      {
        title: "Weighted fusion",
        detail: "The three streams combine with configured weights into one bounded score.",
      },
      {
        title: "Normal / Suspicious / Irregular",
        detail:
          "Two thresholds cut the fused score into the three levels the console reports.",
      },
    ],
  },
  {
    phase: "Serve",
    note: "persisted, then read back",
    steps: [
      {
        title: "SQLite persistence",
        detail:
          "Sessions, observations, track summaries, trajectory points and retained artifacts.",
      },
      {
        title: "FastAPI results",
        detail: "Paged REST endpoints for sessions, analytics and evaluation.",
      },
      {
        title: "React dashboard",
        detail: "The console reads the same records back for review, export and reporting.",
      },
    ],
  },
];

let architectureCode = 0;
const ARCHITECTURE_BLOCKS = ARCHITECTURE.map((block) => ({
  ...block,
  steps: block.steps.map((step) => ({
    ...step,
    code: String((architectureCode += 1)).padStart(2, "0"),
  })),
}));

async function loadJobActivity(signal?: AbortSignal): Promise<JobActivity> {
  const [queued, running, cancelling] = await Promise.all([
    api.jobs({ status: "queued", limit: 1 }, signal),
    api.jobs({ status: "running", limit: 1 }, signal),
    api.jobs({ status: "cancellation_requested", limit: 1 }, signal),
  ]);
  const count = (result: JobList) => result.total;
  return {
    queued: count(queued),
    running: count(running),
    cancelling: count(cancelling),
    active: count(queued) + count(running) + count(cancelling),
  };
}

export function SettingsPage() {
  const sessionState = useSession();
  const activity = useResource(loadJobActivity, { pollMs: 15_000 });
  const system = useResource(api.system);

  const [purgeArmed, setPurgeArmed] = useState(false);
  const [purging, setPurging] = useState(false);
  const [purged, setPurged] = useState<PurgedCounts | null>(null);
  const [purgeError, setPurgeError] = useState<string | null>(null);

  const purgeEverything = async () => {
    setPurging(true);
    setPurgeError(null);
    try {
      const result = await api.purgeAll();
      setPurged(result.purged);
      setPurgeArmed(false);
      sessionState.reload();
      activity.reload();
    } catch (error) {
      setPurgeError(describeError(error));
    } finally {
      setPurging(false);
    }
  };

  const refresh = () => {
    sessionState.reload();
    activity.reload();
  };

  const activeJobs = activity.data?.active ?? 0;
  const sessionCount =
    sessionState.status === "ready" ? formatNumber(sessionState.total) : "—";

  return (
    <>
      <PageHeader
        eyebrow="Maintenance"
        title="System Settings"
        lede="One destructive control — erase every record the engine has stored — and the full architecture the console runs on."
        aside={
          <button type="button" className="btn" onClick={refresh}>
            <span className="btn__icon">
              <RefreshIcon width={13} height={13} />
            </span>
            Refresh
          </button>
        }
      />

      <section className="section" aria-labelledby="settings-vault-title">
        <SectionHeader
          id="settings-vault-title"
          title="Data vault"
          meta="irreversible purge"
          description="Analysis records only. Configuration, bundled samples and the engine itself are never touched."
        />

        <Panel
          title="Clear all tracked data"
          sub="sessions · observations · trajectories · previews · uploads · live captures"
          className={purged ? "vault--done" : undefined}
        >
          <div className="vault">
            <p className="quantum-panel-intro">
              This permanently deletes every analysis session, observation row, track summary,
              trajectory point and retained preview frame, together with uploaded videos and
              finished job history. Any running analysis or live capture is cancelled first. There
              is no undo — export what you need before clearing.
            </p>

            <div className="vault__status">
              <div className="vault__count">
                <span>Persisted sessions</span>
                <b>{sessionCount}</b>
              </div>
              <div className="vault__count">
                <span>Active jobs</span>
                <b>{activity.error ? "—" : formatNumber(activeJobs)}</b>
              </div>
              <div className="vault__count">
                <span>Last purge</span>
                <b>{purged ? `${formatNumber(purged.sessions)} sessions` : "never"}</b>
              </div>
            </div>

            {purged && (
              <div className="vault__confirm" role="status">
                <p>
                  Purge complete. Removed {formatNumber(purged.sessions)} sessions ·{" "}
                  {formatNumber(purged.events)} observations · {formatNumber(purged.tracks)} track
                  summaries · {formatNumber(purged.points)} trajectory points ·{" "}
                  {formatNumber(purged.calibration)} calibration snapshots ·{" "}
                  {formatNumber(purged.artifacts)} retained artifact sets ·{" "}
                  {formatNumber(purged.uploads)} uploads.
                </p>
              </div>
            )}

            {purgeError && (
              <p className="note-line note-line--danger" role="alert">
                <span className="dot dot--bad" /> The purge failed: {purgeError}. Nothing is
                reported as cleared unless the API confirmed it.
              </p>
            )}

            {purgeArmed ? (
              <div className="vault__confirm" role="alert">
                <p>
                  Erase every persisted session and all retained media? This cannot be undone.
                </p>
                <div className="row-actions">
                  <button
                    type="button"
                    className="btn btn--danger"
                    onClick={() => void purgeEverything()}
                    disabled={purging}
                  >
                    {purging ? "Purging…" : "Yes, erase everything"}
                  </button>
                  <button
                    type="button"
                    className="btn btn--quiet"
                    onClick={() => setPurgeArmed(false)}
                    disabled={purging}
                  >
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <div className="vault__actions">
                <button
                  type="button"
                  className="btn btn--danger"
                  onClick={() => {
                    setPurgeArmed(true);
                    setPurged(null);
                    setPurgeError(null);
                  }}
                  disabled={purging}
                >
                  Clear all data
                </button>
                <span className="hint">
                  Active analysis jobs are cancelled before anything is deleted.
                </span>
              </div>
            )}
          </div>
        </Panel>
      </section>

      <section className="section" aria-labelledby="settings-architecture-title">
        <SectionHeader
          id="settings-architecture-title"
          title="System architecture"
          meta="end-to-end"
          description="How a frame travels from the browser to a verdict and back to the dashboard. Every stage below runs in this repository."
        />

        <Panel
          title="Detector classes"
          sub="what the model really supports · what this deployment tracks"
          foot={
            <>
              <span className="dot" />
              An uncertain detection keeps its real score and an unknown class. No specialised label is invented.
            </>
          }
        >
          {system.status === "error" ? (
            <p className="note-line note-line--danger">Detector capability is unavailable.</p>
          ) : !system.data?.detector ? (
            <p className="hint hint--flush">Reading detector capability…</p>
          ) : (
            <div className="stack gap-14">
              <div className="rows rows--tight">
                <div className="row">
                  <span className="row__key">Model</span>
                  <span className="row__value mono">{system.data.detector.model}</span>
                </div>
                <div className="row">
                  <span className="row__key">Available</span>
                  <span className="row__value mono">
                    {system.data.detector.available ? "yes" : `no · ${system.data.detector.unavailable_reason ?? "reason not reported"}`}
                  </span>
                </div>
                <div className="row">
                  <span className="row__key">Supported classes</span>
                  <span className="row__value mono">
                    {formatNumber(system.data.detector.supported_classes?.length ?? system.data.detector.classes.length)} from the model file
                  </span>
                </div>
                <div className="row">
                  <span className="row__key">Confidence / uncertain floor</span>
                  <span className="row__value mono">
                    {system.data.detector.confidence} / {system.data.detector.uncertain_confidence ?? "—"}
                  </span>
                </div>
              </div>
              <div className="cluster" aria-label="Tracker allow-list">
                {(system.data.detector.allowed_classes ?? system.data.detector.classes).map((name) => (
                  <span className="tag" key={name}>{name}</span>
                ))}
              </div>
              <p className="hint hint--flush">
                {system.data.detector.classes_note} {system.data.detector.uncertain_note}
              </p>
            </div>
          )}
        </Panel>

        <Panel
          title="Processing pipeline"
          sub="React console → FastAPI → OpenCV → anomaly fusion → SQLite"
        >
          <div className="arch">
            {ARCHITECTURE_BLOCKS.map((block) => (
              <div className="arch__block" key={block.phase}>
                <header className="arch__head">
                  <span className="arch__phase mono">{block.phase}</span>
                  <span className="arch__note">{block.note}</span>
                </header>

                <ol className="arch__list">
                  {block.steps.map((step) => (
                    <li className="arch__step" key={step.title}>
                      <span className="arch__code mono">{step.code}</span>
                      <div>
                        <span className="arch__title">{step.title}</span>
                        <p className="arch__detail">{step.detail}</p>
                        {step.options && (
                          <div className="arch__branch">
                            {step.options.map((option) => (
                              <div className="arch__option" key={option.label}>
                                <span className="arch__option-label">{option.label}</span>
                                <span className="arch__option-engine mono">{option.engine}</span>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    </li>
                  ))}
                </ol>
              </div>
            ))}
          </div>
        </Panel>
      </section>
    </>
  );
}
