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

export type ReviewStatus = "confirm" | "false_positive" | "needs_review";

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
  zone_events?: ZoneEvent[];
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
