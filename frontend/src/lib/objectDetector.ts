/**
 * On-device object detection.
 *
 * Motion tracking alone can only see what moves: a person standing still, a
 * chair, a laptop or a cup produces no changed pixels and therefore no track.
 * This module adds the missing half — a real COCO detector (EfficientDet-Lite0,
 * 80 everyday classes) that runs in the tab through MediaPipe Tasks Vision.
 *
 * Inference happens in a worker (`objectDetectorWorker.ts`) so a slow CPU can
 * never stall the camera loop or the overlay. Everything is served from this
 * deployment: the WASM runtime and the model live under `public/` and are
 * resolved against Vite's base path, so the detector works on GitHub Pages with
 * no key, no network service and no frame ever leaving the device.
 *
 * The model is loaded lazily and shared by every caller. A browser that cannot
 * run it returns `false` instead of throwing, and the motion engine keeps
 * working.
 */

/** One detected object, in source-video pixels. */
export interface DetectedObject {
  label: string;
  score: number;
  box: [number, number, number, number];
}

/** Below this the detector mostly reports noise, so it is not drawn. */
export const DETECTION_SCORE_THRESHOLD = 0.25;
export const DETECTION_MAX_RESULTS = 24;

interface RawBox {
  originX?: number;
  originY?: number;
  width?: number;
  height?: number;
}

interface RawCategory {
  categoryName?: string;
  score?: number;
}

export interface RawDetectionResult {
  detections?: { boundingBox?: RawBox; categories?: RawCategory[] }[];
}

function intersection(
  a: [number, number, number, number],
  b: [number, number, number, number],
): number {
  const x1 = Math.max(a[0], b[0]);
  const y1 = Math.max(a[1], b[1]);
  const x2 = Math.min(a[0] + a[2], b[0] + b[2]);
  const y2 = Math.min(a[1] + a[3], b[1] + b[3]);
  if (x2 <= x1 || y2 <= y1) return 0;
  return (x2 - x1) * (y2 - y1);
}

/**
 * Map a MediaPipe result onto the console's own shape.
 *
 * Duplicate boxes for the same class (EfficientDet sometimes reports one
 * object twice with slightly different boxes) collapse onto the stronger one,
 * and results are ordered strongest first so the UI shows the most certain
 * objects rather than an arbitrary list.
 */
export function toDetectedObjects(
  result: RawDetectionResult | null | undefined,
  maxResults = DETECTION_MAX_RESULTS,
): DetectedObject[] {
  const detections = result?.detections ?? [];
  const objects: DetectedObject[] = [];
  for (const detection of detections) {
    const category = detection.categories?.[0];
    const label = category?.categoryName?.trim();
    const score = category?.score ?? 0;
    const box = detection.boundingBox;
    if (!label || !box || score < DETECTION_SCORE_THRESHOLD) continue;
    const width = Math.max(1, Math.round(box.width ?? 0));
    const height = Math.max(1, Math.round(box.height ?? 0));
    const x = Math.max(0, Math.round(box.originX ?? 0));
    const y = Math.max(0, Math.round(box.originY ?? 0));
    objects.push({ label, score, box: [x, y, width, height] });
  }
  objects.sort((a, b) => b.score - a.score);
  const kept: DetectedObject[] = [];
  for (const object of objects) {
    const duplicate = kept.some((other) => {
      if (other.label !== object.label) return false;
      const overlap = intersection(object.box, other.box);
      const smaller = Math.min(object.box[2] * object.box[3], other.box[2] * other.box[3]);
      return smaller > 0 && overlap > 0.7 * smaller;
    });
    if (!duplicate) kept.push(object);
    if (kept.length >= maxResults) break;
  }
  return kept;
}

/** Stable colour per class, so a person keeps one outline colour all session. */
const CLASS_COLOURS = [
  "#4fe3ff",
  "#8f7dff",
  "#46dda6",
  "#ffd93d",
  "#ff9f43",
  "#ff8fd8",
  "#7df0e0",
];

