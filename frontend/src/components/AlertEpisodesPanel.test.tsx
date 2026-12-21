import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { AlertEpisodesPanel } from "./AlertEpisodesPanel";
import type { AlertItem } from "../lib/types";

const ALERT: AlertItem = {
  alert_id: "AL00001",
  session: "s1",
  camera: "Bank entrance camera",
  track_id: 14,
  object_class: "person",
  object_confidence: 0.8,
  event_type: "dwell",
  applicable_rule: "excessive_dwell",
  severity: "critical",
  severity_score: 1,
  classification: "Suspicious",
  anomaly_score: 0.55,
  rule_score: 0.5,
  ml_score: 0.2,
  scene_score: 0.1,
  observed_behavior: "dwelled 95 s",
  expected_behavior: "threshold 45 s",
  evidence_summary: "exceeded the threshold by 50 s",
  evidence_measurements: [
    {
      type: "zone_dwell",
      measured: 95,
      expected: 45,
      unit: "s",
      source: "zone_events",
      frame: 30,
      ts_utc: null,
      confidence: null,
    },
  ],
  scene_profile: { ready: true },
  model_confidence: { anomaly_score: 0.55 },
  confidence_note: "Scores are bounded anomaly scores, not probabilities.",
  explanation: "Object: Person\nEvent: Prolonged dwell",
  explanation_lines: [
    "Object: Person",
    "Event: Prolonged dwell",
    "Evidence: 95 s measured, 45 s configured",
  ],
  recommended_action: "Review the associated footage.",
  review_status: "unreviewed",
  review: null,
  start_frame: 30,
  end_frame: 60,
  start_ts: "2026-01-01T00:00:03+00:00",
  end_ts: "2026-01-01T00:00:06+00:00",
  start_s: 3,
  end_s: 6,
  duration_s: 3,
  repeated_count: 30,
  peak_score: 0.6,
  status: "closed",
  created_ts: "2026-01-01T00:00:03+00:00",
  updated_ts: "2026-01-01T00:00:06+00:00",
};

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("alert episodes", () => {
  it("renders the grouped alert and saves a human review", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/review")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              alert_id: "AL00001",
              ai_classification: "Suspicious",
              severity: "critical",
              review: {
                status: "false_alert",
                note: "staff member",
                reviewer: "op-1",
                updated_ts: "2026-01-01T00:00:07+00:00",
              },
              alert: { ...ALERT, review_status: "false_alert" },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/alerts/AL00001")) {
        return Promise.resolve(
          new Response(JSON.stringify(ALERT), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify({
            total: 1,
            count: 1,
            limit: 100,
            offset: 0,
            severity: null,
            status: null,
            alerts: [ALERT],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<AlertEpisodesPanel sessionId="s1" />);

    expect(await screen.findByText("AL00001")).toBeTruthy();
    expect(await screen.findByText(/Prolonged dwell/)).toBeTruthy();
    expect(screen.getByText(/Suspicious · 0.55/)).toBeTruthy();
    expect(screen.getByText(/95 s measured, 45 s configured/)).toBeTruthy();

    fireEvent.change(screen.getByLabelText("Decision"), {
      target: { value: "false_alert" },
    });
    fireEvent.change(screen.getByLabelText("Reviewer"), {
      target: { value: "op-1" },
    });
    fireEvent.change(screen.getByLabelText("Operator note"), {
      target: { value: "staff member" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save review" }));

    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/sessions/s1/alerts/AL00001/review"),
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            status: "false_alert",
            note: "staff member",
            reviewer: "op-1",
          }),
        }),
      ),
    );
  }, 15000);
});
