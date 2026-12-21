/** Single request layer for the existing FastAPI backend.
 *
 * The console talks to the versioned mirror (`/api/v1`) so the unversioned
 * legacy surface stays untouched. In development Vite proxies the prefix to
 * `127.0.0.1:8000`; a deployment can override it with `VITE_API_BASE_URL`.
 *
 * Everything the console needs from the wire lives here: no component builds
 * its own URL, headers or error handling.
 */
import type {
  AlertItem,
  AlertList,
  AlertReview,
  AlertReviewStatus,
  AnomalyDetail,
  AnomalyList,
  ApiErrorEnvelope,
  ConfigResetResponse,
  ConfigUpdateResponse,
  EngineConfig,
  EvaluationResponse,
  Health,
  LabelsClearResponse,
  LabelsWriteResponse,
  JobList,
  JobSnapshot,
  LiveFrame,
  LiveSession,
  LiveStopResult,
  MediaResponse,
  MovementResponse,
  ObjectEvidenceResponse,
  ObservationItem,
  PurgeResponse,
  CalibrationGate,
  CalibrationHistoryItem,
  CalibrationState,
  SceneCalibrationStatus,
  SceneProfile,
  SceneProfileList,
  SceneProfileResponse,
  SceneResponse,
  SceneTemplateList,
  CameraItem,
  CameraKind,
  CameraList,
  OperationsPayload,
  SessionDetail,
  SessionList,
  SessionSummary,
  SourcesResponse,
  SystemStatus,
  TrackDetail,
  TrackFramesResponse,
  TrackList,
  TrajectoryResponse,
  UploadRecord,
  Zone,
  ZoneEvent,
  ZoneList,
  ReviewStatus,
  AuthStatus,
  AuthUser,
  UserList,
  AuditList,
  Role,
  EvaluationDatasetStatus,
  EvaluationRun,
} from "./types";

const RAW_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";
export const API_BASE = RAW_BASE.replace(/\/+$/, "");

/** True when the console and the API live on different origins (for example
 * a Vercel console calling a Render API). Then fetch/XHR must send cookies
 * cross-site (`credentials: "include"`) and CORS must allow credentials. */
