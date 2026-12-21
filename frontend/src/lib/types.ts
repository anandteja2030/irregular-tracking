/** Shapes returned by the existing FastAPI service.
 *
 * These mirror the live JSON exactly; nothing is added that the backend does
 * not already send. Optional values are genuinely nullable on the wire.
 */

export interface Health {
  status: string;
  version: string;
  uptime_s: number;
}

export interface StorageEntry {
  path: string;
  exists: boolean;
  bytes?: number;
  videos?: number;
  files?: number;
}

export interface SystemLimits {
  max_upload_bytes: number;
  upload_ttl_s: number;
  max_workers: number;
  max_frames_cap: number;
}

export interface SystemFormats {
  extensions: string[];
  mime_types: string[];
}

export interface SystemConfiguration {
  writable: boolean;
  persistence: "process_local" | string;
  resets_on_restart: boolean;
  paths_read_only: boolean;
}

export interface SystemStatus {
  version: string;
  python: string;
  python_implementation: string;
  platform: string;
  packages: Record<string, string | null>;
  storage: {
    db: StorageEntry;
    samples: StorageEntry;
    output: StorageEntry;
  };
  runtime: {
    executable: string;
    pid: number;
  };
  /** Present on current API builds; absent values are not invented. */
  limits?: SystemLimits;
  formats?: SystemFormats;
  configuration?: SystemConfiguration;
  detector?: DetectorStatus;
  database?: {
    engine: string;
    file: string;
    exists: boolean;
    journal_mode?: string;
    user_version?: number;
    migrations?: { current: number; applied: number[]; pending: number[] };
    wal_present?: boolean;
    retention?: RetentionConfig;
    recommendation?: string;
    note?: string;
    error?: string;
  };
  rtsp?: {
    available: boolean;
    optional: boolean;
    deployment_dependent: boolean;
    configured_count: number;
    cameras: string[];
    active_captures: number;
    serverless_note: string;
    credentials_note: string;
    secrets?: { exists: boolean; mode: string | null; warnings: string[] };
  };
}

export interface RetentionConfig {
  session_retention_days: number;
  session_variable: string;
  upload_retention_hours: number;
  upload_variable: string;
  sessions_enabled: boolean;
  note: string;
}

export interface DetectorStatus {
  model: string;
  backend?: string;
  available: boolean;
  unavailable_reason: string | null;
  classes: string[];
  supported_classes?: string[];
  allowed_classes?: string[];
  classes_all: boolean;
  classes_note: string;
  confidence: number;
  uncertain_confidence?: number;
  uncertain_note?: string;
  nms_iou: number;
  input_size: number;
}

export interface SourceEntry {
  name: string;
  path: string;
  bytes: number;
  kind: string;
  synthetic: boolean;
  valid: boolean;
  error: string | null;
  fps: number | null;
  frames: number | null;
  width: number | null;
  height: number | null;
  duration_s: number | null;
}

export interface SourcesResponse {
  directory: string;
  count: number;
  valid: number;
  invalid: number;
  sources: SourceEntry[];
}

export interface ZoneRect {
  name: string;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

export interface AnomalyConfig {
  contamination: number;
  per_object_window: number;
  threshold_suspicious: number;
  threshold_irregular: number;
  weights: { rule: number; ml: number; scene: number };
  rule: {
    loiter_seconds: number;
    direction_dev_deg: number;
  };
}

export interface EngineConfig {
  video: {
    frame_width: number | null;
    frame_height: number | null;
    process_fps: number | null;
  };
  preprocess: {
    gaussian_blur_ksize: number;
    fill_small_blobs_px: number;
    morph_kernel_size: number;
  };
  shape: {
    epsilon_factor: number;
    min_rotation_lock_aspect: number;
    circularity_target: number;
  };
  tracking: {
    max_age: number;
    min_hits: number;
    position_gate_px: number;
    kalman_process_noise: number;
    kalman_measurement_noise: number;
  };
  calibration: {
    warmup_tracks: number;
    tracks_seconds: number;
    min_samples: number;
    direction_bin_deg: number;
  };
  anomaly: AnomalyConfig;
  zone: {
    enabled: boolean;
    zones: ZoneRect[];
    dwell_seconds: number;
  };
  dashboard: { page_title: string };
  paths: {
    samples: string;
    output: string;
    db: string;
    read_only: boolean;
  };
  [section: string]: unknown;
}

export interface ConfigUpdateResponse {
  config: EngineConfig;
  applied: string[];
  changed: boolean;
}

export interface ConfigResetResponse extends ConfigUpdateResponse {
  reset_to_defaults: true;
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    detail?: unknown;
  };
}

/* ------------------------------------------------------------------ *
 * Session intelligence (read-only). Mirrors /sessions and its children.
 * ------------------------------------------------------------------ */

export type Level = "Normal" | "Suspicious" | "Irregular";

export interface LevelCounts {
  Normal: number;
  Suspicious: number;
  Irregular: number;
}

export interface SessionSource {
  label: string | null;
  kind: string | null;
  synthetic: boolean;
}

export interface SessionProcessing {
  frames_processed: number | null;
  width: number | null;
  height: number | null;
  fps: number | null;
  wall_s: number | null;
  max_frames: number | null;
  processing_fps: number | null;
  video_duration_s: number | null;
  started_ts: string | null;
  ended_ts: string | null;
  run_stats_available: boolean;
}

