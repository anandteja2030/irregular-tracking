import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, describeError } from "../lib/api";
import type { CameraItem, CameraKind, SceneProfile } from "../lib/types";
import { useResource } from "../hooks/useResource";
import { PageHeader } from "../components/PageHeader";
import { Panel } from "../components/Panel";
import {
  CheckField,
  Field,
  FieldGroup,
  SelectField,
} from "../components/Field";
import { StatusPill } from "../components/StatusPill";
import { EmptyState, ErrorState, LoadingRows } from "../components/StateViews";
import { formatNumber } from "../lib/format";

const KINDS: CameraKind[] = ["fixed", "webcam", "rtsp", "file"];

const KIND_HELP: Record<CameraKind, string> = {
  fixed: "A fixed CCTV camera in the building.",
  webcam: "The browser camera used for live tracking.",
  rtsp: "A network video stream reached through a credential alias.",
  file: "A recorded video file analysed as a run.",
};

const CONNECTION_TONE: Record<string, "ok" | "warn" | "bad" | "neutral"> = {
  streaming: "ok",
  idle: "neutral",
  reconnecting: "warn",
  processing: "warn",
  disabled: "neutral",
  not_configured: "bad",
};

function readable(value: string): string {
  return value.replace(/_/g, " ");
}

interface FormState {
  camera_id: string;
  label: string;
  location: string;
  kind: CameraKind;
  scene_profile_id: string;
  credential_ref: string;
  enabled: boolean;
}

const EMPTY_FORM: FormState = {
  camera_id: "",
  label: "",
  location: "",
  kind: "fixed",
  scene_profile_id: "",
  credential_ref: "",
  enabled: true,
};

