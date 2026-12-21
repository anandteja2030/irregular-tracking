import { useCallback, useEffect, useMemo, useState } from "react";
import { api, describeError } from "../lib/api";
import type {
  SceneCalibrationStatus,
  SceneProfile,
  SceneTemplate,
  SceneType,
} from "../lib/types";
import { PageHeader } from "../components/PageHeader";
import { Panel } from "../components/Panel";
import {
  CheckField,
  Field,
  FieldGroup,
  SelectField,
  TextareaField,
} from "../components/Field";
import { StatusPill } from "../components/StatusPill";
import { formatNumber } from "../lib/format";

const STATUS_TONE: Record<string, "ok" | "warn" | "bad"> = {
  calibrated: "ok",
  warming_up: "warn",
  not_started: "bad",
  reset: "bad",
  superseded: "warn",
};

function percent(value: number | null | undefined): string {
  return typeof value === "number" ? `${Math.round(value * 100)}%` : "—";
}

function speed(value: number | null | undefined): string {
  return typeof value === "number" ? `${value.toFixed(1)} px/s` : "—";
}

function readable(value: string): string {
  return value.replace(/_/g, " ");
}

/** Parse "speed[,direction]" lines into calibration samples. */
function parseSamples(text: string): {
  samples: { speed_px_s: number; direction_deg?: number | null }[];
  invalid: string[];
} {
  const samples: { speed_px_s: number; direction_deg?: number | null }[] = [];
  const invalid: string[] = [];
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    const [speedText, directionText] = line.split(",").map((part) => part.trim());
    const speedValue = Number(speedText);
    if (!Number.isFinite(speedValue) || speedValue < 0) {
      invalid.push(line);
      continue;
    }
    if (!directionText) {
      samples.push({ speed_px_s: speedValue });
      continue;
    }
    const direction = Number(directionText);
    if (!Number.isFinite(direction) || direction < 0 || direction >= 360) {
      invalid.push(line);
      continue;
    }
    samples.push({ speed_px_s: speedValue, direction_deg: direction });
  }
  return { samples, invalid };
}

