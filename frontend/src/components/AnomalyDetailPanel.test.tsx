import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AnomalyDetailPanel } from "./AnomalyDetailPanel";
import type { AnomalyDetail } from "../lib/types";
import type { ResourceState } from "../hooks/useResource";

const DETAIL: AnomalyDetail = {
  event_id: 7,
  session: "s1",
  frame: 12,
  ts_utc: "2026-01-01T00:00:01+00:00",
  track_id: 1,
  level: "Irregular",
  scores: { fused: 0.91, rule: 0.8, ml: 0.7, scene: 0.6 },
  motion: { speed_px_s: 180, direction_deg: 90 },
  summary: "speed 180 px/s is 3x the scene p90",
  evidence: {
    available: true,
    source: "in_process_artifacts",
    rules: [],
    ml_note: null,
    scene_note: null,
    zone: null,
    zone_dwell_s: null,
    appearance: null,
  },
  track: null,
  frame_info: {
    index: 12,
    ts_utc: "2026-01-01T00:00:01+00:00",
    media_available: false,
    frame_url: null,
  },
  notes: [],
  structured_evidence: {
    session: "s1",
    camera: "cam-1",
    frame: 12,
    ts_utc: "2026-01-01T00:00:01+00:00",
    object: {
      track_id: 1,
      class_name: "person",
      color: null,
      shape: null,
      confidence: 0.8,
    },
    observed: {
      level: "Irregular",
      speed_px_s: 180,
      direction_deg: 90,
      zone: "vault",
      zone_dwell_s: 6,
    },
    expected: {
      scene_ready: true,
      speed_p90_px_s: 60,
      zone_threshold_s: 5,
    },
    reason: "speed 180 px/s is 3x the scene p90",
    measurements: [
      {
        type: "speed",
        measured: 180,
        expected: 60,
        unit: "px/s",
        source: "movement_features",
        frame: 12,
        ts_utc: null,
        confidence: null,
      },
    ],
    severity: "critical",
    severity_score: 1,
    level: "Irregular",
    recommended_action: "Review the frame and the track.",
    confidence: {
      fused_score: 0.91,
      rule_score: 0.8,
      ml_score: 0.7,
      scene_score: 0.6,
      detector_confidence: 0.8,
    },
  },
  review: null,
};

function state(): ResourceState<AnomalyDetail> {
  return {
    status: "ready",
    data: DETAIL,
    error: null,
    updatedAt: null,
    refreshing: false,
    reload: vi.fn(),
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("anomaly evidence and review", () => {
  it("renders the structured evidence record", () => {
    render(
      <MemoryRouter>
        <AnomalyDetailPanel
          sessionId="s1"
          selected={{ ...DETAIL, evidence: DETAIL.evidence }}
          detail={state()}
        />
      </MemoryRouter>,
    );

    expect(screen.getByText("Evidence record")).toBeTruthy();
    expect(screen.getByText("cam-1")).toBeTruthy();
    expect(screen.getByText("critical")).toBeTruthy();
    expect(screen.getByText(/measured 180 px\/s/)).toBeTruthy();
    expect(screen.getByText("Review the frame and the track.")).toBeTruthy();
  });

  it("writes a review status through the API", async () => {
    const fetchMock = vi.fn(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            event_id: 7,
            review: {
              status: "confirm",
              note: null,
              reviewer: null,
              updated_ts: "2026-01-01T00:00:02+00:00",
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter>
        <AnomalyDetailPanel
          sessionId="s1"
          selected={{ ...DETAIL, evidence: DETAIL.evidence }}
          detail={state()}
        />
      </MemoryRouter>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Confirm event" }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/sessions/s1/anomalies/7/review"),
        expect.objectContaining({ method: "POST" }),
      ),
    );
    expect(await screen.findByText("confirm")).toBeTruthy();
  });
});