export interface SessionCounts {
  observations: number;
  tracks: number;
  anomalies: number;
  levels: LevelCounts;
  labels: number;
}

export interface SessionItem {
  session: string;
  source: SessionSource;
  processing: SessionProcessing;
  counts: SessionCounts;
  frame_range: { first: number | null; last: number | null };
  timestamps: { first_ts: string | null; last_ts: string | null };
}

export interface SessionList {
  total: number;
  count: number;
  limit: number;
  offset: number;
  sessions: SessionItem[];
}

export interface SessionSummary extends SessionItem {
  level_share: LevelShare;
  anomalies: {
    count: number;
    tracks_affected: number;
    score_min: number | null;
    score_max: number | null;
    score_mean: number | null;
    highest: {
      event_id: number;
      frame: number;
      track_id: number;
      level: Level;
      fused_score: number | null;
    } | null;
  };
  tracks: { count: number; with_anomalies: number; with_irregular: number };
  temporal: {
    first_frame: number | null;
    last_frame: number | null;
    observed_seconds: number | null;
  };
  labels: { labels: number; evaluation_url: string };
}

export interface LevelShare {
  Normal: number;
  Suspicious: number;
  Irregular: number;
}

export interface TrackItem {
  track_id: number;
  /** `class_name` is what the detector recognised (car, truck, person, ...);
   * `color`/`shape` are the colour engine's fallback for synthetic samples. */
  appearance: {
    color: string | null;
    shape: string | null;
    class_name?: string | null;
  };
  frames: {
    first: number | null;
    last: number | null;
    summary_first: number | null;
    summary_last: number | null;
  };
  observed: {
    observations: number;
    anomalies: number;
    levels: LevelCounts;
    worst_level: Level;
    duration_s: number | null;
  };
  motion: {
    mean_speed_px_s: number | null;
    max_speed_px_s: number | null;
    path_length_px: number | null;
    straightness: number | null;
    n_points: number | null;
    n_seconds: number | null;
    summary_directions: string[];
    max_fused_score: number | null;
    speed_source: string;
  };
  timestamps: { first_ts: string | null; last_ts: string | null };
}

export interface TrackList {
  total: number;
  count: number;
  limit: number;
  offset: number;
  tracks: TrackItem[];
}

export interface DirectionProfile {
  samples: number;
  counts: Record<string, number> | null;
  histogram: Record<string, number>;
  dominant: string[];
  source: string;
}

export interface TrackDetail extends TrackItem {
  session: string;
  direction_profile: DirectionProfile;
  trajectory: { available: boolean; points: number; reason: string | null };
}

export interface TrajectoryPoint {
  frame: number;
  x: number | null;
  y: number | null;
  level: Level | null;
  speed_px_s: number | null;
  direction_deg: number | null;
}

export interface TrajectoryResponse {
  session: string;
  track_id: number;
  available: boolean;
  points: TrajectoryPoint[];
  reason: string | null;
  /** "persisted" (SQLite) or "in_process" (legacy artifact). */
  source?: "persisted" | "in_process" | null;
}

export interface TrackFrameItem {
  frame: number;
  ts_utc: string | null;
  level: Level | null;
  fused_score: number | null;
  speed_px_s: number | null;
  preview_available: boolean;
  frame_url: string | null;
}

export interface TrackFramesResponse {
  session: string;
  track_id: number;
  total: number;
  count: number;
  limit: number;
  offset: number;
  media_available: boolean;
  reason: string | null;
  frames: TrackFrameItem[];
}

export interface ObservationItem {
  event_id: number;
  session: string;
  frame: number;
  ts_utc: string;
  track_id: number;
  level: Level;
  scores: {
    fused: number | null;
    rule: number | null;
    ml: number | null;
    scene: number | null;
  };
  motion: { speed_px_s: number | null; direction_deg: number | null };
  summary: string;
  camera?: string | null;
  object_class?: string | null;
  class_confidence?: number | null;
  class_uncertain?: boolean | null;
  track_state?: string | null;
  reid_count?: number;
}

export interface RuleEvidence {
  rule: string;
  severity?: number | null;
  description?: string | null;
  [key: string]: unknown;
}

export interface AnomalyItem extends ObservationItem {
  evidence: {
    available: boolean;
    source: string;
    rules: RuleEvidence[];
    ml_note: string | null;
    scene_note: string | null;
    zone: string | null;
    zone_dwell_s: number | null;
    appearance: {
      color: string | null;
      shape: string | null;
      class_name?: string | null;
    } | null;
  };
}

export interface MovementEvent {
  frame: number;
  ts_s: number;
  [key: string]: number | string | null | undefined;
}

