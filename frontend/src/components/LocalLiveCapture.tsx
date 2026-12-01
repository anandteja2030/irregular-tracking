import { useCallback, useEffect, useRef, useState } from "react";
import { MetricCard, MetricGrid } from "./MetricCard";
import { Panel } from "./Panel";
import { LevelBadge, LevelMeter } from "./SessionBits";
import { EmptyState } from "./StateViews";
import { PlayIcon, StopIcon } from "./icons";
import {
  COLOUR_HEX,
  CONFIRMED_FRAMES,
  LocalVisionEngine,
  headingArrow,
  type LocalFrame,
  type LocalTrack,
} from "../lib/browserVision";
import { cameraErrorMessage, liveElapsed } from "../lib/live";
import {
  detectionColour,
  detectObjectsIn,
  loadObjectDetector,
  type DetectedObject,
} from "../lib/objectDetector";
import { saveLiveSession } from "../lib/local/pipeline";
import type { StoredObservation, StoredPreview } from "../lib/local/store";
import type { Level } from "../lib/types";

type Phase = "idle" | "starting" | "live" | "error";

/** Frames analysed per second. One thread drives both the video element and
 *  this loop, so the budget stays below the camera's own rate. */
const TARGET_FPS = 10;
/** Analysis width: small enough to stay a few milliseconds per frame, wide
 *  enough to resolve a person across a room. */
const ANALYSIS_WIDTH = 400;

const LEVEL_HEX: Record<Level, string> = {
  Normal: "#4fe3ff",
  Suspicious: "#ffc857",
  Irregular: "#ff5d6c",
};

const NO_CAMERA_API =
  "This browser does not expose a camera API. Use a recent Chrome, Edge, Firefox or Safari, and open the page over https or localhost.";

/**
 * Ask for a camera without assuming a device.
 *
 * A single `getUserMedia` call with a device id or `facingMode` fails outright
 * on browsers that treat the constraint as required, and desktop webcams have
 * no `environment` camera at all. Each attempt relaxes the request instead, so
 * a machine with any working camera gets a stream. A permission refusal is not
 * retried: the answer will not change.
 */
export async function openCamera(deviceId: string): Promise<MediaStream> {
  if (!navigator.mediaDevices?.getUserMedia) {
    throw Object.assign(new Error(NO_CAMERA_API), { name: "NotSupportedError" });
  }
  const sized = { width: { ideal: 1280 }, height: { ideal: 720 } };
  const attempts: MediaStreamConstraints[] = [];
  if (deviceId) attempts.push({ video: { deviceId: { exact: deviceId }, ...sized }, audio: false });
  attempts.push({ video: { ...sized, facingMode: { ideal: "environment" } }, audio: false });
  attempts.push({ video: { ...sized }, audio: false });
  attempts.push({ video: true, audio: false });

  let lastError: unknown = null;
  for (const constraints of attempts) {
    try {
      return await navigator.mediaDevices.getUserMedia(constraints);
    } catch (error) {
      lastError = error;
      const name = (error as { name?: string } | null)?.name ?? "";
      if (name === "NotAllowedError" || name === "SecurityError" || name === "NotReadableError") {
        throw error;
      }
    }
  }
  throw lastError ?? new Error("No camera could be opened.");
}

interface LocalLiveCaptureProps {
  /** Reports capture activity so a host page can disable other intake. */
  onActiveChange?: (active: boolean) => void;
  /** Suppresses the page-level capture protocol copy when hosted elsewhere. */
  title?: string;
  /** Called with the stored session id after “Stop & save”. */
  onFinished?: (sessionId: string) => void;
}

interface Recorder {
  observations: StoredObservation[];
  previews: StoredPreview[];
  frameIndex: number;
  startedMs: number;
  startedTs: string;
  label: string;
  width: number | null;
  height: number | null;
  fps: number | null;
}

