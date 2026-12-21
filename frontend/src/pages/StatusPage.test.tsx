import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { StatusPage } from "./StatusPage";
import { api } from "../lib/api";
import type { OperatorStatus } from "../lib/types";

const STATUS: OperatorStatus = {
  generated_ts: "2026-12-15T14:00:00+00:00",
  environment: "production",
  overall: "ok",
  backend: { ok: true, status: "online", version: "1.0.0", uptime_s: 3661 },
  database: {
    engine: "sqlite",
    file: "app_data.db",
    exists: true,
    ok: true,
    schema: 6,
    pending: [],
    journal_mode: "wal",
    bytes: 4096,
    wal_present: true,
  },
  model: {
    ok: true,
    name: "YOLOv4-tiny (COCO)",
    available: true,
    backend: "cpu",
    load_ms: 12.5,
    input_size: 512,
    error: null,
    note: "measured",
  },
  jobs: {
    active: 1,
    queued: 0,
    running: 1,
    workers: 1,
    max_queued: 4,
    active_jobs: [
      {
        job_id: "job_abc",
        session_id: "sess_abc",
        state: "running",
        stage: "tracking",
        processed: 42,
        percent: 21,
      },
    ],
    recent_completed: [],
    failures: [
      {
        job_id: "job_bad",
        session_id: "sess_bad",
        ended_ts: "2026-12-15T13:00:00+00:00",
        code: "job_crashed",
        message: "decode failed",
      },
    ],
    failure_count: 1,
  },
  cameras: {
    ok: true,
    total: 2,
    streaming: 1,
    processing: 1,
    by_connection: { streaming: 1, idle: 1 },
    items: [
      {
        camera_id: "cam_01",
        label: "Entrance",
        kind: "rtsp",
        enabled: true,
        connection: "streaming",
        last_session_ts: "2026-12-15T12:00:00+00:00",
      },
    ],
  },
  last_analysis: {
    session: "api_20261215_053405_eb678e",
    source: "anomaly_clip.mp4",
    kind: "upload",
    frames: 420,
    ended_ts: "2026-12-15T05:40:00+00:00",
  },
  storage: {
    ok: true,
    data_dir_writable: true,
    disk: { total_bytes: 10_000_000_000, free_bytes: 7_500_000_000 },
    database_bytes: 4096,
    uploads: { bytes: 2048, files: 2, truncated: false },
    output: { bytes: 1024, files: 3, truncated: false },
    note: "measured",
  },
  retention: {
    session_retention_days: 7,
    upload_retention_hours: 6,
    audit_retention_days: 365,
    sessions_enabled: true,
    note: "retention note",
  },
  maintenance: {
    enabled: true,
    interval_hours: 6,
    backup_interval_hours: 24,
    keep: 7,
    backup_count: 2,
    latest_backup: {
      name: "app_data-20261215T100000Z.db",
      bytes: 8192,
      modified_ts: "2026-12-15T10:00:00+00:00",
      sha256_present: true,
    },
    last_run_ts: "2026-12-15T10:00:00+00:00",
    last_backup_ts: "2026-12-15T10:00:00+00:00",
    last_backup_name: "app_data-20261215T100000Z.db",
    last_error: null,
    runs: 3,
    note: "backup note",
  },
  errors: {
    total: 2,
    stored: 2,
    by_class: { RuntimeError: 2 },
    recent: [
      {
        ts: "2026-12-15T13:30:00+00:00",
        request_id: "abc123",
        method: "GET",
        path: "/api/v1/system",
        status: 500,
        error_class: "RuntimeError",
        message: "boom",
      },
    ],
    note: "error note",
  },
  security: {
    https_only: true,
    auth_mode: "on",
    cookie_secure: true,
    cookie_samesite: "none",
    cors_origins: ["https://console.example"],
    rate_limit_per_min: "300",
    upload_rate_per_min: "30",
    max_upload_mb: "32",
    note: "security note",
  },
  live_captures: 0,
  rtsp_captures: 1,
  note: "stage 16",
};

afterEach(() => {
  vi.restoreAllMocks();
});

function renderPage() {
  return render(
    <MemoryRouter>
      <StatusPage />
    </MemoryRouter>,
  );
}

describe("StatusPage", () => {
  it("shows backend, database, model, jobs, cameras, last analysis, failures, storage and backups", async () => {
    vi.spyOn(api, "status").mockResolvedValue(STATUS);
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("System Status")).toBeTruthy();
    });
    expect(screen.getByText("online")).toBeTruthy();
    expect(screen.getByText("reachable")).toBeTruthy();
    expect(screen.getByText("loaded")).toBeTruthy();
    expect(screen.getByText("job_abc")).toBeTruthy();
    expect(screen.getByText("job_bad")).toBeTruthy();
    expect(screen.getAllByText("api_20261215_053405_eb678e").length).toBeGreaterThan(0);
    expect(screen.getByText("Entrance")).toBeTruthy();
    expect(screen.getAllByText("streaming").length).toBeGreaterThan(0);
    expect(screen.getByText("app_data-20261215T100000Z.db")).toBeTruthy();
    expect(screen.getByText(/enforced/)).toBeTruthy();
    expect(screen.getByText(/https:\/\/console\.example/)).toBeTruthy();
  });

  it("renders the empty states when nothing has run yet", async () => {
    vi.spyOn(api, "status").mockResolvedValue({
      ...STATUS,
      overall: "degraded",
      database: { ...STATUS.database, ok: false },
      jobs: { ...STATUS.jobs, active: 0, running: 0, active_jobs: [], failures: [], failure_count: 0 },
      cameras: { ...STATUS.cameras, total: 0, items: [], streaming: 0, processing: 0 },
      last_analysis: null,
      errors: { ...STATUS.errors, total: 0, recent: [] },
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText("degraded")).toBeTruthy();
    });
    expect(screen.getByText(/No completed analysis/)).toBeTruthy();
    expect(screen.getByText(/No job has failed/)).toBeTruthy();
    expect(screen.getByText(/No cameras are registered/)).toBeTruthy();
    expect(screen.getByText(/No server error/)).toBeTruthy();
    expect(screen.getByText("not ready")).toBeTruthy();
  });
});