export interface MovementProfile {
  track_id: number;
  class_name: string | null;
  available: boolean;
  first_frame: number;
  last_frame: number;
  n_points: number;
  duration_s: number;
  timestamp: {
    source: string;
    mean_interval_s: number | null;
    min_interval_s: number | null;
    max_interval_s: number | null;
    irregular: boolean;
    long_intervals: number;
    note: string;
  };
  position: {
    start: [number, number];
    end: [number, number];
    net_displacement: number | null;
    path_length: number | null;
    extent_x: number | null;
    extent_y: number | null;
    unit: string;
  };
  kinematics: {
    mean_speed: number | null;
    median_speed: number | null;
    max_speed: number | null;
    mean_acceleration: number | null;
    max_acceleration: number | null;
    max_deceleration: number | null;
    moving_seconds: number | null;
    stationary_seconds: number | null;
    longest_stationary_seconds: number | null;
    speed_unit: string;
    acceleration_unit: string;
    note: string;
  };
  events: {
    sudden_stops: MovementEvent[];
    direction_changes: MovementEvent[];
    trajectory_segments: { start_frame: number; ts_s: number; heading_deg: number; change_deg: number }[];
  };
  flags: Record<string, boolean>;
  erratic: { detected: boolean; turn_rate_deg_s: number; total_turn_deg: number; reversals: number; threshold_deg_s: number; note: string };
  repeated_path: { detected: boolean; legs: number; similar_pairs: number; compared_pairs: number; threshold_px: number; leg_seconds: number; measure: string; note: string };
  back_and_forth: { detected: boolean; reversals: number; axis_deg: number | null; amplitude_px: number | null; travel_px?: number; note: string };
  circular: { measurable: boolean; detected: boolean; total_turn_deg: number; closure_ratio: number | null; radius_px: number; revolutions: number; note: string };
  loitering: { detected: boolean; dwell_s: number; net_displacement_px: number; allowed_px: number; threshold_s: number; note: string };
  long_stationary: { detected: boolean; seconds: number; threshold_s: number };
  zones: {
    entries: number;
    exits: number;
    current: string | null;
    dwell_s: Record<string, number>;
    transitions: { from: string; to: string; frame: number }[];
    events: { type: string | null; zone_name: string | null; frame: number | null; dwell_s: number | null }[];
    note: string;
  };
  proximity: {
    threshold_px: number;
    nearest_px: number | null;
    nearest_track_id: number | null;
    pairs: { track_id: number; min_distance_px: number; measured_seconds: number; close_seconds: number }[];
    sustained: boolean;
    unit: string;
    note: string;
  };
  group: {
    detected: boolean;
    members: number[];
    duration_s: number;
    mean_separation_px: number | null;
    shared_heading_deg: number | null;
    radius_px: number;
    note: string;
  };
  disappearance: {
    cause: string;
    evidence_strength: number;
    reasons: string[];
    possible_causes: string[];
    border: boolean;
    outward: boolean;
    gap_frames: number;
    detector_confidence: number | null;
    last_frame: number;
    note: string;
  };
  object_size: number | null;
  limits: string[];
}

export interface MovementResponse {
  session: string;
  track_id: number;
  available: boolean;
  profile: MovementProfile | null;
  reason: string | null;
}

export interface AnomalyList {
  total: number;
  count: number;
  limit: number;
  offset: number;
  severity: Level | null;
  event_type: string | null;
  anomalies: AnomalyItem[];
}

export interface AnomalyTrackContext {
  track_id: number;
  color: string | null;
  shape: string | null;
  class_name?: string | null;
  observations: number;
  anomalies: number;
  worst_level: Level;
  first_frame: number | null;
  last_frame: number | null;
}

export type ReviewStatus =
  | "confirm"
  | "false_positive"
  | "needs_review"
  | "resolved";

export type AlertReviewStatus =
  | "unreviewed"
  | "confirmed"
  | "false_alert"
  | "needs_review"
  | "resolved";

export interface AlertReview {
  status: AlertReviewStatus;
  note: string | null;
  reviewer: string | null;
  updated_ts: string | null;
}

export interface AlertItem {
  alert_id: string;
  session: string;
  camera: string | null;
  track_id: number;
  object_class: string | null;
  object_confidence: number | null;
  event_type: string;
  applicable_rule: string | null;
  severity: string | null;
  severity_score: number | null;
  classification: Level;
  anomaly_score: number | null;
  rule_score: number | null;
  ml_score: number | null;
  scene_score: number | null;
  observed_behavior: string;
  expected_behavior: string;
  evidence_summary: string | null;
  evidence_measurements: EvidenceMeasurement[];
  scene_profile: Record<string, unknown>;
  model_confidence: Record<string, unknown>;
  confidence_note: string | null;
  explanation: string;
  explanation_lines: string[];
  recommended_action: string;
  review_status: AlertReviewStatus;
  review?: AlertReview | null;
  start_frame: number;
  end_frame: number;
  start_ts: string | null;
  end_ts: string | null;
  start_s: number | null;
  end_s: number | null;
  duration_s: number | null;
  repeated_count: number;
  peak_score: number | null;
  status: "open" | "closed";
  created_ts: string | null;
  updated_ts: string | null;
}

export interface AlertList {
  total: number;
  count: number;
  limit: number;
  offset: number;
  severity: string | null;
  status: string | null;
  alerts: AlertItem[];
}

export interface AnomalyReview {
  status: ReviewStatus;
  note: string | null;
  reviewer: string | null;
  updated_ts: string;
}

export interface EvidenceMeasurement {
  type: string;
  measured: number | null;
  expected: number | null;
  unit: string;
  source: string;
  frame: number;
  ts_utc: string | null;
  confidence: number | null;
  zone_id?: string | null;
}

