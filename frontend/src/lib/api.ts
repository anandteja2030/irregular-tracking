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
  AnomalyDetail,
  AnomalyList,
  ApiErrorEnvelope,
  ConfigResetResponse,
  ConfigUpdateResponse,
  EngineConfig,
  EvaluationResponse,
  Health,
  JobList,
  JobSnapshot,
  LabelPayload,
  LiveFrame,
  LiveSession,
  LiveStopResult,
  MediaResponse,
  ObjectEvidenceResponse,
  ObservationItem,
  PurgeResponse,
  SceneResponse,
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
} from "./types";

const RAW_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";
export const API_BASE = RAW_BASE.replace(/\/+$/, "");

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

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers: { Accept: "application/json", ...headers },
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

  if (!response.ok) throw errorFromPayload(response.status, payload, response.statusText);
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
  // The export is built in the tab when there is no server: same file names,
  // same datasets, produced from the stored session.
  if ((await backendMode()) === "local") {
    const local = localModule ?? (await localReady);
    const built = (await local.downloadExport(sessionId, kind)) as SessionDownload;
    return built;
  }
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
    xhr.setRequestHeader("Accept", "application/json");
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

const remoteApi = {
  health: (signal?: AbortSignal) =>
    request<Health>("/health", { signal, timeoutMs: 6_000 }),
  system: (signal?: AbortSignal) => request<SystemStatus>("/system", { signal }),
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
    options: { maxFrames?: number | null; signal?: AbortSignal } = {},
  ) =>
    request<{ job: JobSnapshot }>("/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source,
        max_frames: options.maxFrames ?? null,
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
  downloadExport: downloadSessionExport,

  /* ---------------------------------------------------- ground truth labels */
  labels: (sessionId: string, signal?: AbortSignal) =>
    request<LabelPayload>(`${sessionPath(sessionId)}/labels`, { signal }),
  saveLabels: (
    sessionId: string,
    body: {
      observations?: { frame_idx: number; track_id: number; label: "Normal" | "Anomaly" }[];
      tracks?: { track_id: number; label: "Normal" | "Anomaly" }[];
    },
    signal?: AbortSignal,
  ) =>
    request<LabelPayload>(`${sessionPath(sessionId)}/labels`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      timeoutMs: 30_000,
      signal,
    }),
  clearLabels: (sessionId: string, signal?: AbortSignal) =>
    request<LabelPayload>(`${sessionPath(sessionId)}/labels`, {
      method: "DELETE",
      timeoutMs: 30_000,
      signal,
    }),

  /* ------------------------------------------------------- live camera */
  liveStart: (
    engine: "objects" | "motion" | "auto" = "auto",
    signal?: AbortSignal,
  ) =>
    request<{ session: LiveSession }>("/live/sessions", {
      method: "POST",
      body: JSON.stringify({ engine }),
      headers: { "content-type": "application/json" },
      signal,
    }),
  liveFrame: (liveId: string, frame: Blob, signal?: AbortSignal) => {
    const form = new FormData();
    form.append("frame", frame, "frame.jpg");
    return request<LiveFrame>(
      `/live/sessions/${encodeURIComponent(liveId)}/frames`,
      { method: "POST", body: form, timeoutMs: 30_000, signal },
    );
  },
  liveStop: (liveId: string, signal?: AbortSignal) =>
    request<{ session: LiveStopResult }>(
      `/live/sessions/${encodeURIComponent(liveId)}/stop`,
      { method: "POST", timeoutMs: 60_000, signal },
    ),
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
};

/** Which backend answers this deployment.
 *
 * GitHub Pages serves files only, so there is no FastAPI process to talk to.
 * Rather than every page failing with a 405 from the static host, the console
 * probes `/health` once: a live envelope means the Python service is reachable
 * and stays authoritative, anything else switches the whole app to the
 * in-browser backend that persists sessions in IndexedDB.
 */
export type BackendMode = "remote" | "local";

let resolvedMode: BackendMode | null = null;
let modePromise: Promise<BackendMode> | null = null;

function probeHealth(): Promise<BackendMode> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 4_000);
  return fetch(`${API_BASE}/health`, {
    headers: { Accept: "application/json" },
    signal: controller.signal,
  })
    .then(async (response) => {
      if (!response.ok) return "local" as BackendMode;
      const text = await response.text();
      try {
        const payload = JSON.parse(text) as { status?: unknown };
        return payload?.status === "ok" ? ("remote" as BackendMode) : ("local" as BackendMode);
      } catch {
        // A static host answers unknown paths with its HTML shell, not JSON.
        return "local" as BackendMode;
      }
    })
    .catch(() => "local" as BackendMode)
    .finally(() => clearTimeout(timer));
}

/** Resolve the backend once per page load. */
export function backendMode(): Promise<BackendMode> {
  if (resolvedMode) return Promise.resolve(resolvedMode);
  if (!modePromise) {
    const explicit = Boolean(import.meta.env.VITE_API_BASE_URL);
    const testing = import.meta.env.MODE === "test";
    // A static build (GitHub Pages) has no service to probe, so the deploy
    // sets VITE_LOCAL_ENGINE and the app goes straight to the browser engine:
    // no request to a /health path that can only 404.
    const localOnly = String(import.meta.env.VITE_LOCAL_ENGINE ?? "").toLowerCase() === "true";
    modePromise = localOnly
      ? Promise.resolve("local" as BackendMode)
      : explicit || testing
        ? Promise.resolve("remote" as BackendMode)
        : probeHealth();
    void modePromise.then((mode) => {
      resolvedMode = mode;
    });
  }
  return modePromise;
}

/** Synchronous answer once the probe has settled; false before that. */
export function isLocalBackend(): boolean {
  return resolvedMode === "local";
}

/** Only used by tests and the boot screen to force a known mode. */
export function setBackendMode(mode: BackendMode): void {
  resolvedMode = mode;
  modePromise = Promise.resolve(mode);
}

// Loaded only when the probe says there is no server, so a deployment talking
// to its own API never downloads the IndexedDB implementation.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type LocalApi = Record<string, (...args: any[]) => Promise<unknown>>;
let localModule: LocalApi | null = null;
const localReady = import("./local/localApi").then((module) => {
  localModule = module.localApi as unknown as LocalApi;
  return localModule;
});

async function pick(key: string, args: unknown[]): Promise<unknown> {
  const mode = await backendMode();
  const backend = mode === "remote" ? (remoteApi as unknown as LocalApi) : localModule ?? (await localReady);
  const fn = backend[key];
  if (typeof fn !== "function") throw new ApiError(501, "not_implemented", `No backend implements ${key}.`);
  return fn(...args);
}

/** The single API surface the pages import. It awaits the backend choice and
 * forwards to the Python service or the in-browser implementation. */
export const api: typeof remoteApi = new Proxy(remoteApi, {
  get(target, property, receiver) {
    const value = Reflect.get(target, property, receiver) as unknown;
    if (typeof value !== "function") return value;
    return (...args: unknown[]) => pick(String(property), args);
  },
});

export function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Unexpected client error.";
}
