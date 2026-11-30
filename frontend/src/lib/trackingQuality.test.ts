import { describe, expect, it } from "vitest";
import { CONFIRMED_FRAMES, LocalVisionEngine } from "./browserVision";

/**
 * Tracking quality on a scene that looks like a camera view: a textured static
 * background with sensor noise and one object moving across it. The failure
 * this guards against is the one users see — dozens of identities for one
 * object, with trails jumping over the whole frame.
 */
const W = 320;
const H = 180;

function noise(seed: number): number {
  // Deterministic pseudo-noise so the test does not flake.
  const value = Math.sin(seed * 12.9898) * 43758.5453;
  return value - Math.floor(value);
}

function frame(timeMs: number, objectX: number, withNoise = true): ImageData {
  const data = new Uint8ClampedArray(W * H * 4);
  for (let y = 0; y < H; y += 1) {
    for (let x = 0; x < W; x += 1) {
      const i = (y * W + x) * 4;
      // Textured wall: two-tone stripes, so the background is not flat.
      const base = (x >> 5) % 2 === (y >> 4) % 2 ? 92 : 104;
      const jitter = withNoise ? Math.round((noise(x * 31 + y * 17 + Math.round(timeMs)) - 0.5) * 6) : 0;
      data[i] = base + jitter;
      data[i + 1] = base + jitter;
      data[i + 2] = base + jitter + 6;
      data[i + 3] = 255;
    }
  }
  // One 30x40 object moving to the right.
  const left = Math.round(objectX);
  for (let y = 70; y < 110; y += 1) {
    for (let x = left; x < left + 30; x += 1) {
      if (x < 0 || x >= W) continue;
      const i = (y * W + x) * 4;
      // Bright object: clearly separated in luminance from the wall, which is
      // what a real person or vehicle looks like against a background.
      data[i] = 245;
      data[i + 1] = 240;
      data[i + 2] = 235;
      data[i + 3] = 255;
    }
  }
  return { width: W, height: H, data, colorSpace: "srgb" } as ImageData;
}

describe("tracking quality", () => {
  it("keeps one identity for one moving object and reports no phantom tracks", () => {
    const engine = new LocalVisionEngine();
    const seen = new Set<number>();
    let confirmedTotal = 0;
    let peakPerFrame = 0;
    const speeds: number[] = [];

    for (let index = 0; index < 60; index += 1) {
      const result = engine.analyse(frame(index * 100, 20 + index * 2.5), index * 100);
      const confirmed = result.tracks.filter((track) => track.frames >= CONFIRMED_FRAMES);
      confirmedTotal += confirmed.length;
      peakPerFrame = Math.max(
        peakPerFrame,
        result.tracks.filter((track) => track.frames >= CONFIRMED_FRAMES).length,
      );
      for (const track of confirmed) {
        seen.add(track.id);
        speeds.push(track.speedPxS);
      }
    }

    // One object, so at most a couple of identities across the whole clip
    // (the first frames cannot be confirmed yet).
    expect(seen.size).toBeLessThanOrEqual(2);
    expect(peakPerFrame).toBeLessThanOrEqual(1);
    expect(confirmedTotal).toBeGreaterThan(30);

    const settled = speeds.slice(10);
    const average = settled.reduce((sum, value) => sum + value, 0) / settled.length;
    // 2.5 px per 100 ms is 25 px/s; the measurement may smooth early frames.
    expect(average).toBeGreaterThan(15);
    expect(average).toBeLessThan(40);
  });

  it("does not create tracks from a still, noisy frame", () => {
    const engine = new LocalVisionEngine();
    let confirmed = 0;
    for (let index = 0; index < 30; index += 1) {
      const result = engine.analyse(frame(index * 100, 150), index * 100);
      confirmed += result.tracks.filter((track) => track.frames >= CONFIRMED_FRAMES).length;
    }
    // The object itself is static, so no confirmed object may be invented.
    expect(confirmed).toBe(0);
  });
});