export interface StructuredEvidence {
  session: string;
  camera: string | null;
  frame: number;
  ts_utc: string;
  object: {
    track_id: number;
    class_name: string | null;
    color: string | null;
    shape: string | null;
    confidence: number | null;
  };
  observed: {
    level: string;
    speed_px_s: number | null;
    direction_deg: number | null;
    zone: string | null;
    zone_dwell_s: number | null;
  };
  expected: {
    scene_ready: boolean;
    speed_p90_px_s: number | null;
    zone_threshold_s: number | null;
  };
  reason: string;
  measurements: EvidenceMeasurement[];
  severity: "informational" | "low" | "medium" | "high" | "critical";
  severity_score: number;
  level: string;
  recommended_action: string;
  confidence: {
    fused_score: number | null;
    rule_score: number | null;
    ml_score: number | null;
    scene_score: number | null;
    detector_confidence: number | null;
  };
}

export interface AnomalyDetail extends AnomalyItem {
  track: AnomalyTrackContext | null;
  frame_info: {
    index: number;
    ts_utc: string;
    media_available: boolean;
    frame_url: string | null;
  };
  notes: string[];
  structured_evidence?: StructuredEvidence | null;
  review?: AnomalyReview | null;
  alert?: AlertItem | null;
  zone_events?: ZoneEvent[];
  video?: {
    session: string;
    source_label: string | null;
    source_kind: string | null;
    moment_frame: number;
    moment_s: number | null;
    fps: number | null;
    duration_s: number | null;
    note: string;
  } | null;
  inspection?: EventInspection | null;
  baseline?: EventBaseline | null;
}

/* ------------------------------------------------------------------ zones */

export type ZoneType =
  | "public"
  | "restricted"
  | "staff_only"
  | "sensitive"
  | "entry"
  | "exit"
  | "monitoring"
  | "custom";

export type ZoneAccessRule = "none" | "class" | "role";

export type ZoneSeverity =
  | "informational"
  | "low"
  | "medium"
  | "high"
  | "critical";

export interface Zone {
  id: string;
  name: string;
  camera: string;
  type: ZoneType;
  restricted: boolean;
  allowed_classes: string[];
  allowed_roles: string[];
  access_rule: ZoneAccessRule;
  dwell_seconds: number;
  severity: ZoneSeverity;
  cooldown_seconds: number;
  entry_rules: Record<string, unknown>;
  exit_rules: Record<string, unknown>;
  enabled: boolean;
  description: string;
  rect: [number, number, number, number] | null;
  polygon: [number, number][];
  created_ts: string | null;
  updated_ts: string | null;
}

export interface ZoneList {
  count: number;
  zones: Zone[];
  active_profile: string | null;
}

export interface ZoneEvent {
  type: string;
  zone_id: string;
  zone_name: string;
  zone_type: ZoneType;
  restricted: boolean;
  severity: ZoneSeverity;
  track_id: number;
  frame_idx: number;
  ts_s: number;
  dwell_s: number;
  threshold_s: number;
  entries: number;
  class_name: string | null;
  class_allowed: boolean | null;
  reason?: string;
}

export interface StatSummary {
  samples: number;
  p10: number;
  p50: number;
  p90?: number | null;
  mean: number;
  std?: number | null;
  min?: number | null;
  max?: number | null;
  moving_fraction?: number | null;
  source?: string;
}

export interface SceneResponse {
  session: string;
  source: string;
  calibration: {
    available: boolean;
    ready: boolean | null;
    samples: number | null;
    tracks: number | null;
    observed_seconds: number | null;
    reason: string | null;
    /** True when these values come from the session's stored snapshot. */
    persisted?: boolean;
    captured_ts?: string | null;
    snapshot_version?: number | null;
    parameters?: Record<string, number | string> | null;
    [key: string]: unknown;
  };
  speed_baseline: StatSummary | null;
  directions: DirectionProfile | null;
  deviations: {
    scene_score: {
      samples: number;
      mean: number | null;
      p50: number | null;
      max: number | null;
      p90?: number | null;
    };
    above_0_2: number;
    above_0_3: number;
    affected_tracks: number;
    top_tracks: { track_id: number; max_scene_score: number; observations: number }[];
  };
  notes: string[];
}

/* ------------------------------------------------------------------ *
 * Video Studio: uploads, analysis jobs and preview media.
 * ------------------------------------------------------------------ */

export interface VideoProbe {
  valid: boolean;
  error?: string | null;
  fps: number | null;
  frames: number | null;
  width: number | null;
  height: number | null;
  duration_s: number | null;
}

export interface UploadRecord {
  upload_id: string;
  filename: string;
  bytes: number;
  content_type: string | null;
  created_ts: string;
  video: VideoProbe;
}

/* ------------------------------------------------------------- live camera */

export interface LiveTrack {
  track_id: number;
  /** Pixel box in the posted frame: `[x, y, width, height]`. */
  box: [number, number, number, number];
  centroid: [number, number];
  /** Recent measured centroids for this track, oldest first. */
  trail: [number, number][];
  color: string | null;
  shape: string | null;
  class_name?: string | null;
  /** Detector confidence for class_name (0–1); null for colour candidates. */
  confidence?: number | null;
  level: Level;
  scores: { fused: number; rule: number; ml: number; scene: number };
  speed_px_s: number | null;
  direction_deg: number | null;
  zone: string | null;
  why: string;
  rules: string[];
  /** Engine confirmation: consecutive matched frames reached tracking.min_hits. */
  confirmed?: boolean;
  /** Consecutive unmatched frames for this identity in the latest frame. */
  misses?: number;
  /** Frames this identity has actually been observed in. */
  frames_seen?: number;
  /** True when the camera calibration gate capped this conclusion. */
  calibration_limited?: boolean;
  calibration_status?: string | null;
  calibration_version?: number | null;
}

