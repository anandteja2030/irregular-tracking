import { useMemo, useState } from "react";
import { api, describeError } from "../lib/api";
import { useResource } from "../hooks/useResource";
import type {
  Zone,
  ZoneAccessRule,
  ZoneSeverity,
  ZoneType,
} from "../lib/types";
import { PageHeader } from "../components/PageHeader";
import { Panel } from "../components/Panel";
import { EmptyState, ErrorState, LoadingRows } from "../components/StateViews";
import { formatNumber } from "../lib/format";

const ZONE_TYPES: ZoneType[] = [
  "public",
  "restricted",
  "staff_only",
  "sensitive",
  "entry",
  "exit",
  "monitoring",
  "custom",
];
const ACCESS_RULES: ZoneAccessRule[] = ["none", "class", "role"];
const SEVERITIES: ZoneSeverity[] = [
  "informational",
  "low",
  "medium",
  "high",
  "critical",
];

interface FormState {
  id: string | null;
  name: string;
  camera: string;
  type: ZoneType;
  severity: ZoneSeverity;
  dwell: string;
  cooldown: string;
  accessRule: ZoneAccessRule;
  roles: string;
  geometry: "rect" | "polygon";
  x1: string;
  y1: string;
  x2: string;
  y2: string;
  polygon: string;
  classes: string;
  description: string;
}

const EMPTY: FormState = {
  id: null,
  name: "",
  camera: "",
  type: "monitoring",
  severity: "medium",
  dwell: "3",
  cooldown: "0",
  accessRule: "none",
  roles: "",
  geometry: "rect",
  x1: "0.1",
  y1: "0.1",
  x2: "0.4",
  y2: "0.4",
  polygon: "0.1,0.1; 0.6,0.1; 0.4,0.6",
  classes: "",
  description: "",
};

function parsePolygon(text: string): [number, number][] {
  return text
    .split(";")
    .map((pair) => pair.trim())
    .filter(Boolean)
    .map((pair) => {
      const [x, y] = pair.split(",").map((value) => Number(value.trim()));
      return [x, y] as [number, number];
    });
}

function geometryLabel(zone: Zone): string {
  if (zone.polygon.length > 0) {
    return `polygon · ${zone.polygon.length} points`;
  }
  if (zone.rect) {
    return `rect · ${zone.rect.map((v) => v.toFixed(2)).join(", ")}`;
  }
  return "no geometry";
}

