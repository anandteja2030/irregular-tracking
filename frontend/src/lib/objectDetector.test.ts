import { describe, expect, it } from "vitest";
import { detectionColour, toDetectedObjects } from "./objectDetector";

/**
 * The mapper is the part of the detector that can be tested without a browser:
 * it turns MediaPipe's result into the console's boxes, drops noise and keeps
 * one box per class instance.
 */
describe("toDetectedObjects", () => {
  it("maps class, confidence and box in source pixels", () => {
    const objects = toDetectedObjects({
      detections: [
        {
          boundingBox: { originX: 12, originY: 34, width: 100, height: 200 },
          categories: [{ categoryName: "person", score: 0.91 }],
        },
      ],
    });
    expect(objects).toEqual([
      { label: "person", score: 0.91, box: [12, 34, 100, 200] },
    ]);
  });

  it("drops detections below the confidence floor", () => {
    const objects = toDetectedObjects({
      detections: [
        {
          boundingBox: { originX: 0, originY: 0, width: 10, height: 10 },
          categories: [{ categoryName: "cup", score: 0.1 }],
        },
        {
          boundingBox: { originX: 0, originY: 0, width: 10, height: 10 },
          categories: [{ categoryName: "chair", score: 0.4 }],
        },
      ],
    });
    expect(objects.map((object) => object.label)).toEqual(["chair"]);
  });

  it("orders by confidence and collapses duplicate boxes of one class", () => {
    const objects = toDetectedObjects({
      detections: [
        {
          boundingBox: { originX: 0, originY: 0, width: 100, height: 100 },
          categories: [{ categoryName: "person", score: 0.6 }],
        },
        {
          boundingBox: { originX: 2, originY: 2, width: 100, height: 100 },
          categories: [{ categoryName: "person", score: 0.8 }],
        },
        {
          boundingBox: { originX: 300, originY: 100, width: 50, height: 50 },
          categories: [{ categoryName: "chair", score: 0.5 }],
        },
      ],
    });
    expect(objects.map((object) => object.label)).toEqual(["person", "chair"]);
    expect(objects[0].score).toBe(0.8);
  });

  it("clamps a box that starts outside the frame", () => {
    const objects = toDetectedObjects({
      detections: [
        {
          boundingBox: { originX: -8, originY: -3, width: 40, height: 30 },
          categories: [{ categoryName: "book", score: 0.5 }],
        },
      ],
    });
    expect(objects[0].box).toEqual([0, 0, 40, 30]);
  });

  it("returns an empty list for a failed or empty result", () => {
    expect(toDetectedObjects(null)).toEqual([]);
    expect(toDetectedObjects({ detections: [] })).toEqual([]);
  });
});

describe("detectionColour", () => {
  it("gives one class the same colour every time", () => {
    expect(detectionColour("person")).toBe(detectionColour("person"));
    expect(detectionColour("person")).toMatch(/^#[0-9a-f]{6}$/i);
  });
});