export interface LiveCounts {
  objects_now: number;
  confirmed_now?: number;
  candidates_now?: number;
  tracks_seen: number;
  observations: number;
  frames: number;
  levels: Record<Level, number>;
}

export interface LiveFrame {
  live_id: string;
  session_id: string;
  frame_idx: number;
  ts_s: number;
  fps: number;
  width: number;
  height: number;
  calibrated: boolean;
  detections: number;
  tracks: LiveTrack[];
  counts: LiveCounts;
  elapsed_s: number;
  /** Stage 8.2 delivery state: sequencing, real latency and processing time. */
  transport?: LiveTransport;
}

export interface LiveTransport {
  frame_seq: number;
  expected_seq: number;
  next_frame_seq: number;
  received: number;
  dropped: number;
  out_of_order: number;
  latency_ms: number | null;
  avg_latency_ms: number | null;
  max_latency_ms: number | null;
  processing_ms: number;
  backlog_frames: number | null;
  gaps: { expected: number; received: number; missing: number }[];
}

export interface LiveSession {
  live_id: string;
  session_id: string;
  state: string;
  created_ts: string;
  frames: number;
  fps: number;
  width: number;
  height: number;
  observations: number;
  tracks_seen: number;
  levels: Record<Level, number>;
  elapsed_s: number;
  next_frame_seq?: number;
  scene_profile_id?: string | null;
  transport?: {
    received: number;
    dropped: number;
    out_of_order: number;
    avg_latency_ms: number | null;
    max_latency_ms: number | null;
    gaps: { expected: number; received: number; missing: number }[];
  };
  limits: { max_frames: number; max_frame_bytes: number };
}

export interface LiveStopResult {
  session_id: string;
  live_id: string;
  state: string;
  frames_processed: number;
  observations: number;
  tracks: number;
  levels: Record<Level, number>;
  fps: number;
  duration_s: number;
  wall_s: number;
  previews: number;
  started_ts: string;
  ended_ts: string;
  scene_profile_id?: string | null;
  frames_received?: number;
  dropped_frames?: number;
  out_of_order_frames?: number;
  avg_latency_ms?: number | null;
  max_latency_ms?: number | null;
}

export type JobState =
  | "queued"
  | "running"
  | "cancellation_requested"
  | "cancelled"
  | "completed"
  | "failed";

export interface JobResult {
  frames_processed: number;
  frame_width: number;
  frame_height: number;
  fps: number;
  tracks: number;
  observations: number;
  levels: LevelCounts;
  wall_s: number;
}

export interface JobSnapshot {
  job_id: string;
  session_id: string;
  state: JobState;
  stage: string;
  source: {
    kind: "sample" | "upload";
    ref: string;
    label: string;
    max_frames: number | null;
  };
  progress: {
    processed: number;
    total: number | null;
    percent: number | null;
    measured: boolean;
  };
  timings: {
    created_ts: string;
    started_ts: string | null;
    ended_ts: string | null;
    elapsed_s: number | null;
  };
  error: { code: string; message: string } | null;
  result: JobResult | null;
}

export interface JobList {
  total: number;
  count: number;
  jobs: JobSnapshot[];
}

export interface SessionArtifacts {
  retained: boolean;
  trajectories: boolean;
  structured_evidence: boolean;
  scene_calibration: boolean;
  preview_frames: number;
}

export interface SessionDetail extends SessionItem {
  artifacts: SessionArtifacts;
  media: { preview_frames: number; available: boolean; preview_stride: number | null };
  labels: { labels: number; evaluation_url: string };
  limitations: string[];
}

export interface PreviewFrameInfo {
  frame: number;
  ts_s: number;
  annotated_url: string;
  original_url: string;
}

export interface MediaResponse {
  session: string;
  available: boolean;
  preview_stride: number | null;
  preview_count: number;
  source_resolution: { width: number; height: number } | null;
  frames: PreviewFrameInfo[];
  annotated_video: { available: boolean; reason: string };
  notes: string[];
}

export interface EvaluationMetrics {
  tp: number;
  fp: number;
  fn: number;
  tn: number;
  precision: number;
  recall: number;
  f1: number;
  fpr: number;
  accuracy: number;
  n_labeled: number;
  /** ROC-AUC of the ranked fused score; null when no ranked scores exist. */
  roc_auc?: number | null;
}

export interface RocPoint {
  fpr: number;
  tpr: number;
}

/** Measured counts returned by the explicit data purge. */
export interface PurgedCounts {
  sessions: number;
  events: number;
  tracks: number;
  points: number;
  calibration: number;
  labels: number;
  runs: number;
  artifacts: number;
  uploads: number;
  live_cancelled: number;
}

export interface PurgeResponse {
  purged: PurgedCounts;
}

export interface ObjectEvidenceItem {
  track_id: number;
  event_id: number;
  requested_frame: number;
  retained_frame: number;
  frame_offset: number;
  level: Level;
  fused_score: number | null;
  speed_px_s: number | null;
  direction_deg: number | null;
  summary: string;
  window_px: number;
  centroid: { x: number; y: number };
  crop_url: string;
}