export const CROSS_ORIGIN = (() => {
  if (!/^https?:\/\//i.test(API_BASE)) return false;
  if (typeof window === "undefined") return true;
  try {
    return new URL(API_BASE).origin !== window.location.origin;
  } catch {
    return false;
  }
})();

/** CSRF token kept in memory from the auth status/login response.
 *
 * Same-origin deployments can also read the `nc_csrf` cookie. Cross-origin
 * consoles cannot read a cookie set by the API host, so the token returned by
 * the API is used instead. */
let memoryCsrfToken: string | null = null;

export function setCsrfToken(token: string | null): void {
  memoryCsrfToken = token && token.trim() ? token : null;
}

function currentCsrfToken(): string | null {
  return memoryCsrfToken ?? readCookie("nc_csrf");
}

/** Absolute URL for an API-served asset such as a preview JPEG.
 *
 * Asset URLs arrive from the API as `/api/v1/...` paths. When the console is
 * configured to talk to a different origin through `VITE_API_BASE_URL`, those
 * paths have to resolve against the API origin too, or the browser would ask
 * the console's own origin for an image it does not serve.
 */
export function mediaUrl(path: string, base: string = API_BASE): string {
  if (/^https?:\/\//i.test(path)) return path;
  if (!/^https?:\/\//i.test(base)) return path;
  try {
    return new URL(path, new URL(base).origin).toString();
  } catch {
    return path;
  }
}

const DEFAULT_TIMEOUT_MS = 15_000;

/** Read a non-HttpOnly cookie (the CSRF token) for the double-submit header. */
function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(
    new RegExp(`(?:^|; )${name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}=([^;]*)`),
  );
  return match ? decodeURIComponent(match[1]) : null;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly detail?: unknown;

  constructor(
    status: number,
    code: string,
    message: string,
    detail?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.detail = detail;
  }

  get isNetwork(): boolean {
    return this.status === 0;
  }
}

function isErrorEnvelope(value: unknown): value is ApiErrorEnvelope {
  if (typeof value !== "object" || value === null) return false;
  const error = (value as { error?: unknown }).error;
  if (typeof error !== "object" || error === null) return false;
  const candidate = error as { code?: unknown; message?: unknown };
  return typeof candidate.code === "string" && typeof candidate.message === "string";
}

function timeoutSignal(ms: number): AbortSignal {
  if (typeof AbortSignal !== "undefined" && "timeout" in AbortSignal) {
    return AbortSignal.timeout(ms);
  }
  const controller = new AbortController();
  setTimeout(() => controller.abort(), ms);
  return controller.signal;
}

interface RequestOptions {
  signal?: AbortSignal;
  timeoutMs?: number;
  method?: "GET" | "POST" | "PUT" | "DELETE";
  body?: string | FormData;
  headers?: Record<string, string>;
}

async function request<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const {
    signal,
    timeoutMs = DEFAULT_TIMEOUT_MS,
    method = "GET",
    body,
    headers,
  } = options;
  const budget = timeoutSignal(timeoutMs);
  const combined =
    signal && typeof AbortSignal !== "undefined" && "any" in AbortSignal
      ? AbortSignal.any([signal, budget])
      : budget;

  const csrf = currentCsrfToken();
  const mutating = method !== "GET";
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      // Cookies carry the session; the CSRF header is the double-submit
      // proof for a cookie-authenticated write. Bearer clients ignore both.
      credentials: CROSS_ORIGIN ? "include" : "same-origin",
      headers: {
        Accept: "application/json",
        ...(mutating && csrf ? { "X-CSRF-Token": csrf } : {}),
        ...headers,
      },
      body,
      signal: combined,
    });
  } catch (cause) {
    if (signal?.aborted) throw cause;
    throw new ApiError(
      0,
      "network_error",
      "The analysis service is unreachable on this origin.",
      cause,
    );
  }

  let payload: unknown = null;
  const text = await response.text();
  if (text) {
    try {
      payload = JSON.parse(text) as unknown;
    } catch {
      payload = null;
    }
  }

  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/auth/")) {
      window.dispatchEvent(new Event("nc:unauthorized"));
    }
    throw errorFromPayload(response.status, payload, response.statusText);
  }
  if (payload === null) {
    throw new ApiError(
      response.status,
      "invalid_payload",
      "The service returned a response that is not valid JSON.",
    );
  }

  return payload as T;
}

/** Maps any non-2xx body onto `ApiError`; the backend envelope when present. */
export function errorFromPayload(
  status: number,
  payload: unknown,
  statusText = "",
): ApiError {
  if (isErrorEnvelope(payload)) {
    // The API puts error context as siblings of code/message (for example the
    // existing job id on a 409). Keep it reachable through `detail`.
    const { code, message, detail, ...extra } = payload.error as {
      code: string;
      message: string;
      detail?: unknown;
      [key: string]: unknown;
    };
    const context = detail ?? (Object.keys(extra).length > 0 ? extra : undefined);
    return new ApiError(status, code, message, context);
  }
  return new ApiError(
    status,
    `http_${status}`,
    `${status} ${statusText || "request failed"}`.trim(),
  );
}

type QueryValue = string | number | boolean | null | undefined;

/** Builds a query string, dropping empty filters so the API sees only intent. */
export function queryString(params: Record<string, QueryValue>): string {
  const search = new URLSearchParams();
  // Sorted keys keep URLs stable across renders (and cache-friendly).
  const entries = Object.entries(params).sort(([a], [b]) => a.localeCompare(b));
  for (const [key, value] of entries) {
    if (value === null || value === undefined || value === "") continue;
    search.set(key, String(value));
  }
  const encoded = search.toString();
  return encoded ? `?${encoded}` : "";
}

const sessionPath = (sessionId: string) =>
  `/sessions/${encodeURIComponent(sessionId)}`;

export type SessionDownloadKind = "events" | "tracks" | "report";