export function CamerasPage() {
  const cameras = useResource(api.cameras, { pollMs: 15_000 });
  const profiles = useResource(api.sceneProfiles, { pollMs: 30_000 });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const list: CameraItem[] = cameras.data?.cameras ?? [];
  const profileOptions: SceneProfile[] = profiles.data?.profiles ?? [];
  const selected = useMemo(
    () => list.find((camera) => camera.camera_id === selectedId) ?? null,
    [list, selectedId],
  );

  useEffect(() => {
    if (!selected) return;
    setForm({
      camera_id: selected.camera_id,
      label: selected.label ?? "",
      location: selected.location ?? "",
      kind: selected.kind,
      scene_profile_id: selected.scene_profile_id ?? "",
      credential_ref: selected.credential_ref ?? "",
      enabled: selected.enabled,
    });
  }, [selected]);

  const run = useCallback(
    async (label: string, action: () => Promise<string>) => {
      setBusy(label);
      setError(null);
      setNotice(null);
      try {
        setNotice(await action());
        cameras.reload();
      } catch (caught) {
        setError(describeError(caught));
      } finally {
        setBusy(null);
      }
    },
    [cameras],
  );

  const createCamera = () =>
    run("create", async () => {
      const camera = await api.createCamera({
        camera_id: form.camera_id.trim(),
        label: form.label.trim() || null,
        location: form.location.trim() || null,
        kind: form.kind,
        scene_profile_id: form.scene_profile_id || null,
        credential_ref: form.credential_ref.trim() || null,
        enabled: form.enabled,
      });
      setSelectedId(camera.camera.camera_id);
      setForm(EMPTY_FORM);
      return `Created camera ${camera.camera.camera_id}.`;
    });

  const updateCamera = () =>
    run("update", async () => {
      if (!selected) throw new Error("No camera selected.");
      await api.updateCamera(selected.camera_id, {
        label: form.label.trim() || null,
        location: form.location.trim() || null,
        kind: form.kind,
        scene_profile_id: form.scene_profile_id || null,
        credential_ref: form.credential_ref.trim() || null,
        enabled: form.enabled,
      });
      return `Saved ${selected.camera_id}.`;
    });

  const removeCamera = () =>
    run("delete", async () => {
      if (!selected) throw new Error("No camera selected.");
      await api.deleteCamera(selected.camera_id);
      const removed = selected.camera_id;
      setSelectedId(null);
      setForm(EMPTY_FORM);
      return `Deleted ${removed}.`;
    });

  const data = cameras.data;

  return (
    <section className="page">
      <PageHeader
        eyebrow="Camera fleet"
        title="Camera Management"
        lede="Every camera has an identity, an optional scene profile and a measured state. A camera shows as streaming only while a live or RTSP capture delivers frames; a file run never pretends to be a connected camera."
        aside={
          <span className="tag mono">
            {data ? `${data.connected} streaming · ${data.processing} processing` : "reading"}
          </span>
        }
      />

      {error && (
        <div className="alert alert--bad" role="alert">
          <div className="alert__body">
            <p className="alert__title">Camera request failed</p>
            <p className="alert__text">{error}</p>
          </div>
        </div>
      )}
      {notice && (
        <div className="alert alert--ok" role="status">
          <div className="alert__body">
            <p className="alert__title">Updated</p>
            <p className="alert__text">{notice}</p>
          </div>
        </div>
      )}

      <div className="grid grid--split">
        <div className="stack">
          <Panel
            title={selected ? `Edit ${selected.camera_id}` : "Register camera"}
            sub={
              selected
                ? "Change the fields below, then save the camera."
                : "Add a camera to the fleet. You can bind a scene profile now or later."
            }
          >
            <form
              className="form-stack"
              onSubmit={(event) => {
                event.preventDefault();
                if (selected) void updateCamera();
                else void createCamera();
              }}
            >
              <FieldGroup
                legend="1. Identity"
                description="How operators recognise this camera in lists and reports."
                columns={2}
              >
                <Field
                  id="camera-id"
                  label="Camera id"
                  value={form.camera_id}
                  disabled={Boolean(selected)}
                  onChange={(event) =>
                    setForm((current) => ({ ...current, camera_id: event.target.value }))
                  }
                  placeholder="bank_hall_01"
                  hint={
                    selected
                      ? "The camera id cannot be changed after creation."
                      : "Short unique name, for example bank_hall_01."
                  }
                  mono
                  required
                />
                <Field
                  id="camera-label"
                  label="Label"
                  value={form.label}
                  onChange={(event) =>
                    setForm((current) => ({ ...current, label: event.target.value }))
                  }
                  placeholder="Cash hall camera"
                  hint="Human-readable name shown in the console."
                />
                <Field
                  id="camera-location"
                  label="Location"
                  value={form.location}
                  onChange={(event) =>
                    setForm((current) => ({ ...current, location: event.target.value }))
                  }
                  placeholder="Ground floor"
                  hint="Where the camera is installed."
                  className="field--span"
                />
              </FieldGroup>

              <FieldGroup
                legend="2. Source and scene"
                description="How the camera delivers frames and which scene rules it uses."
                columns={2}
              >
                <SelectField
                  id="camera-kind"
                  label="Kind"
                  value={form.kind}
                  onChange={(event) =>
                    setForm((current) => ({
                      ...current,
                      kind: event.target.value as CameraKind,
                    }))
                  }
                  hint={KIND_HELP[form.kind]}
                >
                  {KINDS.map((kind) => (
                    <option key={kind} value={kind}>
                      {kind}
                    </option>
                  ))}
                </SelectField>
                <SelectField
                  id="camera-profile"
                  label="Scene profile"
                  value={form.scene_profile_id}
                  onChange={(event) =>
                    setForm((current) => ({
                      ...current,
                      scene_profile_id: event.target.value,
                    }))
                  }
                  hint="The scene profile applies its zones, classes and calibration to this camera."
                >
                  <option value="">No profile</option>
                  {profileOptions.map((profile) => (
                    <option key={profile.profile_id} value={profile.profile_id}>
                      {profile.name}
                    </option>
                  ))}
                </SelectField>
                <Field
                  id="camera-credential"
                  label="Credential alias"
                  value={form.credential_ref}
                  onChange={(event) =>
                    setForm((current) => ({
                      ...current,
                      credential_ref: event.target.value,
                    }))
                  }
                  placeholder="lobby"
                  hint="Name of a server-side secret. Never enter a URL or a password."
                  mono
                  className="field--span"
                />
                <CheckField
                  id="camera-enabled"
                  label="Camera enabled"
                  hint="Disabled cameras stay in the fleet but do not process new runs."
                  checked={form.enabled}
                  onChange={(checked) =>
                    setForm((current) => ({ ...current, enabled: checked }))
                  }
                  className="field--span"
                />
              </FieldGroup>

              <p className="hint">
                The credential alias names a server-side secret (an environment
                variable or the restricted RTSP secrets file). The database never
                stores the URL, a user name or a password.
              </p>

              <div className="form-actions">
                {selected ? (
                  <>
                    <button
                      type="submit"
                      className="btn btn--primary btn--sm"
                      disabled={busy !== null}
                    >
                      {busy === "update" ? "Saving…" : "Save camera"}
                    </button>
                    <button
                      type="button"
                      className="btn btn--quiet btn--sm"
                      onClick={() => {
                        setSelectedId(null);
                        setForm(EMPTY_FORM);
                      }}
                    >
                      New camera
                    </button>
                    <button
                      type="button"
                      className="btn btn--quiet btn--sm"
                      onClick={() => void removeCamera()}
                      disabled={busy !== null || Boolean(selected.scene_profile_id)}
                      title={
                        selected.scene_profile_id
                          ? "Delete the scene profile first"
                          : "Delete this camera"
                      }
                    >
                      {busy === "delete" ? "Deleting…" : "Delete"}
                    </button>
                  </>
                ) : (
                  <button
                    type="submit"
                    className="btn btn--primary btn--sm"
                    disabled={busy !== null || !form.camera_id.trim()}
                  >
                    {busy === "create" ? "Creating…" : "Register camera"}
                  </button>
                )}
              </div>
            </form>
          </Panel>

          <Panel
            title="Fleet"
            sub={cameras.status === "error" ? "API unreachable" : `${list.length} cameras`}
          >
            {cameras.status === "loading" && !cameras.data ? (
              <LoadingRows rows={4} label="Reading cameras" />
            ) : cameras.status === "error" ? (
              <ErrorState
                compact
                error={cameras.error}
                onRetry={cameras.reload}
                title="Cameras could not be read"
              />
            ) : list.length === 0 ? (
              <EmptyState
                compact
                title="No cameras yet"
                body="Register a camera, then bind it to a scene profile so its calibration applies."
              />
            ) : (
              <ul className="list">
                {list.map((camera) => (
                  <li key={camera.camera_id}>
                    <button
                      type="button"
                      className={`list-item ${camera.camera_id === selectedId ? "is-active" : ""}`}
                      onClick={() => setSelectedId(camera.camera_id)}
                    >
                      <span className="list-item__title">
                        {camera.label || camera.camera_id}
                      </span>
                      <span className="mono dim">
                        {camera.kind} · {camera.camera_id} ·{" "}
                        {camera.profile ? camera.profile.name : "no scene profile"}
                      </span>
                      <StatusPill
                        tone={CONNECTION_TONE[camera.state.connection] ?? "neutral"}
                        size="sm"
                        dot={camera.state.streaming}
                        live={camera.state.streaming}
                      >
                        {readable(camera.state.connection)}
                      </StatusPill>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>

        <div className="stack">
          {!selected ? (
            <Panel title="Camera detail">
              <p className="hint">
                Select a camera from the fleet list to see its scene binding,
                calibration state and current processing. Register a new camera
                with the form on the left.
              </p>
            </Panel>
          ) : (
            <>
              <Panel
                title={selected.label || selected.camera_id}
                sub={`${selected.kind} · ${selected.location || "no location"}`}
                actions={
                  <StatusPill
                    tone={CONNECTION_TONE[selected.state.connection] ?? "neutral"}
                    size="sm"
                    dot={selected.state.streaming}
                    live={selected.state.streaming}
                  >
                    {readable(selected.state.connection)}
                  </StatusPill>
                }
              >
                <FieldGroup
                  legend="Camera summary"
                  description="What this camera is and where it works."
                  columns={2}
                >
                  <dl className="kv">
                    <div>
                      <dt>Scene profile</dt>
                      <dd>
                        {selected.profile ? (
                          <Link to="/scenes">{selected.profile.name}</Link>
                        ) : (
                          "not bound"
                        )}
                      </dd>
                    </div>
                    <div>
                      <dt>Credential alias</dt>
                      <dd className="mono">{selected.credential_ref ?? "—"}</dd>
                    </div>
                    <div>
                      <dt>Credential configured</dt>
                      <dd>
                        {selected.state.credential_configured
                          ? "yes"
                          : selected.state.credential_problem ?? "no alias"}
                      </dd>
                    </div>
                    <div>
                      <dt>Video retention</dt>
                      <dd className="mono">
                        {selected.state.video_retention_days > 0
                          ? `${selected.state.video_retention_days} days`
                          : "keep until deleted"}
                      </dd>
                    </div>
                  </dl>
                </FieldGroup>

                <hr className="form-divider" />

                <FieldGroup
                  legend="Activity now"
                  description="Measured state from the running API."
                  columns={2}
                >
                  <dl className="kv">
                    <div>
                      <dt>Processing now</dt>
                      <dd>{selected.state.processing ? "yes" : "no"}</dd>
                    </div>
                    <div>
                      <dt>Active jobs</dt>
                      <dd className="mono">{formatNumber(selected.state.jobs.length)}</dd>
                    </div>
                    <div>
                      <dt>Live captures</dt>
                      <dd className="mono">
                        {formatNumber(selected.state.live_captures.length)}
                      </dd>
                    </div>
                    <div>
                      <dt>RTSP captures</dt>
                      <dd className="mono">
                        {formatNumber(selected.state.rtsp_captures.length)}
                      </dd>
                    </div>
                  </dl>
                </FieldGroup>

                <hr className="form-divider" />

                <FieldGroup
                  legend="Calibration and history"
                  description="Calibration is measured for this camera only."
                  columns={2}
                >
                  <dl className="kv">
                    <div>
                      <dt>Calibration</dt>
                      <dd className="mono">
                        {readable(selected.calibration.status)}
                        {selected.calibration.sufficiency
                          ? ` · ${Math.round(selected.calibration.sufficiency.score * 100)}%`
                          : ""}
                      </dd>
                    </div>
                    <div>
                      <dt>Conclusion gate</dt>
                      <dd>
                        {selected.calibration.gate?.allowed
                          ? "Irregular conclusions allowed"
                          : "capped at Suspicious until calibrated"}
                      </dd>
                    </div>
                    <div>
                      <dt>Bound sessions</dt>
                      <dd className="mono">{formatNumber(selected.sessions)}</dd>
                    </div>
                    <div>
                      <dt>Last session</dt>
                      <dd className="mono">{selected.last_session_ts ?? "—"}</dd>
                    </div>
                  </dl>
                </FieldGroup>

                <p className="hint">{selected.secret_policy}</p>

                {selected.state.rtsp_captures.length > 0 && (
                  <>
                    <hr className="form-divider" />
                    <FieldGroup legend="RTSP captures" columns={1}>
                      <div className="table-wrap">
                        <table className="table">
                          <thead>
                            <tr>
                              <th>Capture</th>
                              <th>State</th>
                              <th>Connected</th>
                              <th>Frames</th>
                              <th>Read failures</th>
                            </tr>
                          </thead>
                          <tbody>
                            {selected.state.rtsp_captures.map((capture) => (
                              <tr key={capture.rtsp_id}>
                                <td className="mono">{capture.rtsp_id}</td>
                                <td>{capture.state}</td>
                                <td>{capture.connected ? "yes" : "no"}</td>
                                <td className="mono">{formatNumber(capture.frames)}</td>
                                <td className="mono">
                                  {formatNumber(capture.read_failures)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </FieldGroup>
                  </>
                )}
              </Panel>

              <Panel title="Where to work" sub="The rest of the console reads these records.">
                <ul className="notes">
                  <li>
                    <Link to="/scenes">Scene Profiles</Link> configures the zones,
                    classes, movement, speed, dwell and calibration of this camera.
                  </li>
                  <li>
                    <Link to="/video-studio">Video Studio</Link> runs a recorded
                    file or the browser camera under this profile.
                  </li>
                  <li>
                    <Link to="/anomalies">Anomaly Center</Link> shows the alerts
                    and evidence produced for the bound sessions.
                  </li>
                  <li>
                    <Link to="/settings">System Settings</Link> reports retention,
                    database migrations and backup status.
                  </li>
                </ul>
              </Panel>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