/** JPEG of what the operator sees: the frame, optionally with the boxes. */
function stageSnapshot(
  video: HTMLVideoElement,
  tracks: LocalTrack[],
  frameWidth: number,
  frameHeight: number,
  annotate: boolean,
): string | null {
  const sourceWidth = video.videoWidth;
  const sourceHeight = video.videoHeight;
  if (!sourceWidth || !sourceHeight) return null;
  const width = Math.min(560, sourceWidth);
  const ratio = width / sourceWidth;
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = Math.max(1, Math.round(sourceHeight * ratio));
  const context = canvas.getContext("2d");
  if (!context) return null;
  context.drawImage(video, 0, 0, canvas.width, canvas.height);
  if (annotate) {
    const kx = frameWidth > 0 ? canvas.width / frameWidth : 1;
    const ky = frameHeight > 0 ? canvas.height / frameHeight : 1;
    context.lineWidth = 2;
    context.font = "600 11px ui-monospace, monospace";
    for (const track of tracks) {
      if (track.frames < CONFIRMED_FRAMES) continue;
      const [bx, by, bw, bh] = track.box;
      context.strokeStyle = LEVEL_HEX[track.level];
      context.strokeRect(bx * kx, by * ky, bw * kx, bh * ky);
      context.fillStyle = LEVEL_HEX[track.level];
      context.fillText(`T${String(track.id).padStart(2, "0")}`, bx * kx + 2, Math.max(10, by * ky - 3));
    }
  }
  return canvas.toDataURL("image/jpeg", 0.6);
}

/**
 * Live webcam analysis that runs entirely in the browser.
 *
 * The GitHub Pages build has no analysis service behind it, so this component
 * does the work locally: frames are read from the video element into a canvas,
 * measured, and drawn back over the video. Nothing is uploaded; stopping the
 * capture stores the measured run as a session in this browser.
 */
interface OverlayGeometry {
  x: number;
  y: number;
  w: number;
  h: number;
  cx: number;
  cy: number;
}

/** One detected object's eased outline, plus the class label drawn with it. */
interface DetectionGeometry extends OverlayGeometry {
  label: string;
  score: number;
}

