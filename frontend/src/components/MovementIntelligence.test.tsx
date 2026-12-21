import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { MovementIntelligence } from "./MovementIntelligence";
import type { MovementProfile, MovementResponse } from "../lib/types";

const PROFILE: MovementProfile = {
  track_id: 3,
  class_name: "person",
  available: true,
  first_frame: 0,
  last_frame: 120,
  n_points: 120,
  duration_s: 4,
  timestamp: {
    source: "frame_timestamp",
    mean_interval_s: 0.0333,
    min_interval_s: 0.03,
    max_interval_s: 0.07,
    irregular: true,
    long_intervals: 2,
    note: "Speeds use the measured interval between frames, not an assumed constant frame step.",
  },
  position: {
    start: [100, 100],
    end: [420, 100],
    net_displacement: 320,
    path_length: 380,
    extent_x: 320,
    extent_y: 0,
    unit: "px",
  },
  kinematics: {
    mean_speed: 95,
    median_speed: 96,
    max_speed: 200,
    mean_acceleration: 1.2,
    max_acceleration: 400,
    max_deceleration: -1200,
    moving_seconds: 3.4,
    stationary_seconds: 0.6,
    longest_stationary_seconds: 0.6,
    speed_unit: "px/s",
    acceleration_unit: "px/s^2",
    note: "Pixels per second; no physical unit is claimed.",
  },
  events: {
    sudden_stops: [
      { frame: 90, ts_s: 3, from_speed_px_s: 200, to_speed_px_s: 2, deceleration_px_s2: -1200, stationary_s: 0.6, unit: "px/s" },
    ],
    direction_changes: [
      { frame: 40, ts_s: 1.33, from_deg: 0, to_deg: 90, change_deg: 90 },
    ],
    trajectory_segments: [],
  },
  flags: {
    sudden_stop: true,
    direction_change: true,
    erratic: false,
    repeated_path: false,
    back_and_forth: false,
    circular: false,
    loitering: false,
    long_stationary: false,
    proximity: true,
    group_movement: false,
  },
  erratic: { detected: false, turn_rate_deg_s: 20, total_turn_deg: 90, reversals: 0, threshold_deg_s: 150, note: "Sustained turn rate." },
  repeated_path: { detected: false, legs: 3, similar_pairs: 0, compared_pairs: 2, threshold_px: 18, leg_seconds: 1.5, measure: "resampled path mean distance", note: "A return is not counted by itself." },
  back_and_forth: { detected: false, reversals: 0, axis_deg: 0, amplitude_px: 25, note: "Counts sign changes." },
  circular: { measurable: true, detected: false, total_turn_deg: 90, closure_ratio: 0.8, radius_px: 120, revolutions: 0.25, note: "Needs a closed path." },
  loitering: { detected: false, dwell_s: 4, net_displacement_px: 320, allowed_px: 50, threshold_s: 3, note: "Presence without leaving its extent." },
  long_stationary: { detected: false, seconds: 0.6, threshold_s: 5 },
  zones: {
    entries: 1,
    exits: 0,
    current: "Gateway",
    dwell_s: { Gateway: 1.2 },
    transitions: [],
    events: [],
    note: "Entry, exit and dwell come from the zone lifecycle.",
  },
  proximity: {
    threshold_px: 60,
    nearest_px: 34.5,
    nearest_track_id: 4,
    pairs: [{ track_id: 4, min_distance_px: 34.5, measured_seconds: 2, close_seconds: 1.8 }],
    sustained: true,
    unit: "px",
    note: "A measured distance between visible objects. It does not show a confrontation, theft, aggression or intent.",
  },
  group: { detected: false, members: [], duration_s: 0, mean_separation_px: null, shared_heading_deg: null, radius_px: 150, note: "No sustained co-movement." },
  disappearance: {
    cause: "left_view",
    evidence_strength: 0.85,
    reasons: ["last centroid is on the frame border and the measured heading points out of the frame"],
    possible_causes: ["left_view", "occluded", "detector_miss", "tracker_loss", "uncertain_disappearance"],
    border: true,
    outward: true,
    gap_frames: 2,
    detector_confidence: 0.8,
    last_frame: 120,
    note: "The cause is an inference from measured evidence, not a certainty.",
  },
  object_size: 34,
  limits: ["Distances and speeds are pixel measurements; the camera is not geometrically calibrated."],
};

const RESPONSE: MovementResponse = {
  session: "s1",
  track_id: 3,
  available: true,
  profile: PROFILE,
  reason: null,
};

describe("MovementIntelligence", () => {
  it("renders measured values, flags and the disappearance evidence", () => {
    render(<MovementIntelligence movement={RESPONSE} status="ready" />);
    expect(screen.getByText("Sudden stop: measured")).toBeTruthy();
    expect(screen.getByText("Erratic movement: not measured")).toBeTruthy();
    expect(screen.getByText(/left view · evidence 0.85/)).toBeTruthy();
    expect(screen.getByText(/200.0 → 2.0 px\/s/)).toBeTruthy();
    expect(screen.getByText(/does not show a confrontation/i)).toBeTruthy();
  });

  it("explains why a profile is absent instead of inventing values", () => {
    render(
      <MovementIntelligence
        movement={{ ...RESPONSE, available: false, profile: null, reason: "This session predates Stage 4." }}
        status="ready"
      />,
    );
    expect(screen.getByText("This session predates Stage 4.")).toBeTruthy();
  });
});
