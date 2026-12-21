import { api, describeError } from "../lib/api";
import { useResource } from "../hooks/useResource";
import { PageHeader } from "../components/PageHeader";
import { Panel } from "../components/Panel";
import { StatusPill } from "../components/StatusPill";
import { ErrorState, LoadingRows } from "../components/StateViews";
import { RefreshIcon } from "../components/icons";
import {
  formatBytes,
  formatNumber,
  formatUptime,
} from "../lib/format";

function okTone(ok: boolean): "ok" | "bad" {
  return ok ? "ok" : "bad";
}

function readable(value: string): string {
  return value.replace(/_/g, " ");
}

export function StatusPage() {
  const status = useResource(api.status, { pollMs: 10_000 });
  const data = status.data;

  const refresh = () => status.reload();

  if (status.status === "loading" && !data) {
    return (
      <section className="page">
        <PageHeader
          eyebrow="Operations"
          title="System Status"
          lede="Backend, database, model, processing, cameras, storage and maintenance, measured now."
        />
        <Panel title="Reading status">
          <LoadingRows rows={6} label="Reading system status" />
        </Panel>
      </section>
    );
  }

  if (!data) {
    return (
      <section className="page">
        <PageHeader
          eyebrow="Operations"
          title="System Status"
          lede="Backend, database, model, processing, cameras, storage and maintenance, measured now."
        />
        <Panel title="Status unavailable">
          <ErrorState
            error={status.error}
            onRetry={refresh}
            title="The status endpoint could not be read"
          />
        </Panel>
      </section>
    );
  }

  const { backend, database, model, jobs, cameras, storage, maintenance } =
    data;
  const last = data.last_analysis;
  const diskFree = storage.disk.free_bytes;
  const diskTotal = storage.disk.total_bytes;

  return (
    <section className="page">
      <PageHeader
        eyebrow="Operations"
        title="System Status"
        lede="Every value is measured now. The backend, database, model, processing jobs, camera connectivity, last analysis, failures, storage, backups and security posture in one place."
        aside={
          <div className="row row--actions">
            <StatusPill
              tone={data.overall === "ok" ? "ok" : "warn"}
              size="sm"
              dot
              live
            >
              {data.overall === "ok" ? "operational" : "degraded"}
            </StatusPill>
            <button type="button" className="btn" onClick={refresh}>
              <span className="btn__icon">
                <RefreshIcon width={13} height={13} />
              </span>
              Refresh
            </button>
          </div>
        }
      />

      {status.status === "error" && (
        <div className="alert alert--bad" role="alert">
          <div className="alert__body">
            <p className="alert__title">Refresh failed</p>
            <p className="alert__text">{describeError(status.error)}</p>
          </div>
        </div>
      )}

      <div className="grid grid--split">
        <Panel title="Backend" sub={`environment · ${data.environment}`}>
          <dl className="kv">
            <div>
              <dt>Availability</dt>
              <dd>
                <StatusPill tone={okTone(backend.ok)} size="sm">
                  {backend.ok ? "online" : "offline"}
                </StatusPill>
              </dd>
            </div>
            <div>
              <dt>Version</dt>
              <dd className="mono">{backend.version}</dd>
            </div>
            <div>
              <dt>Uptime</dt>
              <dd className="mono">{formatUptime(backend.uptime_s)}</dd>
            </div>
            <div>
              <dt>Read at</dt>
              <dd className="mono">{data.generated_ts}</dd>
            </div>
          </dl>
        </Panel>

        <Panel title="Database" sub="SQLite on the persistent disk">
          <dl className="kv">
            <div>
              <dt>Availability</dt>
              <dd>
                <StatusPill tone={okTone(database.ok)} size="sm">
                  {database.ok ? "reachable" : "not ready"}
                </StatusPill>
              </dd>
            </div>
            <div>
              <dt>Schema</dt>
              <dd className="mono">
                {database.schema ?? "—"}
                {database.pending && database.pending.length > 0
                  ? ` · ${database.pending.length} pending`
                  : ""}
              </dd>
            </div>
            <div>
              <dt>File</dt>
              <dd className="mono">{database.file}</dd>
            </div>
            <div>
              <dt>Size</dt>
              <dd className="mono">
                {database.bytes !== undefined
                  ? formatBytes(database.bytes)
                  : "—"}
              </dd>
            </div>
            <div>
              <dt>Journal</dt>
              <dd className="mono">{database.journal_mode ?? "—"}</dd>
            </div>
          </dl>
        </Panel>

        <Panel title="Model" sub={model.name}>
          <dl className="kv">
            <div>
              <dt>Readiness</dt>
              <dd>
                <StatusPill tone={okTone(model.ok)} size="sm">
                  {model.available ? "loaded" : "not loaded"}
                </StatusPill>
              </dd>
            </div>
            <div>
              <dt>Backend</dt>
              <dd className="mono">{model.backend}</dd>
            </div>
            <div>
              <dt>Load time</dt>
              <dd className="mono">
                {model.load_ms !== null && model.load_ms !== undefined
                  ? `${formatNumber(model.load_ms, 1)} ms`
                  : "—"}
              </dd>
            </div>
            <div>
              <dt>Input size</dt>
              <dd className="mono">{model.input_size}</dd>
            </div>
          </dl>
          {!model.available && model.error && (
            <p className="hint">{model.error}</p>
          )}
        </Panel>

        <Panel title="Storage" sub="Persistent disk and artifacts">
          <dl className="kv">
            <div>
              <dt>Data directory</dt>
              <dd>
                <StatusPill tone={okTone(storage.ok)} size="sm">
                  {storage.data_dir_writable ? "writable" : "not writable"}
                </StatusPill>
              </dd>
            </div>
            <div>
              <dt>Disk free</dt>
              <dd className="mono">
                {diskFree !== undefined && diskTotal !== undefined
                  ? `${formatBytes(diskFree)} of ${formatBytes(diskTotal)}`
                  : storage.disk.error ?? "—"}
              </dd>
            </div>
            <div>
              <dt>Database</dt>
              <dd className="mono">{formatBytes(storage.database_bytes)}</dd>
            </div>
            <div>
              <dt>Uploads</dt>
              <dd className="mono">
                {formatBytes(storage.uploads.bytes)} ·{" "}
                {formatNumber(storage.uploads.files)} files
              </dd>
            </div>
            <div>
              <dt>Output</dt>
              <dd className="mono">
                {formatBytes(storage.output.bytes)} ·{" "}
                {formatNumber(storage.output.files)} files
              </dd>
            </div>
          </dl>
        </Panel>
      </div>

      <section className="section">
        <Panel
          title="Processing"
          sub={`${jobs.active} active · ${jobs.queued} queued · ${jobs.running} running`}
        >
          {jobs.active_jobs.length === 0 ? (
            <p className="hint">
              No analysis job or capture is active now. Queue limit{" "}
              {jobs.max_queued ?? "—"}; workers {jobs.workers ?? "—"}.
            </p>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Job</th>
                    <th>Session</th>
                    <th>State</th>
                    <th>Stage</th>
                    <th>Processed</th>
                  </tr>
                </thead>
                <tbody>
                  {jobs.active_jobs.map((job) => (
                    <tr key={job.job_id}>
                      <td className="mono">{job.job_id}</td>
                      <td className="mono">{job.session_id}</td>
                      <td>{readable(job.state)}</td>
                      <td>{job.stage}</td>
                      <td className="mono">
                        {formatNumber(job.processed)} frames
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
      </section>

      <div className="grid grid--split">
        <Panel
          title="Last successful analysis"
          sub={last ? last.session : "no completed session"}
        >
          {last ? (
            <dl className="kv">
              <div>
                <dt>Session</dt>
                <dd className="mono">{last.session}</dd>
              </div>
              <div>
                <dt>Source</dt>
                <dd className="mono">{last.source ?? "—"}</dd>
              </div>
              <div>
                <dt>Kind</dt>
                <dd className="mono">{last.kind ?? "—"}</dd>
              </div>
              <div>
                <dt>Frames</dt>
                <dd className="mono">{formatNumber(last.frames)}</dd>
              </div>
              <div>
                <dt>Ended</dt>
                <dd className="mono">{last.ended_ts}</dd>
              </div>
            </dl>
          ) : (
            <p className="hint">
              No completed analysis has been persisted yet. Upload a clip or
              run a sample in Video Studio.
            </p>
          )}
        </Panel>

        <Panel
          title="Processing failures"
          sub={`${jobs.failure_count} failed job${jobs.failure_count === 1 ? "" : "s"} in this process`}
        >
          {jobs.failures.length === 0 ? (
            <p className="hint">No job has failed since the last restart.</p>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Job</th>
                    <th>Code</th>
                    <th>Message</th>
                    <th>Ended</th>
                  </tr>
                </thead>
                <tbody>
                  {jobs.failures.map((failure) => (
                    <tr key={failure.job_id}>
                      <td className="mono">{failure.job_id}</td>
                      <td className="mono">{failure.code ?? "—"}</td>
                      <td>{failure.message ?? "—"}</td>
                      <td className="mono">{failure.ended_ts ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
      </div>

      <section className="section">
        <Panel
          title="Camera connectivity"
          sub={`${cameras.streaming} streaming · ${cameras.processing} processing · ${cameras.total} registered`}
        >
          {!cameras.ok ? (
            <p className="note-line note-line--danger">
              Camera state could not be read: {cameras.error ?? "unknown error"}
            </p>
          ) : cameras.items.length === 0 ? (
            <p className="hint">
              No cameras are registered. A camera shows as streaming only while
              a live or RTSP capture delivers frames.
            </p>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Camera</th>
                    <th>Kind</th>
                    <th>Connection</th>
                    <th>Last session</th>
                  </tr>
                </thead>
                <tbody>
                  {cameras.items.map((camera) => (
                    <tr key={camera.camera_id}>
                      <td>
                        {camera.label || camera.camera_id}
                        <span className="mono dim"> · {camera.camera_id}</span>
                      </td>
                      <td>{camera.kind ?? "—"}</td>
                      <td>
                        <StatusPill
                          tone={
                            camera.connection === "streaming"
                              ? "ok"
                              : camera.connection === "not_configured"
                                ? "bad"
                                : camera.connection === "reconnecting"
                                  ? "warn"
                                  : "neutral"
                          }
                          size="sm"
                        >
                          {readable(camera.connection ?? "unknown")}
                        </StatusPill>
                      </td>
                      <td className="mono">{camera.last_session_ts ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
      </section>

      <div className="grid grid--split">
        <Panel
          title="Backups and maintenance"
          sub={
            maintenance.enabled
              ? `every ${maintenance.interval_hours} h · backup every ${maintenance.backup_interval_hours} h`
              : "scheduled maintenance is off"
          }
        >
          <dl className="kv">
            <div>
              <dt>Latest backup</dt>
              <dd className="mono">
                {maintenance.latest_backup
                  ? maintenance.latest_backup.name
                  : "none yet"}
              </dd>
            </div>
            <div>
              <dt>Backup size</dt>
              <dd className="mono">
                {maintenance.latest_backup
                  ? formatBytes(maintenance.latest_backup.bytes)
                  : "—"}
              </dd>
            </div>
            <div>
              <dt>Copies kept</dt>
              <dd className="mono">
                {maintenance.backup_count} of {maintenance.keep}
              </dd>
            </div>
            <div>
              <dt>Last backup</dt>
              <dd className="mono">{maintenance.last_backup_ts ?? "—"}</dd>
            </div>
            <div>
              <dt>Last maintenance run</dt>
              <dd className="mono">{maintenance.last_run_ts ?? "—"}</dd>
            </div>
            <div>
              <dt>Last error</dt>
              <dd className="mono">{maintenance.last_error ?? "none"}</dd>
            </div>
          </dl>
          <p className="hint">{maintenance.note}</p>
        </Panel>

        <Panel title="Retention" sub="effective policy">
          <dl className="kv">
            <div>
              <dt>Video sessions</dt>
              <dd className="mono">
                {data.retention.sessions_enabled
                  ? `${data.retention.session_retention_days} days`
                  : "keep until deleted"}
              </dd>
            </div>
            <div>
              <dt>Uploaded files</dt>
              <dd className="mono">
                {data.retention.upload_retention_hours} hours
              </dd>
            </div>
            <div>
              <dt>Audit log</dt>
              <dd className="mono">
                {data.retention.audit_retention_days} days
              </dd>
            </div>
          </dl>
          <p className="hint">{data.retention.note}</p>
        </Panel>
      </div>

      <div className="grid grid--split">
        <Panel
          title="Error monitoring"
          sub={`${data.errors.total} error event${data.errors.total === 1 ? "" : "s"} since start`}
        >
          {data.errors.recent.length === 0 ? (
            <p className="hint">No server error has been recorded since start.</p>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>When</th>
                    <th>Request</th>
                    <th>Class</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {data.errors.recent.map((event) => (
                    <tr key={`${event.request_id}-${event.ts}`}>
                      <td className="mono">{event.ts}</td>
                      <td className="mono">
                        {event.method} {event.path}
                      </td>
                      <td className="mono">{event.error_class}</td>
                      <td className="mono">{event.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="hint">{data.errors.note}</p>
        </Panel>

        <Panel title="Security posture" sub="active configuration (no secrets)">
          <dl className="kv">
            <div>
              <dt>HTTPS only</dt>
              <dd className="mono">
                {data.security.https_only ? "enforced" : "not enforced"}
              </dd>
            </div>
            <div>
              <dt>Authentication</dt>
              <dd className="mono">{data.security.auth_mode}</dd>
            </div>
            <div>
              <dt>Session cookie</dt>
              <dd className="mono">
                {data.security.cookie_secure ? "secure" : "not secure"} ·{" "}
                {data.security.cookie_samesite}
              </dd>
            </div>
            <div>
              <dt>CORS origins</dt>
              <dd className="mono">
                {data.security.cors_origins.join(", ") || "—"}
              </dd>
            </div>
            <div>
              <dt>Rate limit</dt>
              <dd className="mono">
                {data.security.rate_limit_per_min}/min API ·{" "}
                {data.security.upload_rate_per_min}/min upload
              </dd>
            </div>
            <div>
              <dt>Upload cap</dt>
              <dd className="mono">{data.security.max_upload_mb} MB</dd>
            </div>
          </dl>
          <p className="hint">{data.security.note}</p>
        </Panel>
      </div>
    </section>
  );
}