export interface SessionDownload {
  blob: Blob;
  filename: string;
  rowCount: number | null;
  contentType: string | null;
}

function downloadFilename(disposition: string | null, fallback: string): string {
  if (!disposition) return fallback;
  const encoded = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
  if (encoded) {
    try {
      return decodeURIComponent(encoded.trim());
    } catch {
      /* fall through to the plain filename */
    }
  }
  const plain = disposition.match(/filename="?([^";]+)"?/i)?.[1];
  return plain?.trim() || fallback;
}

/** Fetch an existing export as a blob so the page can show loading, empty,
 * success and failure states instead of navigating away through a bare link. */
export async function downloadSessionExport(
  sessionId: string,
  kind: SessionDownloadKind,
  signal?: AbortSignal,
): Promise<SessionDownload> {
  const base = sessionPath(sessionId);
  const path =
    kind === "report"
      ? `${base}/report?download=true`
      : `${base}/export/csv?dataset=${kind}`;
  const budget = timeoutSignal(120_000);
  const combined =
    signal && typeof AbortSignal !== "undefined" && "any" in AbortSignal
      ? AbortSignal.any([signal, budget])
      : budget;

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers: { Accept: kind === "report" ? "text/markdown" : "text/csv" },
      signal: combined,
    });
  } catch (cause) {
    if (signal?.aborted) throw cause;
    throw new ApiError(
      0,
      "network_error",
      "The export could not reach the analysis service.",
      cause,
    );
  }

  if (!response.ok) {
    const text = await response.text();
    let payload: unknown = null;
    if (text) {
      try {
        payload = JSON.parse(text) as unknown;
      } catch {
        payload = null;
      }
    }
    throw errorFromPayload(response.status, payload, response.statusText);
  }

  const header = response.headers.get("x-row-count");
  const parsed = header === null ? Number.NaN : Number.parseInt(header, 10);
  return {
    blob: await response.blob(),
    filename: downloadFilename(
      response.headers.get("content-disposition"),
      kind === "report" ? `${sessionId}_report.md` : `${sessionId}_${kind}.csv`,
    ),
    rowCount: Number.isFinite(parsed) ? parsed : null,
    contentType: response.headers.get("content-type"),
  };
}

/** Read the server-rendered markdown report without triggering a download,
 * so the page can show the report itself instead of only offering a file. */