export interface ObjectEvidenceResponse {
  session: string;
  available: boolean;
  count: number;
  irregular_objects: number;
  ranked_objects: number;
  preview_frames: number;
  preview_stride: number | null;
  window_rule: string;
  items: ObjectEvidenceItem[];
  source: string;
  note: string;
}

export interface EvaluationResponse {
  session: string;
  available: boolean;
  computable: boolean;
  metrics: EvaluationMetrics | null;
  reason: string | null;
  labeled_observations: number;
  total_observations: number;
  unlabeled_observations: number;
  coverage: number | null;
  label_counts: Record<string, number>;
  predicted_positive: number;
  positive_rule: string;
  /** Measured ROC operating points, absent when scores cannot be ranked. */
  roc_curve?: RocPoint[];
  roc_score_source?: string | null;
}

export interface EventInspection {
  frame: number;
  timestamp_s: number | null;
  box: {
    available: true;
    frame: number;
    x: number;
    y: number;
    width: number;
    height: number;
    centroid: [number, number];
    exact_frame: boolean;
  } | null;
  box_reason: string | null;
  trajectory: {
    available: boolean;
    points: number;
    nearest_frame: number | null;
    path: {
      frame: number;
      x: number | null;
      y: number | null;
      level: string | null;
      speed_px_s: number | null;
      direction_deg: number | null;
      box_w?: number | null;
      box_h?: number | null;
    }[];
  };
  preview: {
    available: boolean;
    frame: number | null;
    frame_url: string | null;
    distance_frames: number | null;
    note: string;
  };
}

export interface EventBaseline {
  available: boolean;
  reason?: string;
  ready?: boolean;
  samples?: number | null;
  tracks?: number | null;
  observed_seconds?: number | null;
  speed_p10_px_s?: number | null;
  speed_p50_px_s?: number | null;
  speed_p90_px_s?: number | null;
  dominant_directions?: string[];
  zone_threshold_s?: number | null;
  source?: string;
  captured_ts?: string | null;
}

export interface LabelsWriteResponse {
  session: string;
  saved: number;
  evaluation: EvaluationResponse;
}

export interface LabelsClearResponse {
  session: string;
  cleared: number;
  evaluation: EvaluationResponse;
}

/* --------------------------------------------- Stage 7 camera scene profiles */
export type SceneType =
  | "banking"
  | "college_campus"
  | "restricted_area"
  | "general_security";

export type CalibrationStatus =
  | "not_started"
  | "warming_up"
  | "calibrated"
  | "reset"
  | "superseded";

export interface SceneZone {
  zone_id: string;
  name: string;
  zone_type: string;
  dwell_seconds: number;
  severity: string;
  allowed_classes: string[];
  rect: [number, number, number, number] | null;
  polygon: [number, number][];
  description: string;
  enabled: boolean;
}

export interface SceneRule {
  rule: string;
  enabled: boolean;
  params: Record<string, unknown>;
}

export interface SceneProfile {
  profile_id: string;
  name: string;
  scene_type: SceneType;
  camera: { camera_id: string; label: string; location: string };
  allowed_classes: string[];
  zones: SceneZone[];
  zone_count: number;
  movement: {
    normal_directions: number[];
    tolerance_deg: number;
    source: string;
  };
  speed_distribution: {
    samples: number;
    p10: number | null;
    p50: number | null;
    p90: number | null;
    mean: number | null;
    std: number | null;
    source: string;
  };
  dwell: { typical_seconds: number; source: string };
  rules: SceneRule[];
  severity_defaults: Record<string, string>;
  calibration: {
    warmup_seconds: number;
    min_samples: number;
    min_tracks: number;
    status: CalibrationStatus;
    version?: number;
    started_ts?: string | null;
    completed_ts?: string | null;
  };
  notes: string[];
  created_ts: string | null;
  updated_ts: string | null;
}

export interface SceneProfileList {
  count: number;
  profiles: SceneProfile[];
}

export interface SceneZoneTemplate {
  name: string;
  zone_type: string;
  description: string;
  dwell_seconds: number;
  severity: string;
  allowed_classes: string[];
}

export interface SceneTemplate {
  id: SceneType;
  name: string;
  setting: string;
  description: string;
  zones: number;
  rules: string[];
  allowed_classes: string[];
  zone_templates: SceneZoneTemplate[];
  notes: string[];
}

export interface SceneTemplateList {
  count: number;
  templates: SceneTemplate[];
  note: string;
}

export interface CalibrationSufficiency {
  score: number;
  label: "sufficient" | "partial" | "insufficient";
  samples: number;
  tracks: number;
  observed_seconds: number;
  required: {
    min_samples: number;
    min_tracks: number;
    warmup_seconds: number;
  };
  met: Record<string, boolean>;
  ratios: Record<string, number>;
}

export interface CalibrationState {
  profile_id: string;
  camera_id: string;
  version: number;
  status: CalibrationStatus;
  started_ts: string | null;
  completed_ts: string | null;
  reset_ts: string | null;
  reset_reason: string | null;
  source: string | null;
  source_session: string | null;
  derived_from_session: boolean;
  requirements: { warmup_seconds: number; min_samples: number; min_tracks: number };
  sufficiency: CalibrationSufficiency;
  speed: {
    samples: number;
    p10: number | null;
    p50: number | null;
    p90: number | null;
    mean: number | null;
    std: number | null;
  };
  direction_hist: Record<string, number>;
  normal_directions: number[];
  n_samples: number;
  n_tracks: number;
  observed_seconds: number;
  notes: string[];
}