export function SceneProfilesPage() {
  const [profiles, setProfiles] = useState<SceneProfile[]>([]);
  const [templates, setTemplates] = useState<SceneTemplate[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [status, setStatus] = useState<SceneCalibrationStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [form, setForm] = useState({
    scene_type: "banking" as SceneType,
    camera_id: "",
    camera_label: "",
    location: "",
    name: "",
  });
  const [warmup, setWarmup] = useState({
    warmup_seconds: "20",
    min_samples: "60",
    min_tracks: "3",
  });
  const [samplesText, setSamplesText] = useState("");
  const [observedSeconds, setObservedSeconds] = useState("10");
  const [importSession, setImportSession] = useState("");
  const [confirmCamera, setConfirmCamera] = useState(false);

  const selected = useMemo(
    () => profiles.find((profile) => profile.profile_id === selectedId) ?? null,
    [profiles, selectedId],
  );

  const loadCalibration = useCallback(async (profileId: string) => {
    try {
      setStatus(await api.sceneCalibration(profileId));
    } catch (caught) {
      setError(describeError(caught));
    }
  }, []);

  const reload = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [list, templateList] = await Promise.all([
        api.sceneProfiles(),
        api.sceneTemplates(),
      ]);
      setProfiles(list.profiles);
      setTemplates(templateList.templates);
      setSelectedId((current) => current ?? list.profiles[0]?.profile_id ?? null);
    } catch (caught) {
      setLoadError(describeError(caught));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  useEffect(() => {
    if (selectedId) void loadCalibration(selectedId);
    else setStatus(null);
  }, [selectedId, loadCalibration]);

  const run = async (label: string, action: () => Promise<string>) => {
    setBusy(label);
    setError(null);
    setNotice(null);
    try {
      const message = await action();
      setNotice(message);
      if (selectedId) await loadCalibration(selectedId);
      return true;
    } catch (caught) {
      setError(describeError(caught));
      return false;
    } finally {
      setBusy(null);
    }
  };

  const createProfile = async () => {
    const created = await run("create", async () => {
      const result = await api.createSceneProfile({
        scene_type: form.scene_type,
        camera_id: form.camera_id.trim(),
        camera_label: form.camera_label.trim(),
        location: form.location.trim(),
        name: form.name.trim() || null,
      });
      setSelectedId(result.profile.profile_id);
      await reload();
      return `Created ${result.profile.name}. Calibration for this camera is separate from every other camera.`;
    });
    if (created) {
      setForm((current) => ({ ...current, camera_id: "", camera_label: "", location: "", name: "" }));
    }
  };

  const calibration = status?.calibration ?? null;
  const gate = status?.gate ?? null;
  const sampleCount = calibration?.sufficiency.samples ?? 0;

  const startCalibration = async () => {
    if (!selectedId) return;
    await run("start", async () => {
      await api.startSceneCalibration(selectedId, {
        warmup_seconds: Number(warmup.warmup_seconds),
        min_samples: Number(warmup.min_samples),
        min_tracks: Number(warmup.min_tracks),
      });
      return "Calibration started. Strong conclusions stay withheld until it is sufficient.";
    });
  };

  const addSamples = async () => {
    if (!selectedId) return;
    const { samples, invalid } = parseSamples(samplesText);
    if (invalid.length) {
      setError(
        `These lines are not a speed[,direction] pair: ${invalid.slice(0, 3).join(" | ")}`,
      );
      return;
    }
    if (!samples.length) {
      setError("Enter at least one measured speed.");
      return;
    }
    await run("samples", async () => {
      const result = await api.addSceneCalibrationSamples(selectedId, {
        samples,
        observed_seconds: Number(observedSeconds) || 0,
      });
      setSamplesText("");
      return `Added ${samples.length} measured samples. Status: ${result.calibration.status}.`;
    });
  };

  const importCalibration = async () => {
    if (!selectedId) return;
    await run("import", async () => {
      const result = await api.importSceneCalibration(selectedId, {
        session_id: importSession.trim(),
        confirm_camera: confirmCamera,
      });
      setConfirmCamera(false);
      return `Calibration imported from ${result.source_session}. Status: ${result.calibration.status}.`;
    });
  };

  return (
    <section className="page">
      <PageHeader
        eyebrow="Camera profiles · calibration"
        title="Scene Profiles"
        lede="Each camera has one profile: the scene it watches, the classes it cares about, its zones, normal movement, speed, dwell and rules. Calibration is measured for that camera only and can never be transferred automatically."
        aside={
          <span className="tag mono">
            {formatNumber(profiles.length)} camera profile{profiles.length === 1 ? "" : "s"}
          </span>
        }
      />

      {loadError && (
        <div className="alert alert--bad" role="alert">
          <div className="alert__body">
            <p className="alert__title">Scene profiles could not be read</p>
            <p className="alert__text">{loadError}</p>
          </div>
        </div>
      )}
      {error && (
        <div className="alert alert--bad" role="alert">
          <div className="alert__body">
            <p className="alert__title">Request failed</p>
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
            title="New camera profile"
            sub="One profile per camera identity."
          >
            <form
              className="form-stack"
              onSubmit={(event) => {
                event.preventDefault();
                if (form.camera_id.trim()) void createProfile();
              }}
            >
              <FieldGroup
                legend="1. Scene template"
                description="The template sets allowed classes, zone types, dwell limits, rules and severity defaults."
                columns={1}
              >
                <SelectField
                  id="profile-scene-type"
                  label="Scene type"
                  value={form.scene_type}
                  onChange={(event) =>
                    setForm((current) => ({
                      ...current,
                      scene_type: event.target.value as SceneType,
                    }))
                  }
                >
                  {templates.map((template) => (
                    <option key={template.id} value={template.id}>
                      {template.name}
                    </option>
                  ))}
                </SelectField>
              </FieldGroup>

              <FieldGroup
                legend="2. Camera details"
                description="Link the profile to one camera and name it for operators."
                columns={2}
              >
                <Field
                  id="profile-camera-id"
                  label="Camera id"
                  value={form.camera_id}
                  onChange={(event) =>
                    setForm((current) => ({ ...current, camera_id: event.target.value }))
                  }
                  placeholder="bank_hall_01"
                  hint="Must match the camera id in Camera Management."
                  mono
                  required
                />
                <Field
                  id="profile-camera-label"
                  label="Camera label"
                  value={form.camera_label}
                  onChange={(event) =>
                    setForm((current) => ({
                      ...current,
                      camera_label: event.target.value,
                    }))
                  }
                  placeholder="Cash hall camera"
                />
                <Field
                  id="profile-location"
                  label="Location"
                  value={form.location}
                  onChange={(event) =>
                    setForm((current) => ({ ...current, location: event.target.value }))
                  }
                  placeholder="Ground floor"
                />
                <Field
                  id="profile-name"
                  label="Scene name (optional)"
                  value={form.name}
                  onChange={(event) =>
                    setForm((current) => ({ ...current, name: event.target.value }))
                  }
                  placeholder="Bank branch - cash hall"
                />
              </FieldGroup>

              <p className="hint">
                The profile starts from the selected template: allowed classes, zone
                types, dwell limits, rules and severity defaults. Movement and speed
                stay unmeasured until this camera is calibrated.
              </p>

              <div className="form-actions">
                <button
                  type="submit"
                  className="btn btn--primary"
                  disabled={busy !== null || !form.camera_id.trim()}
                >
                  {busy === "create" ? "Creating…" : "Create camera profile"}
                </button>
              </div>
            </form>
          </Panel>

          <Panel
            title="Cameras"
            sub={loading ? "Reading profiles…" : `${profiles.length} configured`}
          >
            {profiles.length === 0 && !loading ? (
              <p className="hint">
                No camera profile exists yet. Create one above; it will use the
                chosen scene template.
              </p>
            ) : (
              <ul className="list">
                {profiles.map((profile) => (
                  <li key={profile.profile_id}>
                    <button
                      type="button"
                      className={`list-item ${profile.profile_id === selectedId ? "is-active" : ""}`}
                      onClick={() => setSelectedId(profile.profile_id)}
                    >
                      <span className="list-item__title">{profile.name}</span>
                      <span className="mono dim">
                        {readable(profile.scene_type)} · {profile.camera.camera_id} ·{" "}
                        {profile.zones.length} zones
                      </span>
                      <StatusPill
                        tone={STATUS_TONE[profile.calibration.status] ?? "warn"}
                        size="sm"
                      >
                        {readable(profile.calibration.status)}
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
            <Panel title="Camera profile">
              <p className="hint">
                Select a camera to inspect its configuration and calibration, or
                create one with the form on the left.
              </p>
            </Panel>
          ) : (
            <>
              <Panel
                title={selected.name}
                sub={`${readable(selected.scene_type)} · ${selected.camera.camera_id}`}
                actions={<span className="tag mono">{selected.zones.length} zones</span>}
              >
                <div className="form-stack">
                  <FieldGroup legend="Camera" columns={2}>
                    <dl className="kv">
                      <div>
                        <dt>Camera label</dt>
                        <dd>{selected.camera.label || "—"}</dd>
                      </div>
                      <div>
                        <dt>Location</dt>
                        <dd>{selected.camera.location || "—"}</dd>
                      </div>
                      <div>
                        <dt>Allowed classes</dt>
                        <dd className="mono">
                          {selected.allowed_classes.join(", ") || "—"}
                        </dd>
                      </div>
                    </dl>
                  </FieldGroup>

                  <FieldGroup
                    legend="Learned normal behaviour"
                    description="Measured from calibrated runs of this camera only."
                    columns={2}
                  >
                    <dl className="kv">
                      <div>
                        <dt>Normal directions</dt>
                        <dd className="mono">
                          {selected.movement.normal_directions.length
                            ? selected.movement.normal_directions
                                .map((angle) => `${angle.toFixed(0)}°`)
                                .join(", ")
                            : "not measured yet"}
                        </dd>
                      </div>
                      <div>
                        <dt>Normal speed</dt>
                        <dd className="mono">
                          p10 {speed(selected.speed_distribution.p10)} · p50{" "}
                          {speed(selected.speed_distribution.p50)} · p90{" "}
                          {speed(selected.speed_distribution.p90)}
                        </dd>
                      </div>
                      <div>
                        <dt>Typical dwell</dt>
                        <dd className="mono">
                          {selected.dwell.typical_seconds
                            ? `${selected.dwell.typical_seconds.toFixed(1)} s`
                            : "per zone"}
                        </dd>
                      </div>
                    </dl>
                  </FieldGroup>

                  <FieldGroup legend="Rules and severity" columns={2}>
                    <dl className="kv">
                      <div>
                        <dt>Rules</dt>
                        <dd className="mono">
                          {selected.rules
                            .filter((rule) => rule.enabled)
                            .map((rule) => readable(rule.rule))
                            .join(", ") || "—"}
                        </dd>
                      </div>
                      <div>
                        <dt>Severity defaults</dt>
                        <dd className="mono">
                          {Object.entries(selected.severity_defaults)
                            .map(([key, value]) => `${key}: ${value}`)
                            .join(" · ") || "—"}
                        </dd>
                      </div>
                    </dl>
                  </FieldGroup>

                  {selected.notes.length > 0 && (
                    <ul className="notes">
                      {selected.notes.map((note) => (
                        <li key={note}>{note}</li>
                      ))}
                    </ul>
                  )}
                </div>
              </Panel>

              <Panel
                title="Zones"
                sub="Relative geometry is drawn on the Zone Control surface."
              >
                {selected.zones.length === 0 ? (
                  <p className="hint">This profile has no zones yet.</p>
                ) : (
                  <div className="table-wrap">
                    <table className="table">
                      <thead>
                        <tr>
                          <th>Zone</th>
                          <th>Type</th>
                          <th>Dwell</th>
                          <th>Severity</th>
                          <th>Classes</th>
                        </tr>
                      </thead>
                      <tbody>
                        {selected.zones.map((zone) => (
                          <tr key={zone.zone_id}>
                            <td className="mono">{zone.name}</td>
                            <td>{readable(zone.zone_type)}</td>
                            <td className="mono">
                              {zone.dwell_seconds > 0
                                ? `${zone.dwell_seconds.toFixed(0)} s`
                                : "—"}
                            </td>
                            <td>{zone.severity}</td>
                            <td className="mono">
                              {zone.allowed_classes.join(", ") || "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Panel>

              <Panel
                title="Calibration"
                sub="Measured for this camera only. A reset keeps its history."
                actions={
                  <StatusPill
                    tone={STATUS_TONE[calibration?.status ?? "not_started"] ?? "warn"}
                    size="sm"
                  >
                    {readable(calibration?.status ?? "not started")}
                  </StatusPill>
                }
                foot={
                  gate?.allowed
                    ? "Calibration is sufficient: Irregular conclusions are allowed for this camera."
                    : gate?.note ??
                      "Calibration is insufficient: anomaly conclusions are provisional and capped at Suspicious."
                }
              >
                <div className="form-stack">
                  <FieldGroup
                    legend="How far calibration has come"
                    description="The gate opens only when samples, tracks and observed time are all enough."
                    columns={2}
                  >
                    <div className="metric-grid">
                      <div className="metric">
                        <span className="metric__label">Sufficiency</span>
                        <span className="metric__value mono">
                          {percent(calibration?.sufficiency.score)}
                        </span>
                        <span className="metric__hint">
                          {calibration?.sufficiency.label ?? "insufficient"}
                        </span>
                      </div>
                      <div className="metric">
                        <span className="metric__label">Samples</span>
                        <span className="metric__value mono">
                          {formatNumber(sampleCount)}
                        </span>
                        <span className="metric__hint">
                          of {formatNumber(calibration?.sufficiency.required.min_samples ?? 0)}
                        </span>
                      </div>
                      <div className="metric">
                        <span className="metric__label">Tracks</span>
                        <span className="metric__value mono">
                          {formatNumber(calibration?.sufficiency.tracks ?? 0)}
                        </span>
                        <span className="metric__hint">
                          of {formatNumber(calibration?.sufficiency.required.min_tracks ?? 0)}
                        </span>
                      </div>
                      <div className="metric">
                        <span className="metric__label">Observed</span>
                        <span className="metric__value mono">
                          {typeof calibration?.sufficiency.observed_seconds === "number"
                            ? `${calibration.sufficiency.observed_seconds.toFixed(0)} s`
                            : "—"}
                        </span>
                        <span className="metric__hint">
                          of{" "}
                          {formatNumber(calibration?.sufficiency.required.warmup_seconds ?? 0)} s
                        </span>
                      </div>
                    </div>
                  </FieldGroup>

                  <FieldGroup
                    legend="Warm-up parameters"
                    description="How much measured movement the camera must see before calibration can complete."
                    columns={3}
                  >
                    <Field
                      id="calib-warmup"
                      label="Warm-up seconds"
                      type="number"
                      min={1}
                      value={warmup.warmup_seconds}
                      onChange={(event) =>
                        setWarmup((current) => ({
                          ...current,
                          warmup_seconds: event.target.value,
                        }))
                      }
                      suffix="s"
                      mono
                    />
                    <Field
                      id="calib-min-samples"
                      label="Minimum samples"
                      type="number"
                      min={1}
                      value={warmup.min_samples}
                      onChange={(event) =>
                        setWarmup((current) => ({
                          ...current,
                          min_samples: event.target.value,
                        }))
                      }
                      mono
                    />
                    <Field
                      id="calib-min-tracks"
                      label="Minimum tracks"
                      type="number"
                      min={1}
                      value={warmup.min_tracks}
                      onChange={(event) =>
                        setWarmup((current) => ({
                          ...current,
                          min_tracks: event.target.value,
                        }))
                      }
                      mono
                    />
                  </FieldGroup>

                  <div className="form-actions">
                    <button
                      type="button"
                      className="btn btn--primary btn--sm"
                      onClick={() => void startCalibration()}
                      disabled={busy !== null}
                    >
                      {busy === "start" ? "Starting…" : "Start calibration"}
                    </button>
                    <button
                      type="button"
                      className="btn btn--quiet btn--sm"
                      onClick={() =>
                        void run("complete", async () => {
                          const result = await api.completeSceneCalibration(selected.profile_id);
                          return result.already_complete
                            ? "Calibration was already complete."
                            : "Calibration completed with the measured evidence.";
                        })
                      }
                      disabled={busy !== null || calibration?.status !== "warming_up"}
                    >
                      {busy === "complete" ? "Completing…" : "Complete"}
                    </button>
                    <button
                      type="button"
                      className="btn btn--quiet btn--sm"
                      onClick={() =>
                        void run("reset", async () => {
                          await api.resetSceneCalibration(selected.profile_id, {
                            reason: "reset from the Scene Profiles page",
                          });
                          return "Calibration reset. Earlier versions remain in the history.";
                        })
                      }
                      disabled={busy !== null || !calibration}
                    >
                      {busy === "reset" ? "Resetting…" : "Reset calibration"}
                    </button>
                  </div>

                  {calibration?.speed.p50 !== null &&
                    calibration?.speed.p50 !== undefined && (
                      <p className="hint mono">
                        Measured speeds: p10 {speed(calibration.speed.p10)} · p50{" "}
                        {speed(calibration.speed.p50)} · p90 {speed(calibration.speed.p90)}
                        {calibration.normal_directions.length
                          ? ` · flow ${calibration.normal_directions
                              .map((angle) => `${angle.toFixed(0)}°`)
                              .join(", ")}`
                          : ""}
                      </p>
                    )}

                  <details className="disclosure">
                    <summary>Add measured movement samples</summary>
                    <div className="form-stack">
                      <p className="hint">
                        One line per measured sample: <span className="mono">speed</span> or{" "}
                        <span className="mono">speed,direction</span> in pixels per second and
                        degrees. Only measurements are accepted; the server validates each
                        line.
                      </p>
                      <FieldGroup legend="Measured samples" columns={2}>
                        <TextareaField
                          id="calib-samples"
                          label="Samples"
                          rows={4}
                          value={samplesText}
                          onChange={(event) => setSamplesText(event.target.value)}
                          placeholder={"42,90\n38,95\n51,88"}
                          mono
                        />
                        <Field
                          id="calib-observed"
                          label="Observed seconds"
                          type="number"
                          min={0}
                          value={observedSeconds}
                          onChange={(event) => setObservedSeconds(event.target.value)}
                          suffix="s"
                          mono
                        />
                      </FieldGroup>
                      <div className="form-actions">
                        <button
                          type="button"
                          className="btn btn--quiet btn--sm"
                          onClick={() => void addSamples()}
                          disabled={busy !== null || !samplesText.trim()}
                        >
                          {busy === "samples" ? "Adding…" : "Add samples"}
                        </button>
                      </div>
                    </div>
                  </details>

                  <details className="disclosure">
                    <summary>Import calibration from a stored session</summary>
                    <div className="form-stack">
                      <p className="hint">
                        This is an explicit operator action. Confirm that the session was
                        recorded by this camera; the source session is recorded in the
                        history. Nothing is transferred between cameras automatically.
                      </p>
                      <FieldGroup legend="Source session" columns={1}>
                        <Field
                          id="calib-import-session"
                          label="Session id"
                          value={importSession}
                          onChange={(event) => setImportSession(event.target.value)}
                          placeholder="api_20261214_..."
                          mono
                        />
                        <CheckField
                          id="calib-import-confirm"
                          label="This session was recorded by this camera"
                          checked={confirmCamera}
                          onChange={setConfirmCamera}
                        />
                      </FieldGroup>
                      <div className="form-actions">
                        <button
                          type="button"
                          className="btn btn--quiet btn--sm"
                          onClick={() => void importCalibration()}
                          disabled={busy !== null || !importSession.trim() || !confirmCamera}
                        >
                          {busy === "import" ? "Importing…" : "Import calibration"}
                        </button>
                      </div>
                    </div>
                  </details>
                </div>
              </Panel>

              <Panel title="Calibration history" sub="Every version is retained.">
                {status && status.history.length > 0 ? (
                  <div className="table-wrap">
                    <table className="table">
                      <thead>
                        <tr>
                          <th>Version</th>
                          <th>Status</th>
                          <th>Samples</th>
                          <th>Tracks</th>
                          <th>Sufficiency</th>
                          <th>Source</th>
                          <th>Completed</th>
                        </tr>
                      </thead>
                      <tbody>
                        {status.history.map((item) => (
                          <tr key={item.version}>
                            <td className="mono">v{item.version}</td>
                            <td>{readable(item.status)}</td>
                            <td className="mono">{formatNumber(item.n_samples)}</td>
                            <td className="mono">{formatNumber(item.n_tracks)}</td>
                            <td className="mono">{percent(item.sufficiency)}</td>
                            <td className="mono">{item.source ?? "—"}</td>
                            <td className="mono">{item.completed_ts ?? "—"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="hint">No calibration version exists for this camera yet.</p>
                )}
              </Panel>
            </>
          )}
        </div>
      </div>

      <Panel title="Scene templates" sub="The four required profile types.">
        <div className="grid grid--three">
          {templates.map((template) => (
            <article key={template.id} className="card">
              <h3>{template.name}</h3>
              <p className="hint">{template.description}</p>
              <p className="mono dim">
                {template.zones} zones · {template.allowed_classes.length} classes
              </p>
              <p className="mono dim">rules: {template.rules.map(readable).join(", ")}</p>
            </article>
          ))}
        </div>
      </Panel>
    </section>
  );
}