export function ZonesPage() {
  const zones = useResource((signal) => api.zones(signal));
  const [form, setForm] = useState<FormState>(EMPTY);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const editing = form.id !== null;
  const count = zones.data?.count ?? 0;

  const payload = useMemo(() => {
    const body: Record<string, unknown> = {
      name: form.name.trim(),
      camera: form.camera.trim(),
      type: form.type,
      severity: form.severity,
      dwell_seconds: Number(form.dwell),
      cooldown_seconds: Number(form.cooldown),
      access_rule: form.accessRule,
      allowed_classes: form.classes
        .split(",")
        .map((value) => value.trim())
        .filter(Boolean),
      allowed_roles: form.roles
        .split(",")
        .map((value) => value.trim())
        .filter(Boolean),
      description: form.description.trim(),
    };
    if (form.geometry === "polygon") {
      body.polygon = parsePolygon(form.polygon);
    } else {
      body.rect = [
        Number(form.x1),
        Number(form.y1),
        Number(form.x2),
        Number(form.y2),
      ];
    }
    return body;
  }, [form]);

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) =>
    setForm((current) => ({ ...current, [key]: value }));

  const reset = () => {
    setForm(EMPTY);
    setError(null);
    setMessage(null);
  };

  const submit = async () => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      if (editing && form.id) {
        await api.updateZone(form.id, payload);
        setMessage(`Zone ${form.name} updated.`);
      } else {
        await api.createZone(payload);
        setMessage(`Zone ${form.name} created.`);
      }
      setForm(EMPTY);
      zones.reload();
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  };

  const edit = (zone: Zone) => {
    setForm({
      id: zone.id,
      name: zone.name,
      camera: zone.camera,
      type: zone.type,
      severity: zone.severity,
      dwell: String(zone.dwell_seconds),
      cooldown: String(zone.cooldown_seconds),
      accessRule: zone.access_rule,
      roles: zone.allowed_roles.join(", "),
      geometry: zone.polygon.length > 0 ? "polygon" : "rect",
      x1: String(zone.rect?.[0] ?? 0.1),
      y1: String(zone.rect?.[1] ?? 0.1),
      x2: String(zone.rect?.[2] ?? 0.4),
      y2: String(zone.rect?.[3] ?? 0.4),
      polygon: zone.polygon.map(([x, y]) => `${x},${y}`).join("; "),
      classes: zone.allowed_classes.join(", "),
      description: zone.description,
    });
    setMessage(null);
    setError(null);
  };

  const toggle = async (zone: Zone) => {
    setBusy(true);
    setError(null);
    try {
      await api.updateZone(zone.id, { ...zone, enabled: !zone.enabled });
      zones.reload();
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (zone: Zone) => {
    setBusy(true);
    setError(null);
    try {
      await api.deleteZone(zone.id);
      if (form.id === zone.id) setForm(EMPTY);
      zones.reload();
    } catch (cause) {
      setError(describeError(cause));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="page">
      <PageHeader
        eyebrow="Zone control"
        title="Restricted areas and monitored zones"
        lede="Draw a rectangle or polygon in relative coordinates. Each zone carries its own dwell limit, severity and allowed classes. A known class outside the allowed list is not called unauthorized."
        aside={<span className="tag mono">{count} zones</span>}
      />

      <div className="grid grid--split">
        <Panel
          title={editing ? `Edit ${form.name}` : "New zone"}
          sub="Geometry is relative to the frame (0..1)."
          actions={
            editing ? (
              <button className="btn btn--quiet btn--sm" onClick={reset}>
                Cancel edit
              </button>
            ) : undefined
          }
        >
          <div className="form-grid">
            <label className="field">
              <span className="field__label">Zone name</span>
              <input
                className="input"
                value={form.name}
                onChange={(event) => set("name", event.target.value)}
                placeholder="vault_door"
              />
            </label>
            <label className="field">
              <span className="field__label">Zone type</span>
              <select
                className="input"
                value={form.type}
                onChange={(event) => set("type", event.target.value as ZoneType)}
              >
                {ZONE_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {type}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="field__label">Severity</span>
              <select
                className="input"
                value={form.severity}
                onChange={(event) =>
                  set("severity", event.target.value as ZoneSeverity)
                }
              >
                {SEVERITIES.map((severity) => (
                  <option key={severity} value={severity}>
                    {severity}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="field__label">Camera ID</span>
              <input
                className="input"
                value={form.camera}
                onChange={(event) => set("camera", event.target.value)}
                placeholder="empty = every camera"
              />
            </label>
            <label className="field">
              <span className="field__label">Dwell seconds</span>
              <input
                className="input"
                type="number"
                min="0"
                step="0.5"
                value={form.dwell}
                onChange={(event) => set("dwell", event.target.value)}
              />
            </label>
            <label className="field">
              <span className="field__label">Alert cooldown seconds</span>
              <input
                className="input"
                type="number"
                min="0"
                step="1"
                value={form.cooldown}
                onChange={(event) => set("cooldown", event.target.value)}
              />
            </label>
            <label className="field">
              <span className="field__label">Access rule</span>
              <select
                className="input"
                value={form.accessRule}
                onChange={(event) =>
                  set("accessRule", event.target.value as ZoneAccessRule)
                }
              >
                {ACCESS_RULES.map((rule) => (
                  <option key={rule} value={rule}>
                    {rule}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="field__label">Allowed roles</span>
              <input
                className="input"
                value={form.roles}
                onChange={(event) => set("roles", event.target.value)}
                placeholder="staff, guard"
              />
            </label>
            <label className="field">
              <span className="field__label">Geometry</span>
              <select
                className="input"
                value={form.geometry}
                onChange={(event) =>
                  set("geometry", event.target.value as "rect" | "polygon")
                }
              >
                <option value="rect">Rectangle</option>
                <option value="polygon">Polygon</option>
              </select>
            </label>
            <label className="field">
              <span className="field__label">Allowed classes</span>
              <input
                className="input"
                value={form.classes}
                onChange={(event) => set("classes", event.target.value)}
                placeholder="person, suitcase"
              />
            </label>
          </div>

          {form.geometry === "rect" ? (
            <div className="form-grid form-grid--four">
              {(["x1", "y1", "x2", "y2"] as const).map((key) => (
                <label className="field" key={key}>
                  <span className="field__label">{key.toUpperCase()}</span>
                  <input
                    className="input"
                    type="number"
                    min="0"
                    max="1"
                    step="0.01"
                    value={form[key]}
                    onChange={(event) => set(key, event.target.value)}
                  />
                </label>
              ))}
            </div>
          ) : (
            <label className="field">
              <span className="field__label">Polygon points (x,y; x,y; ...)</span>
              <textarea
                className="input"
                rows={3}
                value={form.polygon}
                onChange={(event) => set("polygon", event.target.value)}
              />
            </label>
          )}

          <label className="field">
            <span className="field__label">Description</span>
            <input
              className="input"
              value={form.description}
              onChange={(event) => set("description", event.target.value)}
              placeholder="What this area is used for"
            />
          </label>

          {error && <p className="hint hint--warn">{error}</p>}
          {message && <p className="hint">{message}</p>}

          <div className="form-actions">
            <button
              className="btn btn--primary"
              onClick={submit}
              disabled={busy || !form.name.trim()}
            >
              {busy ? "Saving…" : editing ? "Save zone" : "Create zone"}
            </button>
          </div>
        </Panel>

        <Panel
          title="Configured zones"
          sub="Stored in the analysis database and loaded by the next run."
          actions={
            <button className="btn btn--quiet btn--sm" onClick={zones.reload}>
              Refresh
            </button>
          }
        >
          {zones.status === "error" ? (
            <ErrorState
              error={zones.error}
              onRetry={zones.reload}
              compact
              title="Zones unavailable"
            />
          ) : !zones.data ? (
            <LoadingRows rows={5} label="Loading zones" />
          ) : zones.data.zones.length === 0 ? (
            <EmptyState
              compact
              title="No zones configured"
              body="Create a zone to turn its geometry into entry, exit and dwell events."
            />
          ) : (
            <ul className="zone-list">
              {zones.data.zones.map((zone) => (
                <li className="zone-card" key={zone.id}>
                  <div className="zone-card__head">
                    <span className="mono zone-card__name">{zone.name}</span>
                    <span className={`tag ${zone.enabled ? "" : "tag--warn"}`}>
                      {zone.enabled ? "enabled" : "disabled"}
                    </span>
                    <span className="tag">{zone.type}</span>
                    <span className="tag">{zone.severity}</span>
                  </div>
                  <p className="zone-card__meta mono">
                    {geometryLabel(zone)} · dwell{" "}
                    {formatNumber(zone.dwell_seconds, 1)} s
                    {zone.allowed_classes.length > 0
                      ? ` · classes ${zone.allowed_classes.join(", ")}`
                      : ""}
                  </p>
                  {zone.description && (
                    <p className="zone-card__description">{zone.description}</p>
                  )}
                  <div className="zone-card__actions">
                    <button
                      className="btn btn--quiet btn--sm"
                      onClick={() => edit(zone)}
                    >
                      Edit {zone.name}
                    </button>
                    <button
                      className="btn btn--quiet btn--sm"
                      onClick={() => toggle(zone)}
                      disabled={busy}
                    >
                      {zone.enabled ? "Disable" : "Enable"} {zone.name}
                    </button>
                    <button
                      className="btn btn--quiet btn--sm"
                      onClick={() => remove(zone)}
                      disabled={busy}
                    >
                      Delete {zone.name}
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </section>
  );
}