export async function fetchSessionReport(
  sessionId: string,
  signal?: AbortSignal,
): Promise<string> {
  const budget = timeoutSignal(60_000);
  const combined =
    signal && typeof AbortSignal !== "undefined" && "any" in AbortSignal
      ? AbortSignal.any([signal, budget])
      : budget;

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${sessionPath(sessionId)}/report`, {
      headers: { Accept: "text/markdown" },
      signal: combined,
    });
  } catch (cause) {
    if (signal?.aborted) throw cause;
    throw new ApiError(
      0,
      "network_error",
      "The report could not reach the analysis service.",
      cause,
    );
  }

  const text = await response.text();
  if (!response.ok) {
    let payload: unknown = null;
    try {
      payload = JSON.parse(text) as unknown;
    } catch {
      payload = null;
    }
    throw errorFromPayload(response.status, payload, response.statusText);
  }
  return text;
}

/**
 * Uploads go through XMLHttpRequest instead of fetch: only XHR reports
 * upload progress, and the bar must reflect bytes actually sent.
 */
export function uploadVideo(
  file: File,
  options: { onProgress?: (percent: number) => void; signal?: AbortSignal } = {},
): Promise<UploadRecord> {
  const { onProgress, signal } = options;
  return new Promise<UploadRecord>((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Upload cancelled", "AbortError"));
      return;
    }
    const xhr = new XMLHttpRequest();
    let settled = false;
    const finish = (fn: () => void) => {
      if (settled) return;
      settled = true;
      signal?.removeEventListener("abort", onAbort);
      fn();
    };
    const onAbort = () => xhr.abort();

    xhr.open("POST", `${API_BASE}/videos/upload`);
    xhr.withCredentials = CROSS_ORIGIN;
    xhr.setRequestHeader("Accept", "application/json");
    // Cookie sessions need the double-submit proof on every write, including
    // this XHR upload (fetch adds it in `request`, XHR does not).
    const csrf = currentCsrfToken();
    if (csrf) xhr.setRequestHeader("X-CSRF-Token", csrf);
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) {
        onProgress?.(Math.min(100, Math.round((100 * event.loaded) / event.total)));
      }
    };
    xhr.onload = () => {
      let payload: unknown = null;
      try {
        payload = xhr.responseText ? (JSON.parse(xhr.responseText) as unknown) : null;
      } catch {
        payload = null;
      }
      finish(() => {
        if (xhr.status >= 200 && xhr.status < 300 && payload !== null) {
          resolve(payload as UploadRecord);
        } else {
          reject(errorFromPayload(xhr.status, payload, xhr.statusText));
        }
      });
    };
    xhr.onerror = () =>
      finish(() =>
        reject(
          new ApiError(
            0,
            "network_error",
            "The upload could not reach the analysis service.",
          ),
        ),
      );
    xhr.onabort = () =>
      finish(() => reject(new DOMException("Upload cancelled", "AbortError")));

    signal?.addEventListener("abort", onAbort, { once: true });
    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  });
}

export const api = {
  health: (signal?: AbortSignal) =>
    request<Health>("/health", { signal, timeoutMs: 6_000 }),
  system: (signal?: AbortSignal) => request<SystemStatus>("/system", { signal }),
  status: (signal?: AbortSignal) =>
    request<import("./types").OperatorStatus>("/status", { signal }),
  sources: (signal?: AbortSignal) =>
    request<SourcesResponse>("/sources", { signal, timeoutMs: 30_000 }),
  config: (signal?: AbortSignal) => request<EngineConfig>("/config", { signal }),
  updateConfig: (
    patch: Record<string, unknown>,
    signal?: AbortSignal,
  ) =>
    request<ConfigUpdateResponse>("/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
      signal,
    }),
  resetConfig: (signal?: AbortSignal) =>
    request<ConfigResetResponse>("/config/reset", {
      method: "POST",
      signal,
    }),

  sessions: (
    params: { limit?: number; offset?: number } = {},
    signal?: AbortSignal,
  ) => request<SessionList>(`/sessions${queryString(params)}`, { signal }),
  session: (sessionId: string, signal?: AbortSignal) =>
    request<SessionDetail>(sessionPath(sessionId), { signal }),
  sessionSummary: (sessionId: string, signal?: AbortSignal) =>
    request<SessionSummary>(`${sessionPath(sessionId)}/summary`, { signal }),

  tracks: (
    sessionId: string,
    params: {
      level?: string;
      min_events?: number;
      sort?: string;
      limit?: number;
      offset?: number;
    } = {},
    signal?: AbortSignal,
  ) =>
    request<TrackList>(`${sessionPath(sessionId)}/tracks${queryString(params)}`, {
      signal,
    }),
  track: (sessionId: string, trackId: number, signal?: AbortSignal) =>
    request<TrackDetail>(
      `${sessionPath(sessionId)}/tracks/${trackId}`,
      { signal },
    ),
  trackTrajectory: (sessionId: string, trackId: number, signal?: AbortSignal) =>
    request<TrajectoryResponse>(
      `${sessionPath(sessionId)}/tracks/${trackId}/trajectory`,
      { signal },
    ),
  trackMovement: (sessionId: string, trackId: number, signal?: AbortSignal) =>
    request<MovementResponse>(
      `${sessionPath(sessionId)}/tracks/${trackId}/movement`,
      { signal },
    ),
  trackObservations: (
    sessionId: string,
    trackId: number,
    params: { limit?: number; offset?: number } = {},
    signal?: AbortSignal,
  ) =>
    request<{ total: number; count: number; observations: ObservationItem[] }>(
      `${sessionPath(sessionId)}/tracks/${trackId}/observations${queryString(params)}`,
      { signal },
    ),

  trackFrames: (
    sessionId: string,
    trackId: number,
    params: { limit?: number; offset?: number } = {},
    signal?: AbortSignal,
  ) =>
    request<TrackFramesResponse>(
      `${sessionPath(sessionId)}/tracks/${trackId}/frames${queryString(params)}`,
      { signal },
    ),

  anomalies: (
    sessionId: string,
    params: {
      severity?: string;
      track_id?: number;
      event_type?: string;
      min_score?: number;
      from_frame?: number;
      to_frame?: number;
      sort?: string;
      limit?: number;
      offset?: number;
    } = {},
    signal?: AbortSignal,
  ) =>
    request<AnomalyList>(
      `${sessionPath(sessionId)}/anomalies${queryString(params)}`,
      { signal },
    ),

  anomalyDetail: (sessionId: string, eventId: number, signal?: AbortSignal) =>
    request<AnomalyDetail>(
      `${sessionPath(sessionId)}/anomalies/${eventId}`,
      { signal },
    ),
  reviewAnomaly: (
    sessionId: string,
    eventId: number,
    body: { status: ReviewStatus; note?: string; reviewer?: string },
    signal?: AbortSignal,
  ) =>
    request<{ event_id: number; review: AnomalyDetail["review"] }>(
      `${sessionPath(sessionId)}/anomalies/${eventId}/review`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal,
      },
    ),

  alerts: (
    sessionId: string,
    params: {
      severity?: string;
      status?: string;
      review_status?: string;
      limit?: number;
      offset?: number;
    } = {},
    signal?: AbortSignal,
  ) => request<AlertList>(`${sessionPath(sessionId)}/alerts${queryString(params)}`, { signal }),
  alertDetail: (sessionId: string, alertId: string, signal?: AbortSignal) =>
    request<AlertItem>(
      `${sessionPath(sessionId)}/alerts/${encodeURIComponent(alertId)}`,
      { signal },
    ),
  reviewAlert: (
    sessionId: string,
    alertId: string,
    body: { status: AlertReviewStatus; note?: string; reviewer?: string },
    signal?: AbortSignal,
  ) =>
    request<{
      alert_id: string;
      review: AlertReview;
      ai_classification: string;
      severity: string | null;
      alert: AlertItem;
    }>(`${sessionPath(sessionId)}/alerts/${encodeURIComponent(alertId)}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    }),

  /* --------------------------------------------------------------- zones */
  zones: (signal?: AbortSignal) =>
    request<ZoneList>("/zones", { signal }),
  createZone: (body: Partial<Zone>, signal?: AbortSignal) =>
    request<{ zone: Zone }>("/zones", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    }),
  updateZone: (zoneId: string, body: Partial<Zone>, signal?: AbortSignal) =>
    request<{ zone: Zone }>(`/zones/${encodeURIComponent(zoneId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    }),
  deleteZone: (zoneId: string, signal?: AbortSignal) =>
    request<{ deleted: boolean; id: string }>(
      `/zones/${encodeURIComponent(zoneId)}`,
      { method: "DELETE", signal },
    ),
  zoneEvents: (sessionId: string, signal?: AbortSignal) =>
    request<{ session: string; count: number; events: ZoneEvent[] }>(
      `${sessionPath(sessionId)}/zone-events`,
      { signal },
    ),

  scene: (sessionId: string, signal?: AbortSignal) =>
    request<SceneResponse>(`${sessionPath(sessionId)}/scene`, { signal }),
  media: (sessionId: string, signal?: AbortSignal) =>
    request<MediaResponse>(`${sessionPath(sessionId)}/media`, { signal }),
  objectEvidence: (
    sessionId: string,
    params: { limit?: number; window?: number } = {},
    signal?: AbortSignal,
  ) =>
    request<ObjectEvidenceResponse>(
      `${sessionPath(sessionId)}/object-evidence${queryString(params)}`,
      { signal },
    ),

  /* -------------------------------------------------------- video studio */
  uploadVideo,
  createJob: (
    source: { kind: "sample" | "upload"; ref: string },
    options: {
      maxFrames?: number | null;
      /** Stage 7: run under a camera profile so its calibration gate applies. */
      sceneProfileId?: string | null;
      signal?: AbortSignal;
    } = {},
  ) =>
    request<{ job: JobSnapshot }>("/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source,
        max_frames: options.maxFrames ?? null,
        ...(options.sceneProfileId
          ? { scene_profile_id: options.sceneProfileId }
          : {}),
      }),
      signal: options.signal,
    }),
  jobs: (params: { status?: string; limit?: number; offset?: number } = {}, signal?: AbortSignal) =>
    request<JobList>(`/jobs${queryString(params)}`, { signal }),
  job: (jobId: string, signal?: AbortSignal) =>
    request<{ job: JobSnapshot }>(`/jobs/${encodeURIComponent(jobId)}`, { signal }),
  cancelJob: (jobId: string, signal?: AbortSignal) =>
    request<{ job: JobSnapshot }>(`/jobs/${encodeURIComponent(jobId)}/cancel`, {
      method: "POST",
      signal,
    }),
  evaluation: (sessionId: string, signal?: AbortSignal) =>
    request<EvaluationResponse>(`${sessionPath(sessionId)}/evaluation`, { signal }),
  saveLabels: (
    sessionId: string,
    body: { track_ids: number[]; label: "Normal" | "Anomaly" },
    signal?: AbortSignal,
  ) =>
    request<LabelsWriteResponse>(`${sessionPath(sessionId)}/labels`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    }),
  clearLabels: (sessionId: string, signal?: AbortSignal) =>
    request<LabelsClearResponse>(`${sessionPath(sessionId)}/labels`, {
      method: "DELETE",
      signal,
    }),
  downloadExport: downloadSessionExport,
  sessionReport: (sessionId: string, signal?: AbortSignal) =>
    fetchSessionReport(sessionId, signal),

  /* ------------------------------------------------------- live camera */
  liveStart: (profileId?: string | null, signal?: AbortSignal) =>
    request<{ session: LiveSession }>("/live/sessions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile_id: profileId ?? null }),
      signal,
    }),
  liveFrame: (
    liveId: string,
    frame: Blob,
    options: {
      /** Monotonic client frame number; a gap is reported, never hidden. */
      frameSeq?: number;
      /** Client capture time in epoch ms, used for real latency. */
      capturedTsMs?: number;
      signal?: AbortSignal;
    } = {},
  ) => {
    const form = new FormData();
    form.append("frame", frame, "frame.jpg");
    if (typeof options.frameSeq === "number") {
      form.append("frame_seq", String(options.frameSeq));
    }
    if (typeof options.capturedTsMs === "number") {
      form.append("captured_ts_ms", String(options.capturedTsMs));
    }
    return request<LiveFrame>(
      `/live/sessions/${encodeURIComponent(liveId)}/frames`,
      { method: "POST", body: form, timeoutMs: 30_000, signal: options.signal },
    );
  },
  liveStop: (liveId: string, signal?: AbortSignal) =>
    request<{ session: LiveStopResult }>(
      `/live/sessions/${encodeURIComponent(liveId)}/stop`,
      { method: "POST", timeoutMs: 60_000, signal },
    ),
  /* --------------------------------------------------- cameras and operations */
  cameras: (signal?: AbortSignal) => request<CameraList>("/cameras", { signal }),
  camera: (cameraId: string, signal?: AbortSignal) =>
    request<{ camera: CameraItem }>(`/cameras/${encodeURIComponent(cameraId)}`, {
      signal,
    }),
  createCamera: (
    body: {
      camera_id: string;
      label?: string | null;
      location?: string | null;
      kind?: CameraKind;
      scene_profile_id?: string | null;
      credential_ref?: string | null;
      enabled?: boolean;
    },
    signal?: AbortSignal,
  ) =>
    request<{ camera: CameraItem }>("/cameras", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    }),
  updateCamera: (
    cameraId: string,
    body: {
      label?: string | null;
      location?: string | null;
      kind?: CameraKind;
      scene_profile_id?: string | null;
      credential_ref?: string | null;
      enabled?: boolean;
    },
    signal?: AbortSignal,
  ) =>
    request<{ camera: CameraItem }>(`/cameras/${encodeURIComponent(cameraId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    }),
  deleteCamera: (cameraId: string, signal?: AbortSignal) =>
    request<{ deleted: boolean; camera_id: string }>(
      `/cameras/${encodeURIComponent(cameraId)}`,
      { method: "DELETE", signal },
    ),
  operations: (sessionId?: string | null, signal?: AbortSignal) =>
    request<OperationsPayload>(
      `/operations${queryString({ session: sessionId ?? undefined })}`,
      { signal },
    ),

  /* -------------------------------------------- scene profiles & calibration */
  sceneProfiles: (signal?: AbortSignal) =>
    request<SceneProfileList>("/scenes", { signal }),
  sceneTemplates: (signal?: AbortSignal) =>
    request<SceneTemplateList>("/scenes/templates", { signal }),
  sceneProfile: (profileId: string, signal?: AbortSignal) =>
    request<SceneProfileResponse>(`/scenes/${encodeURIComponent(profileId)}`, {
      signal,
    }),
  createSceneProfile: (
    body: {
      scene_type: string;
      camera_id: string;
      camera_label?: string;
      location?: string;
      name?: string | null;
    },
    signal?: AbortSignal,
  ) =>
    request<SceneProfileResponse>("/scenes", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    }),
  updateSceneProfile: (
    profileId: string,
    body: Partial<SceneProfile> & { camera_label?: string },
    signal?: AbortSignal,
  ) =>
    request<SceneProfileResponse>(`/scenes/${encodeURIComponent(profileId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    }),
  deleteSceneProfile: (profileId: string, signal?: AbortSignal) =>
    request<{ deleted: boolean; profile_id: string; note: string }>(
      `/scenes/${encodeURIComponent(profileId)}`,
      { method: "DELETE", signal },
    ),
  sceneCalibration: (profileId: string, signal?: AbortSignal) =>
    request<SceneCalibrationStatus>(
      `/scenes/${encodeURIComponent(profileId)}/calibration`,
      { signal },
    ),
  sceneCalibrationHistory: (profileId: string, signal?: AbortSignal) =>
    request<{
      profile_id: string;
      count: number;
      versions: CalibrationHistoryItem[];
    }>(`/scenes/${encodeURIComponent(profileId)}/calibration/history`, { signal }),
  startSceneCalibration: (
    profileId: string,
    body: {
      warmup_seconds?: number | null;
      min_samples?: number | null;
      min_tracks?: number | null;
      note?: string | null;
    } = {},
    signal?: AbortSignal,
  ) =>
    request<{
      profile_id: string;
      camera_id: string;
      calibration: CalibrationState;
      gate: CalibrationGate;
    }>(`/scenes/${encodeURIComponent(profileId)}/calibration/start`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    }),
  addSceneCalibrationSamples: (
    profileId: string,
    body: {
      samples: { speed_px_s: number; direction_deg?: number | null }[];
      observed_seconds?: number | null;
      track_ids?: string[] | null;
    },
    signal?: AbortSignal,
  ) =>
    request<{ calibration: CalibrationState; gate: CalibrationGate }>(
      `/scenes/${encodeURIComponent(profileId)}/calibration/samples`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal,
      },
    ),
  completeSceneCalibration: (profileId: string, signal?: AbortSignal) =>
    request<{
      calibration: CalibrationState;
      gate: CalibrationGate;
      already_complete: boolean;
    }>(`/scenes/${encodeURIComponent(profileId)}/calibration/complete`, {
      method: "POST",
      signal,
    }),
  resetSceneCalibration: (
    profileId: string,
    body: { reason?: string } = {},
    signal?: AbortSignal,
  ) =>
    request<{ calibration: CalibrationState; gate: CalibrationGate }>(
      `/scenes/${encodeURIComponent(profileId)}/calibration/reset`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal,
      },
    ),
  importSceneCalibration: (
    profileId: string,
    body: { session_id: string; confirm_camera: boolean; note?: string | null },
    signal?: AbortSignal,
  ) =>
    request<{
      calibration: CalibrationState;
      gate: CalibrationGate;
      source_session: string;
    }>(`/scenes/${encodeURIComponent(profileId)}/calibration/import-session`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    }),

  /** Erase every persisted session and in-memory artifact. Irreversible. */
  purgeAll: (signal?: AbortSignal) =>
    request<PurgeResponse>("/admin/reset", {
      method: "POST",
      timeoutMs: 60_000,
      signal,
    }),

  liveCancel: (liveId: string, signal?: AbortSignal) =>
    request<{ session: { live_id: string; state: string } }>(
      `/live/sessions/${encodeURIComponent(liveId)}/cancel`,
      { method: "POST", signal },
    ),

  /* ------------------------------------------------- authentication (11) */
  authStatus: (signal?: AbortSignal) =>
    request<AuthStatus>("/auth/status", { signal }),
  login: (username: string, password: string, signal?: AbortSignal) =>
    request<AuthStatus & { user: AuthUser }>("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
      signal,
    }),
  logout: (signal?: AbortSignal) =>
    request<{ ok: boolean; revoked: boolean }>("/auth/logout", {
      method: "POST",
      signal,
    }),
  me: (signal?: AbortSignal) => request<AuthStatus>("/auth/me", { signal }),
  changePassword: (
    currentPassword: string,
    newPassword: string,
    signal?: AbortSignal,
  ) =>
    request<{ ok: boolean; user: AuthUser; permissions: string[] }>(
      "/auth/change-password",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
        signal,
      },
    ),
  users: (signal?: AbortSignal) => request<UserList>("/users", { signal }),
  createUser: (
    body: {
      username: string;
      password: string;
      role: Role;
      display_name?: string | null;
    },
    signal?: AbortSignal,
  ) =>
    request<{ user: AuthUser }>("/users", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    }),
  updateUser: (
    username: string,
    body: {
      role?: Role;
      display_name?: string | null;
      active?: boolean;
      password?: string;
    },
    signal?: AbortSignal,
  ) =>
    request<{ user: AuthUser }>(`/users/${encodeURIComponent(username)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    }),
  deleteUser: (username: string, signal?: AbortSignal) =>
    request<{ ok: boolean; deleted: string }>(
      `/users/${encodeURIComponent(username)}`,
      { method: "DELETE", signal },
    ),
  revokeUserSessions: (username: string, signal?: AbortSignal) =>
    request<{ ok: boolean; revoked: number }>(
      `/users/${encodeURIComponent(username)}/revoke-sessions`,
      { method: "POST", signal },
    ),
  audit: (params: { limit?: number; offset?: number } = {}, signal?: AbortSignal) =>
    request<AuditList>(`/audit${queryString(params)}`, { signal }),

  /* ---------------------------------------------- evaluation datasets (12) */
  evaluationDatasets: (signal?: AbortSignal) =>
    request<EvaluationDatasetStatus>("/evaluation/datasets", { signal }),
  evaluationRuns: (
    params: { dataset_id?: string; limit?: number } = {},
    signal?: AbortSignal,
  ) =>
    request<{ count: number; runs: EvaluationRun[]; note: string }>(
      `/evaluation/runs${queryString(params)}`,
      { signal },
    ),
  evaluationRun: (runId: string, signal?: AbortSignal) =>
    request<{ run: EvaluationRun }>(
      `/evaluation/runs/${encodeURIComponent(runId)}`,
      { signal },
    ),
  runBenchmark: (
    body: {
      manifest_path?: string | null;
      allow_non_test?: boolean;
      max_frames?: number | null;
      iou_threshold?: number;
    } = {},
    signal?: AbortSignal,
  ) =>
    request<{ run: EvaluationRun }>("/evaluation/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      timeoutMs: 600_000,
      signal,
    }),
};

export function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Unexpected client error.";
}
