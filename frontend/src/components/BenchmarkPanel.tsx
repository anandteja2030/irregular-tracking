import { useState } from "react";
import { API_BASE, api, describeError } from "../lib/api";
import { useResource } from "../hooks/useResource";
import { useAuth } from "../app/AuthProvider";
import type { EvaluationRun } from "../lib/types";
import { Panel } from "./Panel";
import { MetricCard, MetricGrid } from "./MetricCard";
import { StatusPill } from "./StatusPill";
import { EmptyState, ErrorState, LoadingRows } from "./StateViews";
import { formatNumber } from "../lib/format";

function metric(value: number | null | undefined, digits = 3): string {
  return value === null || value === undefined ? "n/a" : value.toFixed(digits);
}

function when(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function RunRow({ run }: { run: EvaluationRun }) {
  const detection = run.metrics?.detection;
  const tracking = run.metrics?.tracking;
  const anomaly = run.metrics?.anomaly;
  return (
    <tr>
      <td className="mono">{run.run_id}</td>
      <td>
        {run.dataset_name ?? run.dataset_id}
        <span className="table__sub">{when(run.created_utc)}</span>
      </td>
      <td>
        <StatusPill
          tone={run.independent_validation ? "ok" : "warn"}
          size="sm"
        >
          {run.independent_validation ? "independent test" : "diagnostic"}
        </StatusPill>
      </td>
      <td className="mono">
        {metric(detection?.precision)} / {metric(detection?.recall)} /{" "}
        {metric(detection?.f1)}
      </td>
      <td className="mono">{metric(detection?.mean_average_precision)}</td>
      <td className="mono">
        {metric(tracking?.track_continuity)} · {tracking?.id_switches ?? "—"}
      </td>
      <td className="mono">
        {metric(anomaly?.precision)} / {metric(anomaly?.recall)} /{" "}
        {metric(anomaly?.f1)}
      </td>
      <td className="mono">{metric(anomaly?.roc_auc)}</td>
      <td className="mono">
        {run.videos ?? "—"} clips · {formatNumber(run.frames ?? 0)} frames
      </td>
      <td>
        <a
          className="mono"
          href={`${API_BASE}/evaluation/runs/${encodeURIComponent(run.run_id)}/report`}
          target="_blank"
          rel="noreferrer"
        >
          report
        </a>
      </td>
    </tr>
  );
}

/** Real-world evaluation status. No dataset means NOT YET MEASURED. */
export function BenchmarkPanel() {
  const { can } = useAuth();
  const datasets = useResource(api.evaluationDatasets, { pollMs: 60_000 });
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const data = datasets.data;

  async function run() {
    setBusy(true);
    setFailure(null);
    setNotice(null);
    try {
      const result = await api.runBenchmark({});
      setNotice(`Run ${result.run.run_id} completed.`);
      datasets.reload();
    } catch (cause) {
      setFailure(describeError(cause));
    } finally {
      setBusy(false);
    }
  }

  if (datasets.status === "loading" && !data) {
    return (
      <Panel title="Real-world benchmark" sub="Dataset readiness">
        <LoadingRows rows={3} label="Loading dataset status" />
      </Panel>
    );
  }
  if (datasets.status === "error" && !data) {
    return (
      <Panel title="Real-world benchmark" sub="Dataset readiness">
        <ErrorState
          compact
          error={datasets.error}
          onRetry={datasets.reload}
          title="Dataset status unavailable"
        />
      </Panel>
    );
  }
  if (!data) return null;

  const measured = data.accuracy_status === "MEASURED";
  const testClips = data.by_split?.test ?? 0;
  const canRun = can("evaluation:write") && data.configured && testClips > 0;

  return (
    <Panel
      title="Real-world benchmark"
      sub="Detection, tracking and anomaly accuracy on verified CCTV clips"
      actions={
        <StatusPill tone={measured ? "ok" : "warn"} size="sm">
          {data.accuracy_status}
        </StatusPill>
      }
      foot={<span className="hint">{data.accuracy_reason}</span>}
    >
      {!data.configured || data.videos === 0 ? (
        <EmptyState
          compact
          title={
            data.configured
              ? "No clips in the manifest"
              : "No verified dataset configured"
          }
          body={
            data.configured
              ? "Add verified test-split clips to the manifest, then run the benchmark."
              : "Copy datasets/dataset_manifest.template.json, add real clips and annotations, then run the benchmark."
          }
        />
      ) : (
        <>
          <MetricGrid columns={4} label="Dataset totals">
            <MetricCard
              label="Dataset"
              value={data.dataset?.dataset_id ?? "not configured"}
              hint={data.configured ? "manifest present" : "template only"}
              tone="accent"
            />
            <MetricCard
              label="Clips"
              value={formatNumber(data.videos)}
              hint={`${formatNumber(testClips)} test split`}
            />
            <MetricCard
              label="Stored runs"
              value={formatNumber(data.runs.length)}
              hint="independent runs are marked"
            />
            <MetricCard
              label="Missing files"
              value={formatNumber(data.missing_files.length)}
              hint="video or annotation paths"
              tone={data.missing_files.length > 0 ? "warn" : undefined}
            />
          </MetricGrid>

          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Category</th>
                  <th>Clips</th>
                </tr>
              </thead>
              <tbody>
                {data.categories.map((category) => (
                  <tr key={category.id}>
                    <td>{category.label}</td>
                    <td className="mono">
                      {formatNumber(data.by_category?.[category.id] ?? 0)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {data.missing_files.length > 0 ? (
        <div className="alert alert--warn" role="status">
          <div className="alert__body">
            <span className="alert__title">Manifest files are missing</span>
            <p className="alert__text">
              {data.missing_files.slice(0, 6).join(", ")}
              {data.missing_files.length > 6 ? " …" : ""}
            </p>
          </div>
        </div>
      ) : null}

      <div className="row row--actions">
        <button
          className="btn btn--primary"
          type="button"
          disabled={!canRun || busy}
          onClick={() => void run()}
          title={
            canRun
              ? "Run the pipeline over the test split"
              : "Add a manifest with verified test-split clips first"
          }
        >
          {busy ? "Running benchmark…" : "Run benchmark"}
        </button>
        <a
          className="btn"
          href={`${API_BASE}/evaluation/annotation-instructions`}
          target="_blank"
          rel="noreferrer"
        >
          Annotation instructions
        </a>
        <a
          className="btn"
          href={`${API_BASE}/evaluation/datasets/template`}
          target="_blank"
          rel="noreferrer"
        >
          Manifest template
        </a>
      </div>
      {!canRun ? (
        <p className="hint benchmark-hint">
          Run benchmark needs an administrator role and at least one verified test-split clip.
        </p>
      ) : null}

      {notice ? (
        <div className="alert" role="status">
          <div className="alert__body">
            <span className="alert__title">Benchmark stored</span>
            <p className="alert__text">{notice}</p>
          </div>
        </div>
      ) : null}
      {failure ? (
        <div className="alert alert--bad" role="alert">
          <div className="alert__body">
            <span className="alert__title">Benchmark refused</span>
            <p className="alert__text">{failure}</p>
          </div>
        </div>
      ) : null}

      {data.configured && data.videos > 0 ? (
        data.runs.length === 0 ? (
          <EmptyState
            compact
            title="No evaluation run yet"
            body="Add verified test-split clips, then run the benchmark."
          />
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Run</th>
                  <th>Dataset</th>
                  <th>Split</th>
                  <th>Det P / R / F1</th>
                  <th>mAP</th>
                  <th>Continuity · ID sw.</th>
                  <th>Anom P / R / F1</th>
                  <th>ROC-AUC</th>
                  <th>Scope</th>
                  <th>Report</th>
                </tr>
              </thead>
              <tbody>
                {data.runs.map((run) => (
                  <RunRow key={run.run_id} run={run} />
                ))}
              </tbody>
            </table>
          </div>
        )
      ) : null}
    </Panel>
  );
}