export function detectionColour(label: string): string {
  let hash = 0;
  for (let index = 0; index < label.length; index += 1) {
    hash = (hash * 31 + label.charCodeAt(index)) >>> 0;
  }
  return CLASS_COLOURS[hash % CLASS_COLOURS.length];
}

function assetsBase(): string {
  return (import.meta.env.BASE_URL || "/").replace(/\/+$/, "");
}

/** Absolute URL of a bundled detector asset, honouring the deploy base path. */
export function detectorAsset(kind: "wasm" | "model"): string {
  return kind === "wasm"
    ? `${assetsBase()}/mediapipe/wasm`
    : `${assetsBase()}/models/efficientdet_lite0.tflite`;
}

interface WorkerResult {
  type: "result";
  id: number;
  detections?: RawDetectionResult["detections"];
}

type WorkerMessage =
  | { type: "ready" }
  | { type: "unavailable"; detail?: string }
  | WorkerResult;

let worker: Worker | null = null;
let readyPromise: Promise<boolean> | null = null;
let resolveReady: ((ready: boolean) => void) | null = null;
let nextRequestId = 1;
let busy = false;
const pending = new Map<number, (objects: DetectedObject[]) => void>();

function settlePending(): void {
  for (const resolve of pending.values()) resolve([]);
  pending.clear();
}

/** Start the detector worker and resolve once the model is ready. */
export function loadObjectDetector(): Promise<boolean> {
  if (readyPromise) return readyPromise;
  readyPromise = new Promise<boolean>((resolve) => {
    resolveReady = resolve;
    try {
      worker = new Worker(new URL("./objectDetectorWorker.ts", import.meta.url), {
        type: "module",
      });
    } catch {
      worker = null;
      resolve(false);
      return;
    }
    worker.onmessage = (event: MessageEvent) => {
      const message = event.data as WorkerMessage;
      if (message.type === "ready") {
        resolveReady?.(true);
        resolveReady = null;
      } else if (message.type === "unavailable") {
        resolveReady?.(false);
        resolveReady = null;
        worker?.terminate();
        worker = null;
      } else if (message.type === "result") {
        const finish = pending.get(message.id);
        if (finish) {
          pending.delete(message.id);
          finish(toDetectedObjects({ detections: message.detections }));
        }
      }
    };
    worker.onerror = () => {
      resolveReady?.(false);
      resolveReady = null;
      settlePending();
      worker?.terminate();
      worker = null;
    };
    worker.postMessage({
      type: "init",
      wasmBase: detectorAsset("wasm"),
      modelPath: detectorAsset("model"),
    });
  });
  return readyPromise;
}

/**
 * Detect the objects in one video frame.
 *
 * The frame is copied to an `ImageBitmap` (a few milliseconds) and handed to
 * the worker, which owns the expensive inference. Calls made while a previous
 * detection is still running return the empty list instead of queueing frames:
 * the next tick will pick up the latest picture.
 */
export async function detectObjectsIn(video: HTMLVideoElement): Promise<DetectedObject[]> {
  if (!worker || busy || !video.videoWidth || typeof createImageBitmap !== "function") return [];
  busy = true;
  try {
    const bitmap = await createImageBitmap(video);
    const id = nextRequestId;
    nextRequestId += 1;
    const result = await new Promise<DetectedObject[]>((resolve) => {
      // Never leave `busy` latched: if a worker dies mid-request the camera
      // keeps running and the next tick starts a fresh detection.
      const timer = window.setTimeout(() => {
        pending.delete(id);
        resolve([]);
      }, 12_000);
      pending.set(id, (objects) => {
        window.clearTimeout(timer);
        resolve(objects);
      });
      try {
        worker?.postMessage({ type: "detect", id, bitmap }, [bitmap]);
      } catch {
        pending.delete(id);
        window.clearTimeout(timer);
        resolve([]);
      }
    });
    return result;
  } catch {
    return [];
  } finally {
    busy = false;
  }
}