export interface CalibrationGate {
  profile_id: string;
  camera_id: string | null;
  allowed: boolean;
  status: CalibrationStatus;
  version: number | null;
  max_level: "Suspicious" | null;
  note: string | null;
  sufficiency?: CalibrationSufficiency;
}

export interface CalibrationHistoryItem {
  version: number;
  status: CalibrationStatus;
  started_ts: string | null;
  completed_ts: string | null;
  reset_ts: string | null;
  n_samples: number;
  n_tracks: number;
  sufficiency: number;
  source: string | null;
}

export interface SceneCalibrationStatus {
  profile_id: string;
  camera: { camera_id: string; label: string; location: string };
  scene_type: SceneType;
  calibration: CalibrationState | null;
  gate: CalibrationGate;
  history: CalibrationHistoryItem[];
  scene_types: SceneType[];
}

export interface SceneProfileResponse {
  profile: SceneProfile;
  calibration: SceneCalibrationStatus;
}

/* ------------------------------------------- Stage 9 cameras and operations */
export type CameraKind = "fixed" | "webcam" | "rtsp" | "file";
export type CameraConnection =
  | "streaming"
  | "processing"
  | "reconnecting"
  | "idle"
  | "disabled"
  | "not_configured";

export interface CameraOperationalState {
  connection: CameraConnection;
  streaming: boolean;
  processing: boolean;
  jobs: { job_id: string; state: string; stage: string; processed: number }[];
  live_captures: { live_id: string; session_id: string; frames: number; fps: number }[];
  rtsp_captures: {
    rtsp_id: string;
    state: string;
    connected: boolean;
    frames: number;
    fps: number;
    read_failures: number;
  }[];
  credential_configured: boolean;
  credential_problem: string | null;
  video_retention_days: number;
}

export interface CameraItem {
  camera_id: string;
  label: string | null;
  location: string | null;
  kind: CameraKind;
  scene_profile_id: string | null;
  credential_ref: string | null;
  has_credential_reference: boolean;
  enabled: boolean;
  created_ts: string;
  updated_ts: string;
  profile: {
    profile_id: string;
    name: string;
    scene_type: SceneType;
    camera_id: string;
    zones: number;
    rules: string[];
    calibration_status: CalibrationStatus;
  } | null;
  calibration: {
    status: CalibrationStatus;
    gate: CalibrationGate | null;
    sufficiency: CalibrationSufficiency | null;
  };
  state: CameraOperationalState;
  sessions: number;
  last_session_ts: string | null;
  secret_policy: string;
}

export interface CameraList {
  count: number;
  cameras: CameraItem[];
  connected: number;
  processing: number;
  retention_days: number;
  note: string;
}

export interface OperationsPayload {
  generated_ts: string;
  session: SessionDetail | null;
  session_id: string | null;
  cameras: {
    total: number;
    streaming: number;
    processing: number;
    items: {
      camera_id: string;
      label: string | null;
      kind: CameraKind;
      connection: CameraConnection;
      processing: boolean;
      streaming: boolean;
      scene_profile_id: string | null;
      calibration_status: CalibrationStatus;
      calibration_allowed: boolean;
      sessions: number;
      last_session_ts: string | null;
    }[];
  };
  active: {
    jobs: JobSnapshot[];
    live_captures: LiveSession[];
    rtsp_captures: { rtsp_id: string; camera_id: string; state: string }[];
    count: number;
  };
  objects: ObservationItem[];
  movement: {
    normal_tracks: number;
    unusual_tracks: number;
    anomaly_observations: number;
    unusual_objects: ObservationItem[];
    note: string;
  };
  alerts: AlertItem[];
  baseline: {
    available: boolean;
    reason?: string;
    ready?: boolean;
    samples?: number | null;
    speed_p90_px_s?: number | null;
    dominant_directions?: string[];
    captured_ts?: string | null;
  };
  notes: string[];
}

/* ---------------------------------------------------- authentication (11) */
export type Role = "administrator" | "security_operator" | "viewer" | "auditor";

export interface AuthUser {
  username: string;
  display_name: string | null;
  role: Role;
  role_label: string;
  active: boolean;
  created_ts: string;
  updated_ts: string;
  last_login_ts: string | null;
  password_changed_ts: string;
}

export interface AuthStatus {
  auth_enabled: boolean;
  mode: string;
  needs_setup: boolean;
  authenticated: boolean;
  user: AuthUser | null;
  role?: Role;
  role_label?: string;
  permissions: string[];
  csrf_token: string | null;
  expires_ts: string | null;
  cookie_secure: boolean;
  roles?: { id: Role; label: string }[];
}

export interface UserList {
  count: number;
  users: AuthUser[];
  roles: { id: Role; label: string }[];
  permissions: { id: string; description: string }[];
}

export interface AuditEntry {
  id: number;
  ts_utc: string;
  method: string;
  path: string;
  status: number | null;
  client: string | null;
  actor: string | null;
  actor_user: string | null;
  actor_role: string | null;
  action: string | null;
}

export interface AuditList {
  count: number;
  limit: number;
  offset: number;
  entries: AuditEntry[];
  note: string;
}

