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
import {
  Field,
  FieldGroup,
  SelectField,
  TextareaField,
} from "../components/Field";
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

const TYPE_HELP: Record<ZoneType, string> = {
  public: "Open area. Usually monitored only for flow and density.",
  restricted: "Only allowed classes or roles may enter.",
  staff_only: "Staff area. Presence of others raises the severity.",
  sensitive: "High-value area, for example a vault door or cash counter.",
  entry: "Doorway or gate used to enter. Entry events are recorded.",
  exit: "Doorway or gate used to leave. Exit events are recorded.",
  monitoring: "General area watched for dwell and movement.",
  custom: "Custom rule set defined by the operator.",
};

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

const VIEW_W = 160;
const VIEW_H = 90;

function toView(points: [number, number][]): string {
  return points
    .map(([x, y]) => `${(x * VIEW_W).toFixed(1)},${(y * VIEW_H).toFixed(1)}`)
    .join(" ");
}

function ZonePreview({
  geometry,
  x1,
  y1,
  x2,
  y2,
  polygon,
}: {
  geometry: "rect" | "polygon";
  x1: string;
  y1: string;
  x2: string;
  y2: string;
  polygon: string;
}) {
  const rectPoints = ([
    [Number(x1), Number(y1)],
    [Number(x2), Number(y1)],
    [Number(x2), Number(y2)],
    [Number(x1), Number(y2)],
  ] as [number, number][]).filter(([x, y]) => Number.isFinite(x) && Number.isFinite(y));
  const polyPoints = parsePolygon(polygon).filter(
    ([x, y]) => Number.isFinite(x) && Number.isFinite(y),
  );
  const shape = geometry === "polygon" ? polyPoints : rectPoints;

  return (
    <div className="zone-preview">
      <svg
        className="zone-preview__frame"
        viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
        role="img"
        aria-label="Zone position preview inside the camera frame"
      >
        <rect
          x="0"
          y="0"
          width={VIEW_W}
          height={VIEW_H}
          fill="none"
          stroke="rgba(255,255,255,0.12)"
          strokeWidth="1"
        />
        <line
          x1={VIEW_W / 2}
          y1="0"
          x2={VIEW_W / 2}
          y2={VIEW_H}
          stroke="rgba(255,255,255,0.06)"
          strokeWidth="1"
        />
        <line
          x1="0"
          y1={VIEW_H / 2}
          x2={VIEW_W}
          y2={VIEW_H / 2}
          stroke="rgba(255,255,255,0.06)"
          strokeWidth="1"
        />
        {shape.length >= 3 ? (
          <polygon
            points={toView(shape)}
            fill="rgba(79,227,255,0.16)"
            stroke="#4fe3ff"
            strokeWidth="1.5"
          />
        ) : (
          <text
            x={VIEW_W / 2}
            y={VIEW_H / 2}
            textAnchor="middle"
            fill="rgba(255,255,255,0.4)"
            fontSize="8"
          >
            Enter valid coordinates to see the zone
          </text>
        )}
      </svg>
      <span className="hint">
        Preview of the zone inside the camera frame. 0,0 is the top-left corner
        and 1,1 is the bottom-right corner.
      </span>
    </div>
  );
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
          sub={
            editing
              ? "Change the fields below, then save the zone."
              : "Define where the zone is, what it means and how it should alert."
          }
          actions={
            editing ? (
              <button className="btn btn--quiet btn--sm" onClick={reset}>
                Cancel edit
              </button>
            ) : undefined
          }
        >
          <form
            className="form-stack"
            onSubmit={(event) => {
              event.preventDefault();
              void submit();
            }}
          >
            <FieldGroup
              legend="1. Identity"
              description="Give the zone a clear name and say which camera it belongs to."
              columns={2}
            >
              <Field
                id="zone-name"
                label="Zone name"
                value={form.name}
                onChange={(event) => set("name", event.target.value)}
                placeholder="vault_door"
                required
              />
              <Field
                id="zone-camera"
                label="Camera ID"
                value={form.camera}
                onChange={(event) => set("camera", event.target.value)}
                placeholder="bank_hall_01"
                hint="Leave empty to apply this zone to every camera."
                mono
              />
              <Field
                id="zone-description"
                label="Description"
                value={form.description}
                onChange={(event) => set("description", event.target.value)}
                placeholder="What this area is used for"
                className="field--span"
              />
            </FieldGroup>

            <FieldGroup
              legend="2. Behaviour"
              description="Set the zone type, how serious a violation is and how long a person may stay."
              columns={2}
            >
              <SelectField
                id="zone-type"
                label="Zone type"
                value={form.type}
                onChange={(event) => set("type", event.target.value as ZoneType)}
                hint={TYPE_HELP[form.type]}
              >
                {ZONE_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {type}
                  </option>
                ))}
              </SelectField>
              <SelectField
                id="zone-severity"
                label="Severity"
                value={form.severity}
                onChange={(event) =>
                  set("severity", event.target.value as ZoneSeverity)
                }
                hint="Severity used when this zone raises an alert."
              >
                {SEVERITIES.map((severity) => (
                  <option key={severity} value={severity}>
                    {severity}
                  </option>
                ))}
              </SelectField>
              <Field
                id="zone-dwell"
                label="Dwell seconds"
                type="number"
                min="0"
                step="0.5"
                value={form.dwell}
                onChange={(event) => set("dwell", event.target.value)}
                suffix="s"
                hint="How long a track may stay inside before a dwell alert."
              />
              <Field
                id="zone-cooldown"
                label="Alert cooldown seconds"
                type="number"
                min="0"
                step="1"
                value={form.cooldown}
                onChange={(event) => set("cooldown", event.target.value)}
                suffix="s"
                hint="Minimum time between repeated alerts for this zone."
              />
            </FieldGroup>

            <FieldGroup
              legend="3. Access rules"
              description="Access rules only describe who is allowed. They do not hide the detection."
              columns={2}
            >
              <SelectField
                id="zone-access-rule"
                label="Access rule"
                value={form.accessRule}
                onChange={(event) =>
                  set("accessRule", event.target.value as ZoneAccessRule)
                }
                hint="none: no access check. class: check the object class. role: check the person role."
              >
                {ACCESS_RULES.map((rule) => (
                  <option key={rule} value={rule}>
                    {rule}
                  </option>
                ))}
              </SelectField>
              <Field
                id="zone-classes"
                label="Allowed classes"
                value={form.classes}
                onChange={(event) => set("classes", event.target.value)}
                placeholder="person, suitcase"
                hint="Comma-separated list, for example person, suitcase."
              />
              <Field
                id="zone-roles"
                label="Allowed roles"
                value={form.roles}
                onChange={(event) => set("roles", event.target.value)}
                placeholder="staff, guard"
                hint="Comma-separated list, for example staff, guard."
              />
            </FieldGroup>

            <FieldGroup
              legend="4. Geometry"
              description="Coordinates are relative to the frame, from 0 to 1."
              columns={1}
            >
              <SelectField
                id="zone-geometry"
                label="Geometry"
                value={form.geometry}
                onChange={(event) =>
                  set("geometry", event.target.value as "rect" | "polygon")
                }
              >
                <option value="rect">Rectangle</option>
                <option value="polygon">Polygon</option>
              </SelectField>
              {form.geometry === "rect" ? (
                <FieldGroup
                  legend="Rectangle corners"
                  description="x1, y1 is the top-left corner and x2, y2 is the bottom-right corner."
                  columns={4}
                >
                  {(["x1", "y1", "x2", "y2"] as const).map((key) => (
                    <Field
                      key={key}
                      id={`zone-${key}`}
                      label={key.toUpperCase()}
                      type="number"
                      min="0"
                      max="1"
                      step="0.01"
                      value={form[key]}
                      onChange={(event) => set(key, event.target.value)}
                      mono
                    />
                  ))}
                </FieldGroup>
              ) : (
                <TextareaField
                  id="zone-polygon"
                  label="Polygon points (x,y; x,y; ...)"
                  rows={3}
                  value={form.polygon}
                  onChange={(event) => set("polygon", event.target.value)}
                  hint="Separate each point with a semicolon, for example: 0.1,0.1; 0.6,0.1; 0.4,0.6"
                  mono
                />
              )}
              <ZonePreview
                geometry={form.geometry}
                x1={form.x1}
                y1={form.y1}
                x2={form.x2}
                y2={form.y2}
                polygon={form.polygon}
              />
            </FieldGroup>

            {error && (
              <div className="alert alert--bad" role="alert">
                <div className="alert__body">
                  <p className="alert__title">Zone could not be saved</p>
                  <p className="alert__text">{error}</p>
                </div>
              </div>
            )}
            {message && (
              <div className="alert" role="status">
                <div className="alert__body">
                  <p className="alert__title">Saved</p>
                  <p className="alert__text">{message}</p>
                </div>
              </div>
            )}

            <div className="form-actions">
              <button
                className="btn btn--primary"
                type="submit"
                disabled={busy || !form.name.trim()}
              >
                {busy ? "Saving…" : editing ? "Save zone" : "Create zone"}
              </button>
              {editing && (
                <button className="btn btn--quiet" type="button" onClick={reset}>
                  Start a new zone
                </button>
              )}
            </div>
          </form>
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
