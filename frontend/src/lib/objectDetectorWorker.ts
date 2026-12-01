/**
 * Worker half of the on-device object detector.
 *
 * Inference is expensive (tens of milliseconds on a GPU, much longer on a slow
 * CPU) and synchronous. Running it here keeps the camera loop, the overlay and
 * the rest of the page at full frame rate while the model works.
 *
 * The worker receives an `ImageBitmap` of one video frame, runs EfficientDet-
 * Lite0 on it and posts plain boxes back. All assets — WASM runtime and model —
 * are absolute URLs supplied by the main thread so the deploy base path is
 * respected.
 */
import { FilesetResolver, ObjectDetector } from "@mediapipe/tasks-vision";

interface WorkerScope {
  onmessage: ((event: MessageEvent) => void) | null;
  postMessage: (message: unknown, transfer?: Transferable[]) => void;
}

const scope = self as unknown as WorkerScope;

interface InitMessage {
  type: "init";
  wasmBase: string;
  modelPath: string;
}

interface DetectMessage {
  type: "detect";
  id: number;
  bitmap: ImageBitmap;
}

type Incoming = InitMessage | DetectMessage;

let detectorPromise: Promise<ObjectDetector> | null = null;

function createDetector(wasmBase: string, modelPath: string): Promise<ObjectDetector> {
  if (detectorPromise) return detectorPromise;
  detectorPromise = (async () => {
    // Module workers cannot use the classic script loader; ask for the ES
    // module build of the WASM runtime instead (`vision_wasm_module_internal`).
    const fileset = await FilesetResolver.forVisionTasks(wasmBase, true);
    const common = {
      runningMode: "IMAGE" as const,
      scoreThreshold: 0.25,
      maxResults: 24,
    };
    try {
      return await ObjectDetector.createFromOptions(fileset, {
        ...common,
        baseOptions: { modelAssetPath: modelPath, delegate: "GPU" },
      });
    } catch {
      return await ObjectDetector.createFromOptions(fileset, {
        ...common,
        baseOptions: { modelAssetPath: modelPath, delegate: "CPU" },
      });
    }
  })();
  return detectorPromise;
}

scope.onmessage = (event: MessageEvent) => {
  const message = event.data as Incoming;
  if (!message || typeof message !== "object") return;

  if (message.type === "init") {
    createDetector(message.wasmBase, message.modelPath)
      .then(() => scope.postMessage({ type: "ready" }))
      .catch((error: unknown) => {
        detectorPromise = null;
        // eslint-disable-next-line no-console
        console.error("object-detector worker failed", error);
        scope.postMessage({
          type: "unavailable",
          detail: error instanceof Error ? error.message : "the model could not start",
        });
      });
    return;
  }

  if (message.type === "detect") {
    const run = async () => {
      const detector = detectorPromise ? await detectorPromise : null;
      if (!detector) {
        scope.postMessage({ type: "result", id: message.id, detections: [] });
        return;
      }
      const result = detector.detect(message.bitmap);
      const detections = result.detections.map((detection) => ({
        boundingBox: {
          originX: detection.boundingBox?.originX ?? 0,
          originY: detection.boundingBox?.originY ?? 0,
          width: detection.boundingBox?.width ?? 0,
          height: detection.boundingBox?.height ?? 0,
        },
        categories: detection.categories.map((category) => ({
          categoryName: category.categoryName,
          score: category.score,
        })),
      }));
      scope.postMessage({ type: "result", id: message.id, detections });
    };
    void run()
      .catch(() => {
        scope.postMessage({ type: "result", id: message.id, detections: [] });
      })
      .finally(() => message.bitmap.close());
  }
};