export function LocalLiveCapture({
  onActiveChange,
  title = "Camera",
  onFinished,
}: LocalLiveCaptureProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const overlayRef = useRef<HTMLCanvasElement | null>(null);
  const captureRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const engineRef = useRef<LocalVisionEngine | null>(null);
  const timerRef = useRef<number | null>(null);
  const runningRef = useRef(false);
  /** Boxes currently drawn, eased toward the latest measurement. */
  const shownRef = useRef(new Map<number, OverlayGeometry>());
  const targetsRef = useRef(new Map<number, OverlayGeometry>());
  const detectionShownRef = useRef(new Map<string, DetectionGeometry>());
  const detectionTargetsRef = useRef(new Map<string, DetectionGeometry>());
  const overlayTracksRef = useRef<LocalTrack[]>([]);
  const detectorReadyRef = useRef(false);
  const detectingRef = useRef(false);
  const detectionsRef = useRef<DetectedObject[]>([]);
  const detectionTimerRef = useRef<number | null>(null);
  const lastDetectionSignatureRef = useRef("");
  const lastUiAtRef = useRef(0);
  const lastHudAtRef = useRef(0);
  const overlayPaintRef = useRef(0);
  const overlayScaleRef = useRef({ kx: 1, ky: 1, scale: 1 });
  const animRef = useRef<number | null>(null);

  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState<string | null>(null);
  const [frame, setFrame] = useState<LocalFrame | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [aspect, setAspect] = useState("16 / 9");
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [deviceId, setDeviceId] = useState("");
  const [measuredFps, setMeasuredFps] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [detectorState, setDetectorState] = useState<"idle" | "loading" | "ready" | "unavailable">(
    "idle",
  );
  const [detections, setDetections] = useState<DetectedObject[]>([]);
  const [detectionScanned, setDetectionScanned] = useState(false);

  const startedAtRef = useRef(0);
  /** Start times of recent analysed frames, for a wall-clock frame rate. */
  const stepTimesRef = useRef<number[]>([]);
  const recorderRef = useRef<Recorder | null>(null);
  const [saving, setSaving] = useState(false);

  const stopLoop = useCallback(() => {
    runningRef.current = false;
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    if (detectionTimerRef.current !== null) {
      window.clearTimeout(detectionTimerRef.current);
      detectionTimerRef.current = null;
    }
    if (animRef.current !== null) {
      window.cancelAnimationFrame(animRef.current);
      animRef.current = null;
    }
    shownRef.current.clear();
    targetsRef.current.clear();
    detectionShownRef.current.clear();
    detectionTargetsRef.current.clear();
  }, []);

  const stopCamera = useCallback(() => {
    stopLoop();
    const stream = streamRef.current;
    if (stream) stream.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    const video = videoRef.current;
    if (video) video.srcObject = null;
  }, [stopLoop]);

  useEffect(
    () => () => {
      stopCamera();
      onActiveChange?.(false);
    },
    [onActiveChange, stopCamera],
  );

  const paintOverlay = useCallback(() => {
    const canvas = overlayRef.current;
    if (!canvas) return;
    const context = canvas.getContext("2d");
    if (!context) return;
    const { scale } = overlayScaleRef.current;
    context.clearRect(0, 0, canvas.width, canvas.height);
    // Detected objects first: their class and confidence is what the operator
    // asked to see, and the motion track's verdict box is drawn on top.
    for (const detected of detectionShownRef.current.values()) {
      const colour = detectionColour(detected.label);
      context.save();
      context.setLineDash([6, 4]);
      context.lineWidth = Math.max(1.4, 1.4 * scale);
      context.strokeStyle = colour;
      context.globalAlpha = 0.95;
      context.strokeRect(detected.x, detected.y, detected.w, detected.h);
      context.restore();
      const detectionLabel = `${detected.label} ${detected.score.toFixed(2)}`;
      context.font = `600 ${Math.round(11 * scale)}px "JetBrains Mono", ui-monospace, monospace`;
      const textWidth = context.measureText(detectionLabel).width;
      const pad = 4 * scale;
      const labelHeight = 15 * scale;
      const labelY = Math.max(0, detected.y - labelHeight - scale);
      context.fillStyle = "rgba(4, 5, 8, 0.78)";
      context.fillRect(detected.x, labelY, textWidth + pad * 2, labelHeight);
      context.fillStyle = colour;
      context.fillText(detectionLabel, detected.x + pad, labelY + labelHeight - 4 * scale);
    }
    for (const track of overlayTracksRef.current) {
      const shown = shownRef.current.get(track.id);
      if (!shown) continue;
      const colour = LEVEL_HEX[track.level];
      const { x, y, w, h } = shown;
      // A short trail, and none at all when the object is nearly still: a long
      // tail behind a slow walk reads as clutter over the video.
      if (track.trail.length > 1 && track.speedPxS > 3) {
        context.save();
        context.strokeStyle = colour;
        context.globalAlpha = 0.5;
        context.lineWidth = Math.max(1.5, 1.6 * scale);
        context.beginPath();
        track.trail.slice(-12).forEach((trailPoint, index) => {
          const tx = trailPoint[0] * overlayScaleRef.current.kx;
          const ty = trailPoint[1] * overlayScaleRef.current.ky;
          if (index === 0) context.moveTo(tx, ty);
          else context.lineTo(tx, ty);
        });
        context.stroke();
        context.restore();
      }
      context.lineWidth = 1.6 * scale;
      context.strokeStyle = colour;
      context.globalAlpha = 0.6;
      context.strokeRect(x, y, w, h);
      context.globalAlpha = 1;
      const cx = shown.cx;
      const cy = shown.cy;
      context.beginPath();
      context.arc(cx, cy, 3 * scale, 0, Math.PI * 2);
      context.fillStyle = colour;
      context.fill();
      if (track.directionDeg !== null && track.speedPxS > 1) {
        const radians = (track.directionDeg * Math.PI) / 180;
        const length = Math.max(14, Math.min(40, 10 + track.speedPxS / 12)) * scale;
        context.beginPath();
        context.moveTo(cx, cy);
        context.lineTo(cx + Math.cos(radians) * length, cy + Math.sin(radians) * length);
        context.strokeStyle = colour;
        context.lineWidth = 2 * scale;
        context.stroke();
      }
      // Compact tag: an identity, a verdict and the score. The colour name is
      // in the object card below; repeating it on the video covered the view.
      const label = `T${String(track.id).padStart(2, "0")} ${
        track.level === "Irregular" ? "IRR" : track.level === "Suspicious" ? "SUS" : "NRM"
      } ${track.score.toFixed(2)}`;
      context.font = `600 ${Math.round(10 * scale)}px "JetBrains Mono", ui-monospace, monospace`;
      const textWidth = context.measureText(label).width;
      const pad = 4 * scale;
      const labelHeight = 15 * scale;
      const labelY = Math.max(0, y - labelHeight - scale);
      context.fillStyle = "rgba(4, 5, 8, 0.8)";
      context.fillRect(x, labelY, textWidth + pad * 2, labelHeight);
      context.fillStyle = colour;
      context.fillText(label, x + pad, labelY + labelHeight - 4 * scale);
    }
  }, []);

  /** Ease every box toward its latest measurement and repaint at frame rate. */
  const animateOverlay = useCallback(() => {
    if (animRef.current !== null) return;
    const tick = (time: number) => {
      animRef.current = null;
      const ease = 0.22;
      for (const [id, target] of targetsRef.current) {
        const shown = shownRef.current.get(id);
        if (!shown) {
          shownRef.current.set(id, { ...target });
          continue;
        }
        shown.x += (target.x - shown.x) * ease;
        shown.y += (target.y - shown.y) * ease;
        shown.w += (target.w - shown.w) * ease;
        shown.h += (target.h - shown.h) * ease;
        shown.cx += (target.cx - shown.cx) * ease;
        shown.cy += (target.cy - shown.cy) * ease;
      }
      for (const id of [...shownRef.current.keys()]) {
        if (!targetsRef.current.has(id)) shownRef.current.delete(id);
      }
      for (const [key, target] of detectionTargetsRef.current) {
        const shown = detectionShownRef.current.get(key);
        if (!shown) {
          detectionShownRef.current.set(key, { ...target });
          continue;
        }
        shown.x += (target.x - shown.x) * ease;
        shown.y += (target.y - shown.y) * ease;
        shown.w += (target.w - shown.w) * ease;
        shown.h += (target.h - shown.h) * ease;
        shown.cx += (target.cx - shown.cx) * ease;
        shown.cy += (target.cy - shown.cy) * ease;
        shown.score += (target.score - shown.score) * ease;
        shown.label = target.label;
      }
      for (const key of [...detectionShownRef.current.keys()]) {
        if (!detectionTargetsRef.current.has(key)) detectionShownRef.current.delete(key);
      }
      // Repaint at ~30 fps instead of the display refresh: a 1280×720 overlay
      // redrawn 60 times a second is what starves the analysis loop on laptops.
      if (time - overlayPaintRef.current >= 32) {
        overlayPaintRef.current = time;
        paintOverlay();
      }
      if (runningRef.current) animRef.current = window.requestAnimationFrame(tick);
    };
    animRef.current = window.requestAnimationFrame(tick);
  }, [paintOverlay]);

  const drawOverlay = useCallback(
    (
      tracks: LocalTrack[],
      frameWidth: number,
      frameHeight: number,
      width: number,
      height: number,
      objects: DetectedObject[],
    ) => {
      const canvas = overlayRef.current;
      if (!canvas) return;
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
      }
      // Track geometry is in analysis-frame pixels, which are smaller than the
      // video: every coordinate, trail point and arrow is scaled up or the boxes
      // land at the wrong size and position.
      const kx = frameWidth > 0 ? width / frameWidth : 1;
      const ky = frameHeight > 0 ? height / frameHeight : 1;
      const scale = Math.max(1, canvas.width / 480);
      overlayScaleRef.current = { kx, ky, scale };
      overlayTracksRef.current = tracks;
      const targets = new Map<number, OverlayGeometry>();
      for (const track of tracks) {
        const [bx, by, bw, bh] = track.box;
        targets.set(track.id, {
          x: bx * kx,
          y: by * ky,
          w: bw * kx,
          h: bh * ky,
          cx: track.centroid[0] * kx,
          cy: track.centroid[1] * ky,
        });
      }
      targetsRef.current = targets;
      // Detector boxes are already in source-video pixels, which is exactly
      // the overlay's own coordinate space.
      const detectionTargets = new Map<string, DetectionGeometry>();
      objects.forEach((object, index) => {
        detectionTargets.set(`${object.label}:${index}`, {
          x: object.box[0],
          y: object.box[1],
          w: object.box[2],
          h: object.box[3],
          cx: object.box[0] + object.box[2] / 2,
          cy: object.box[1] + object.box[3] / 2,
          label: object.label,
          score: object.score,
        });
      });
      detectionTargetsRef.current = detectionTargets;
      animateOverlay();
    },
    [animateOverlay],
  );

  /** Frame rate measured over the last three seconds of wall-clock time. */
  const frameRate = useCallback((): number | null => {
    const times = stepTimesRef.current;
    if (times.length < 2) return null;
    const span = (times[times.length - 1] - times[0]) / 1000;
    if (span <= 0) return null;
    return (times.length - 1) / span;
  }, []);

  /**
   * Object detection runs beside the motion loop, not inside it. One
   * inference takes tens of milliseconds on a GPU and can take a second on a
   * weak CPU; either way it must not decide how often frames are analysed.
   */
  const runDetection = useCallback(() => {
    const tick = async () => {
      detectionTimerRef.current = null;
      if (!runningRef.current) return;
      const video = videoRef.current;
      if (detectorReadyRef.current && video && video.readyState >= 2 && !detectingRef.current) {
        detectingRef.current = true;
        const found = await detectObjectsIn(video);
        detectingRef.current = false;
        if (runningRef.current) {
          setDetectionScanned(true);
          detectionsRef.current = found;
          const signature = found
            .map((object) => `${object.label}:${Math.round(object.score * 20)}`)
            .join("|");
          if (signature !== lastDetectionSignatureRef.current) {
            lastDetectionSignatureRef.current = signature;
            setDetections(found);
          }
        }
      }
      if (runningRef.current) {
        detectionTimerRef.current = window.setTimeout(() => void tick(), 400);
      }
    };
    void tick();
  }, []);

  const step = useCallback(async () => {
    if (!runningRef.current) return;
    const video = videoRef.current;
    const capture = captureRef.current;
    const engine = engineRef.current;
    if (!video || !capture || !engine || video.readyState < 2) {
      timerRef.current = window.setTimeout(() => void step(), 120);
      return;
    }

    const now = performance.now();
    const sourceWidth = video.videoWidth;
    const sourceHeight = video.videoHeight;
    if (!sourceWidth || !sourceHeight) {
      timerRef.current = window.setTimeout(() => void step(), 120);
      return;
    }
    const width = Math.min(ANALYSIS_WIDTH, sourceWidth);
    const height = Math.max(2, Math.round((width / sourceWidth) * sourceHeight));
    if (capture.width !== width || capture.height !== height) {
      capture.width = width;
      capture.height = height;
    }
    const context = capture.getContext("2d", { willReadFrequently: true });
    if (!context) return;
    context.drawImage(video, 0, 0, width, height);
    const image = context.getImageData(0, 0, width, height);

    try {
      const result = engine.analyse(image, now);
      // React state at 5 fps keeps the page responsive; the overlay is drawn
      // from refs every analysed frame, so boxes still move smoothly.
      if (now - lastUiAtRef.current >= 200) {
        lastUiAtRef.current = now;
        setFrame(result);
      }
      drawOverlay(
        result.tracks.filter((track) => track.frames >= CONFIRMED_FRAMES),
        result.frameWidth,
        result.frameHeight,
        sourceWidth,
        sourceHeight,
        detectionsRef.current,
      );

      // Record the measured frame stream so “Stop & save” can persist a real
      // session: same observations, tracks and levels the panels show.
      const recorder = recorderRef.current;
      if (recorder) {
        const frameIndex = recorder.frameIndex;
        recorder.frameIndex += 1;
        const kx = sourceWidth / width;
        const ky = sourceHeight / height;
        for (const track of result.tracks) {
          if (track.frames < CONFIRMED_FRAMES) continue;
          recorder.observations.push({
            frame: frameIndex,
            ts: (now - recorder.startedMs) / 1000,
            trackId: track.id,
            level: track.level,
            score: track.score,
            rule: Math.min(1, Math.max(0, track.score * 2)),
            ml: null,
            scene: track.score,
            speed: track.speedPxS * kx,
            direction: track.directionDeg,
            areaPct: track.areaPct,
            colour: track.colour,
            box: [track.box[0] * kx, track.box[1] * ky, track.box[2] * kx, track.box[3] * ky],
            centroid: [track.centroid[0] * kx, track.centroid[1] * ky],
            seen: track.frames,
          });
        }
        recorder.width = sourceWidth;
        recorder.height = sourceHeight;
        recorder.fps = frameRate();
        if (frameIndex % 12 === 0 && recorder.previews.length < 40) {
          const annotated = stageSnapshot(video, result.tracks, width, height, true);
          const original = stageSnapshot(video, result.tracks, width, height, false);
          if (annotated && original) {
            recorder.previews.push({
              frame: frameIndex,
              tsS: (now - recorder.startedMs) / 1000,
              annotated,
              original,
            });
          }
        }
      }

      const times = stepTimesRef.current;
      times.push(now);
      while (times.length > 0 && now - times[0] > 3000) times.shift();
      if (now - lastHudAtRef.current >= 500) {
        lastHudAtRef.current = now;
        setMeasuredFps(frameRate());
        setElapsed((now - startedAtRef.current) / 1000);
      }
      setNotice(
        result.skipped ? "Illumination change detected — background model re-adapting." : null,
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Frame analysis failed.");
      setPhase("error");
      stopCamera();
      onActiveChange?.(false);
      return;
    }

    if (!runningRef.current) return;
    const budget = 1000 / TARGET_FPS;
    const spent = performance.now() - now;
    timerRef.current = window.setTimeout(() => void step(), Math.max(0, budget - spent));
  }, [drawOverlay, frameRate, onActiveChange, stopCamera]);

  const start = useCallback(async () => {
    setError(null);
    setNotice(null);
    setFrame(null);
    setMeasuredFps(null);
    setElapsed(0);
    setDetections([]);
    setDetectionScanned(false);
    detectionsRef.current = [];
    lastDetectionSignatureRef.current = "";
    lastUiAtRef.current = 0;
    lastHudAtRef.current = 0;
    detectionShownRef.current.clear();
    detectionTargetsRef.current.clear();
    setPhase("starting");
    onActiveChange?.(true);
    try {
      const stream = await openCamera(deviceId);
      streamRef.current = stream;
      const video = videoRef.current;
      if (!video) throw new Error("The video element is not mounted.");
      video.srcObject = stream;
      await video.play();
      const width = video.videoWidth;
      const height = video.videoHeight;
      if (width && height) setAspect(`${width} / ${height}`);

      engineRef.current = new LocalVisionEngine();
      // The COCO model is loaded in the background. Camera analysis starts
      // immediately; object boxes appear once the model is ready.
      if (detectorReadyRef.current) {
        setDetectorState("ready");
      } else {
        setDetectorState("loading");
        void loadObjectDetector().then((ready) => {
          detectorReadyRef.current = ready;
          setDetectorState(ready ? "ready" : "unavailable");
        });
      }
      recorderRef.current = {
        observations: [],
        previews: [],
        frameIndex: 0,
        startedMs: performance.now(),
        startedTs: new Date().toISOString(),
        label: devices.find((device) => device.deviceId === deviceId)?.label || "Live camera",
        width: null,
        height: null,
        fps: null,
      };
      startedAtRef.current = performance.now();
      stepTimesRef.current = [];
      runningRef.current = true;
      setPhase("live");
      void step();
      // Detection starts a moment after the camera so the first frames are
      // not competing with the model's own warm-up.
      detectionTimerRef.current = window.setTimeout(runDetection, 500);

      try {
        const listed = await navigator.mediaDevices.enumerateDevices();
        setDevices(listed.filter((device) => device.kind === "videoinput"));
      } catch {
        // Device labels are optional; the stream is already running.
      }
    } catch (cause) {
      setError(cameraErrorMessage(cause));
      setPhase("error");
      stopCamera();
      onActiveChange?.(false);
    }
  }, [deviceId, onActiveChange, runDetection, step, stopCamera]);

  /** Stop the camera and persist what the engine measured as a session. */
  const stopAndSave = useCallback(async () => {
    const recorder = recorderRef.current;
    recorderRef.current = null;
    stopCamera();
    setPhase("idle");
    onActiveChange?.(false);
    const canvas = overlayRef.current;
    const context = canvas?.getContext("2d");
    if (canvas && context) context.clearRect(0, 0, canvas.width, canvas.height);
    setDetections([]);
    detectionsRef.current = [];
    detectionShownRef.current.clear();
    detectionTargetsRef.current.clear();
    if (!recorder || recorder.observations.length === 0) {
      setNotice(
        "No moving objects were measured, so there was nothing to save. Detected objects are shown live; sessions persist measured motion.",
      );
      return;
    }
    setSaving(true);
    try {
      const session = await saveLiveSession({
        label: recorder.label,
        width: recorder.width,
        height: recorder.height,
        observations: recorder.observations,
        previews: recorder.previews,
        elapsedS: (performance.now() - recorder.startedMs) / 1000,
        startedTs: recorder.startedTs,
        measuredFps: recorder.fps,
      });
      onFinished?.(session.id);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The capture could not be saved.");
    } finally {
      setSaving(false);
    }
  }, [onActiveChange, onFinished, stopCamera]);

  useEffect(() => {
    if (phase !== "idle") return;
    if (!navigator.mediaDevices?.enumerateDevices) return;
    let cancelled = false;
    void navigator.mediaDevices
      .enumerateDevices()
      .then((listed) => {
        if (!cancelled) setDevices(listed.filter((device) => device.kind === "videoinput"));
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [phase]);

  // A region seen in a single frame is a candidate, not an object: it is what
  // camera noise and encoder updates look like. Confirm before listing it, and
  // keep the unconfirmed count visible rather than silently dropping it.
  const allTracks = frame?.tracks ?? [];
  const tracks = allTracks.filter((track) => track.frames >= CONFIRMED_FRAMES);
  const candidates = allTracks.length - tracks.length;
  const counts: Record<Level, number> = { Normal: 0, Suspicious: 0, Irregular: 0 };
  for (const track of tracks) counts[track.level] += 1;

  return (
    <>
      <Panel
        title={title}
        sub="Background subtraction · blob tracking · scene baseline"
        actions={
          phase === "live" || saving ? (
            <button
              type="button"
              className="btn btn--quiet btn--sm"
              onClick={() => void stopAndSave()}
              disabled={saving}
            >
              <span className="btn__icon">
                <StopIcon width={13} height={13} />
              </span>
              {saving ? "Saving session…" : "Stop & save"}
            </button>
          ) : (
            <button
              type="button"
              className="btn btn--primary btn--sm"
              onClick={() => void start()}
              disabled={phase === "starting"}
            >
              <span className="btn__icon">
                <PlayIcon width={13} height={13} />
              </span>
              {phase === "starting" ? "Starting…" : "Start camera"}
            </button>
          )
        }
      >
        <div className="live-camera">
          <div className="live-stage" style={{ aspectRatio: aspect }}>
            <video
              ref={videoRef}
              className="live-stage__video"
              playsInline
              muted
              autoPlay
              aria-label="Webcam preview"
            />
            <canvas ref={overlayRef} className="live-stage__overlay" aria-hidden="true" />
            <canvas ref={captureRef} style={{ display: "none" }} aria-hidden="true" />
            {phase !== "live" && (
              <div className="live-stage__placeholder">
                <p>
                  {phase === "starting"
                    ? "Waiting for the camera…"
                    : "Start the camera to analyse live frames on this device."}
                </p>
              </div>
            )}
            {phase === "live" && (
              <div className="live-hud mono" aria-live="off">
                <span className="live-hud__dot" aria-hidden="true" />
                {liveElapsed(elapsed)} · {tracks.length} {tracks.length === 1 ? "track" : "tracks"} ·{" "}
                {detections.length} {detections.length === 1 ? "object" : "objects"} ·{" "}
                {measuredFps?.toFixed(1) ?? "—"} fps
              </div>
            )}
          </div>

          <div className="live-setup" aria-label="Capture configuration">
            <label className="live-setup__field">
              <span className="mono">CAMERA</span>
              <select
                value={deviceId}
                onChange={(event) => setDeviceId(event.target.value)}
                disabled={phase === "live" || phase === "starting"}
              >
                <option value="">Default camera</option>
                {devices.map((device, index) => (
                  <option key={device.deviceId || index} value={device.deviceId}>
                    {device.label || `Camera ${index + 1}`}
                  </option>
                ))}
              </select>
            </label>

            <div className="hint">
              Two models run in this tab: an 80-class COCO detector boxes people and everyday
              objects, and the motion engine measures speed, heading and the scene-relative
              verdict. No frame is uploaded.
            </div>

            {notice && <p className="hint">{notice}</p>}
            {error && (
              <p className="hint" role="alert">
                {error}
              </p>
            )}
          </div>
        </div>
      </Panel>

      <MetricGrid columns={4} label="Measured live values">
        <MetricCard
          label="TRACKS"
          value={tracks.length}
          hint={
            frame
              ? `${frame.frameWidth}×${frame.frameHeight} frame${candidates ? ` · ${candidates} candidate` : ""}`
              : "no frame yet"
          }
          tone="accent"
        />
        <MetricCard
          label="FRAME RATE"
          value={measuredFps === null ? undefined : measuredFps.toFixed(1)}
          unit="fps"
          hint={`target ${TARGET_FPS} fps`}
        />
        <MetricCard
          label="PROCESS"
          value={frame ? frame.processMs.toFixed(1) : undefined}
          unit="ms"
          hint="time spent inside the engine for the last frame"
        />
        <MetricCard
          label="BASELINE"
          value={frame ? `${Math.round(frame.calibration.progress * 100)}` : undefined}
          unit="%"
          meter={frame?.calibration.progress ?? 0}
          hint={
            frame
              ? `${frame.calibration.samples}/${frame.calibration.needed} samples`
              : "starts after 3 frames"
          }
        />
      </MetricGrid>

      <Panel
        title="Detected objects"
        sub="80 COCO classes · EfficientDet-Lite0 · measured on this device"
        actions={<span className="tag mono">{detections.length}</span>}
      >
        {phase !== "live" && detections.length === 0 ? (
          <EmptyState
            compact
            title="Start the camera to detect objects"
            body="Point the camera at a person, chair, cup, laptop, phone or any of the 80 everyday classes. Each object is outlined with its class and confidence, even when it is not moving."
          />
        ) : detectorState === "loading" ? (
          <EmptyState
            compact
            title="Loading the on-device object model"
            body="A 7 MB detector is being read from this deployment and cached by the browser. Motion tracking is already running."
          />
        ) : detectorState === "unavailable" ? (
          <EmptyState
            compact
            title="Object detector unavailable in this browser"
            body="MediaPipe could not start here, so only motion tracks are reported. A recent Chrome, Edge, Firefox or Safari with WebGL enabled runs the detector."
          />
        ) : !detectionScanned ? (
          <EmptyState
            compact
            title="Scanning the scene for objects"
            body="The first detector pass is running in a background worker. Motion tracking and measured speed are already updating on the right."
          />
        ) : detections.length === 0 ? (
          <EmptyState
            compact
            title="No objects above 25% confidence in this frame"
            body="The detector reports only what it recognises. Move the camera across the room to bring more objects into view."
          />
        ) : (
          <div className="live-object-grid">
            {detections.map((object, index) => (
              <article
                key={`${object.label}:${index}`}
                className="live-object live-object--normal"
              >
                <header>
                  <span className="mono" style={{ color: detectionColour(object.label) }}>
                    {object.label}
                  </span>
                  <span className="tag mono">{Math.round(object.score * 100)}%</span>
                </header>
                <dl className="mono">
                  <div>
                    <dt>confidence</dt>
                    <dd>{object.score.toFixed(2)}</dd>
                  </div>
                  <div>
                    <dt>size</dt>
                    <dd>
                      {object.box[2]}×{object.box[3]}
                    </dd>
                  </div>
                  <div>
                    <dt>centre</dt>
                    <dd>
                      {Math.round(object.box[0] + object.box[2] / 2)},
                      {Math.round(object.box[1] + object.box[3] / 2)}
                    </dd>
                  </div>
                </dl>
              </article>
            ))}
          </div>
        )}
      </Panel>

      <Panel
        title="Tracked objects"
        sub={tracks.length ? "Identities, measured speed and verdict" : undefined}
        actions={<LevelMeter levels={counts} />}
      >
        {tracks.length === 0 ? (
          <EmptyState
            compact
            title="No moving objects detected"
            body="The motion engine reports a track only after a region changes across frames. Detected objects above are still boxed even when they hold still; move through the frame to start a motion track."
          />
        ) : (
          <div className="live-object-grid">
            {tracks.map((track) => (
              <article
                key={track.id}
                className={`live-object live-object--${track.level.toLowerCase()}`}
              >
                <header>
                  <span className="mono">T{String(track.id).padStart(2, "0")}</span>
                  <LevelBadge level={track.level} />
                </header>
                <div className="mono">
                  <span
                    className="live-object__swatch"
                    style={{ background: COLOUR_HEX[track.colour] ?? COLOUR_HEX.grey }}
                    aria-hidden="true"
                  />
                  {track.colour}
                  <span aria-hidden="true"> · </span>
                  {headingArrow(track.directionDeg)}{" "}
                  {track.directionDeg === null ? "stationary" : `${Math.round(track.directionDeg)}°`}
                </div>
                <dl className="mono">
                  <div>
                    <dt>speed</dt>
                    <dd>{track.speedPxS.toFixed(1)} px/s</dd>
                  </div>
                  <div>
                    <dt>score</dt>
                    <dd>
                      {track.score.toFixed(2)}
                      <span className="muted"> / stable {track.scoreSmoothed.toFixed(2)}</span>
                    </dd>
                  </div>
                  <div>
                    <dt>area</dt>
                    <dd>{track.areaPct.toFixed(1)}%</dd>
                  </div>
                  <div>
                    <dt>frames</dt>
                    <dd>{track.frames}</dd>
                  </div>
                </dl>
              </article>
            ))}
          </div>
        )}
      </Panel>
    </>
  );
}

export { TARGET_FPS as LOCAL_TARGET_FPS };