/* ------------------------------------------------ evaluation datasets (12) */
export interface EvaluationRun {
  run_id: string;
  dataset_id: string;
  dataset_name: string | null;
  status: string;
  created_utc: string;
  model_version: Record<string, unknown> | null;
  config: Record<string, unknown> | null;
  metrics: {
    detection?: {
      precision?: number | null;
      recall?: number | null;
      f1?: number | null;
      mean_average_precision?: number | null;
      mean_average_precision_reason?: string | null;
      per_class?: Record<string, { tp: number; fp: number; fn: number; precision: number | null; recall: number | null; f1: number | null }>;
    };
    tracking?: {
      id_switches?: number | null;
      track_continuity?: number | null;
      fragmented_tracks?: number | null;
      mean_track_coverage?: number | null;
    };
    anomaly?: {
      precision?: number | null;
      recall?: number | null;
      f1?: number | null;
      false_positive_rate?: number | null;
      roc_auc?: number | null;
      roc_auc_reason?: string | null;
      event_level?: { tp: number; fp: number; fn: number; precision: number | null; recall: number | null; f1: number | null; duplicate_alerts: number };
      detection_delay?: { available: boolean; mean_frames: number | null; median_frames: number | null; reason: string | null };
    };
  } | null;
  confusion_matrix: Record<string, unknown> | null;
  errors: Record<string, unknown> | null;
  report_path: string | null;
  evaluation_path: string | null;
  predictions_path: string | null;
  iou_threshold: number | null;
  videos: number | null;
  frames: number | null;
  split: string | null;
  independent_validation: boolean;
  notes: string | null;
}

export interface EvaluationDatasetStatus {
  configured: boolean;
  manifest_path: string;
  template_path: string;
  instructions_path: string;
  categories: { id: string; label: string }[];
  conditions: string[];
  splits: string[];
  accuracy_status: string;
  accuracy_reason: string;
  dataset: { dataset_id: string; name: string; description?: string | null; license?: string | null; consent?: string | null; path: string } | null;
  videos: number;
  by_category: Record<string, number>;
  by_split: Record<string, number>;
  missing_files: string[];
  runs: EvaluationRun[];
  error?: string;
  note?: string;
}

/* ------------------------------------------------------- operator status */
export interface OperatorStatus {
  generated_ts: string;
  environment: string;
  overall: "ok" | "degraded";
  backend: { ok: boolean; status: string; version: string; uptime_s: number };
  database: {
    engine: string;
    file: string;
    exists: boolean;
    ok: boolean;
    schema?: number;
    pending?: number[];
    journal_mode?: string;
    bytes?: number;
    wal_present?: boolean;
    note?: string;
    error?: string;
  };
  model: {
    ok: boolean;
    name: string;
    available: boolean;
    backend: string;
    load_ms: number | null;
    input_size: number;
    error?: string | null;
    note: string;
  };
  jobs: {
    active: number;
    queued: number;
    running: number;
    workers: number | null;
    max_queued: number | null;
    active_jobs: {
      job_id: string;
      session_id: string;
      state: string;
      stage: string;
      processed: number;
      percent: number | null;
    }[];
    recent_completed: { job_id: string; session_id: string; ended_ts: string | null }[];
    failures: {
      job_id: string;
      session_id: string;
      ended_ts: string | null;
      code: string | null;
      message: string | null;
    }[];
    failure_count: number;
  };
  cameras: {
    ok: boolean;
    total: number;
    streaming: number;
    processing: number;
    by_connection: Record<string, number>;
    items: {
      camera_id: string;
      label: string | null;
      kind: string | null;
      enabled: boolean;
      connection: string | null;
      last_session_ts: string | null;
    }[];
    error?: string;
  };
  last_analysis: {
    session: string;
    source: string | null;
    kind: string | null;
    frames: number | null;
    ended_ts: string;
  } | null;
  storage: {
    ok: boolean;
    data_dir_writable: boolean;
    disk: { total_bytes?: number; free_bytes?: number; used_bytes?: number; error?: string };
    database_bytes: number;
    uploads: { bytes: number; files: number; truncated: boolean };
    output: { bytes: number; files: number; truncated: boolean };
    note: string;
  };
  retention: {
    session_retention_days: number;
    upload_retention_hours: number;
    audit_retention_days: number;
    sessions_enabled: boolean;
    note: string;
  };
  maintenance: {
    enabled: boolean;
    interval_hours: number;
    backup_interval_hours: number;
    keep: number;
    backup_count: number;
    latest_backup: {
      name: string;
      bytes: number;
      modified_ts: string;
      sha256_present: boolean;
    } | null;
    last_run_ts: string | null;
    last_backup_ts: string | null;
    last_backup_name: string | null;
    last_error: string | null;
    runs: number;
    note: string;
  };
  errors: {
    total: number;
    stored: number;
    by_class: Record<string, number>;
    recent: {
      ts: string;
      request_id: string;
      method: string;
      path: string;
      status: number;
      error_class: string;
      message: string;
    }[];
    note: string;
  };
  security: {
    https_only: boolean;
    auth_mode: string;
    cookie_secure: boolean;
    cookie_samesite: string;
    cors_origins: string[];
    rate_limit_per_min: string | number;
    upload_rate_per_min: string | number;
    max_upload_mb: string | number;
    note: string;
  };
  live_captures: number;
  rtsp_captures: number;
  note: string;
}