describe("webcam-like scene", () => {
  /**
   * A dark room with a blown-out window, a lamp and a person moving slowly
   * across it, plus the exposure wobble a webcam produces. This is the scene
   * that used to produce hundreds of identities.
   */
  function webcamFrame(index: number, personX: number): ImageData {
    const data = new Uint8ClampedArray(W * H * 4);
    const exposure = 1 + Math.sin(index * 0.7) * 0.06;
    for (let y = 0; y < H; y += 1) {
      for (let x = 0; x < W; x += 1) {
        const i = (y * W + x) * 4;
        let base = 46 + ((x >> 4) % 3) * 3 + ((y >> 5) % 2) * 4;
        if (x > 20 && x < 70 && y > 30 && y < 120) base = 252;
        if (x > 250 && x < 275 && y > 20 && y < 55) base = 248;
        const jitter = Math.round((noise(x * 7 + y * 13 + index) - 0.5) * 10);
        const value = Math.min(255, Math.max(0, Math.round(base * exposure) + jitter));
        data[i] = value;
        data[i + 1] = value;
        data[i + 2] = value;
        data[i + 3] = 255;
      }
    }
    // Head and shoulders: dark, but clearly darker than the wall behind them.
    for (let y = 40; y < 170; y += 1) {
      const halfWidth = 22 + (y - 40) * 0.22;
      for (let x = Math.round(personX - halfWidth); x < personX + halfWidth; x += 1) {
        if (x < 0 || x >= W) continue;
        const i = (y * W + x) * 4;
        data[i] = 18;
        data[i + 1] = 16;
        data[i + 2] = 20;
        data[i + 3] = 255;
      }
    }
    return { width: W, height: H, data, colorSpace: "srgb" } as ImageData;
  }

  it("follows the person without inventing identities", () => {
    const engine = new LocalVisionEngine();
    const ids = new Set<number>();
    let peak = 0;
    let personCovered = 0;

    for (let index = 0; index < 240; index += 1) {
      const personX = 150 + Math.sin(index * 0.05) * 40;
      const result = engine.analyse(webcamFrame(index, personX), index * 100);
      const confirmed = result.tracks.filter((track) => track.frames >= CONFIRMED_FRAMES);
      peak = Math.max(peak, confirmed.length);
      for (const track of confirmed) ids.add(track.id);
      const overlapped = confirmed.some(
        (track) =>
          track.centroid[0] > personX - 45 &&
          track.centroid[0] < personX + 45 &&
          track.centroid[1] > 40 &&
          track.centroid[1] < 170,
      );
      if (overlapped && index > 10) personCovered += 1;
    }

    expect(ids.size).toBeLessThanOrEqual(2);
    expect(peak).toBeLessThanOrEqual(2);
    expect(personCovered).toBeGreaterThan(180); // ~80% of the frames after warm-up
  });

  it("keeps the identity when the person stops moving", () => {
    const engine = new LocalVisionEngine();
    const ids = new Set<number>();
    let lost = 0;

    for (let index = 0; index < 150; index += 1) {
      // Walk to the right, stand still for five seconds, then walk again.
      const personX = index < 60 ? 130 + index * 1.1 : index < 110 ? 196 : 196 + (index - 110) * 1.1;
      const result = engine.analyse(webcamFrame(index, personX), index * 100);
      const confirmed = result.tracks.filter((track) => track.frames >= CONFIRMED_FRAMES);
      for (const track of confirmed) ids.add(track.id);
      if (index > 12 && confirmed.length === 0) lost += 1;
    }

    expect(ids.size).toBeLessThanOrEqual(2);
    // A person who stops to look at the camera must not turn into a new object
    // when they move again. An occasional single-frame gap in this synthetic,
    // heavily noised scene is fine; losing the identity for a run of frames is
    // not.
    expect(lost).toBeLessThanOrEqual(12);
  });

  it("moves the box smoothly and keeps its size steady", () => {
    const engine = new LocalVisionEngine();
    const ids = new Set<number>();
    const xs: number[] = [];
    const widths: number[] = [];

    for (let index = 0; index < 200; index += 1) {
      const personX = 150 + Math.sin(index * 0.05) * 40;
      const result = engine.analyse(webcamFrame(index, personX), index * 100);
      const confirmed = result.tracks.filter((track) => track.frames >= CONFIRMED_FRAMES);
      for (const track of confirmed) {
        ids.add(track.id);
        xs.push(track.box[0]);
        widths.push(track.box[2]);
      }
    }

    expect(ids.size).toBe(1);
    const steps = xs.slice(1).map((x, i) => Math.abs(x - xs[i]));
    const widthSteps = widths.slice(1).map((w, i) => Math.abs(w - widths[i]));
    const mean = (values: number[]) => values.reduce((sum, v) => sum + v, 0) / Math.max(1, values.length);
    // A filtered box slides a pixel or two per analysis frame instead of
    // snapping to the segmentation, and stops resizing on noise.
    expect(Math.max(...steps)).toBeLessThanOrEqual(10);
    expect(mean(steps)).toBeLessThan(2.5);
    expect(mean(widthSteps)).toBeLessThan(2);
    expect(Math.max(...widths) - Math.min(...widths)).toBeLessThanOrEqual(40);
  });
});
