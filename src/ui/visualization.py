"""Phase 6 - OpenCV visualization.

Draws tracked objects and their classification onto the frame:

  * bounding boxes + track id + semantic labels (colour, shape)
  * speed/direction readout
  * trajectory polyline
  * level-tagged annotation colour (Normal = green, Suspicious = amber,
    Irregular = red) matching the fused verdict
  * small HUD strip (frame index, counts, calibration readiness)

Design note: the annotated frame must remain same size as the input BGR frame
so writers/displays can treat them interchangeably.
"""
from __future__ import annotations

from collections import Counter

import cv2
import numpy as np

LEVEL_COLORS = {
    "Normal": (60, 200, 90),        # BGR green
    "Suspicious": (40, 160, 255),   # BGR amber
    "Irregular": (60, 40, 245),     # BGR red
}
FONT = cv2.FONT_HERSHEY_SIMPLEX


def draw_tracked_objects(frame_bgr: np.ndarray, entries: list[dict]) -> np.ndarray:
    """entries: one dict per tracked object this frame with keys
    track_id, centroid(level-tagged), bbox_wh, level, color, shape, why,
    speed_px_s, direction_deg, trajectory.  Returns an annotated copy."""
    out = frame_bgr.copy()
    h, w = out.shape[:2]

    for e in entries:
        level = e.get("level", "Normal")
        box = LEVEL_COLORS.get(level)
        cx, cy = e["centroid"]
        bw, bh = e["bbox_wh"]
        x1, y1 = int(max(0, cx - bw / 2)), int(max(0, cy - bh / 2))
        x2, y2 = int(min(w - 1, cx + bw / 2)), int(min(h - 1, cy + bh / 2))
        cv2.rectangle(out, (x1, y1), (x2, y2), box, 2)

        traj = e.get("trajectory") or []
        if len(traj) >= 2:
            pts = np.array([(int(px), int(py)) for _, px, py in traj], np.int32)
            cv2.polylines(out, [pts], False, box, 1)

        # A detected class ("Car") is what the object is; the colour/shape
        # fallback only exists for the synthetic colour-engine samples.
        kind = e.get("class_name")
        if kind:
            kind = str(kind).capitalize()
        else:
            kind = f"{e.get('color') or '?'} {e.get('shape', '?')}"
        label = (f"T{e['track_id']:02d} {kind}"
                 f" | {e.get('speed_px_s', 0):.0f} px/s")
        level_text = e.get("level", "")

        cv2.putText(out, label, (x1, max(12, y1 - 6)), FONT, 0.4, box, 1, cv2.LINE_AA)
        cv2.putText(out, level_text, (x1, y2 + 14), FONT, 0.42, box, 1, cv2.LINE_AA)
        why = e.get("why") or ""
        if why and level != "Normal":
            cv2.putText(out, why[:64], (x1, min(h - 4, y2 + 28)), FONT, 0.34,
                        box, 1, cv2.LINE_AA)

        cv2.circle(out, (int(cx), int(cy)), 2, box, -1)

    # HUD
    counts = Counter(e.get("level", "Normal") for e in entries)
    frame_idx_hud = entries[-1].get("frame_idx", 0) if entries else 0
    hud = (f"f={frame_idx_hud}  "
           f"tracks={len(entries)}  "
           f"N/S/I={counts.get('Normal', 0)}/{counts.get('Suspicious', 0)}"
           f"/{counts.get('Irregular', 0)}")
    cv2.rectangle(out, (4, 2), (min(w - 1, 4 + 10 * len(hud)), 22), (20, 20, 20), -1)
    cv2.putText(out, hud, (8, 17), FONT, 0.42, (255, 255, 255), 1, cv2.LINE_AA)
    return out


def draw_zones(frame_bgr: np.ndarray, zones: list) -> np.ndarray:
    """Overlay restricted zones (relative 0..1 coords) with translucent fill."""
    if not zones:
        return frame_bgr
    out = frame_bgr.copy()
    h, w = out.shape[:2]
    overlay = out.copy()
    for z in zones:
        x1, y1 = int(float(z["x1"]) * w), int(float(z["y1"]) * h)
        x2, y2 = int(float(z["x2"]) * w), int(float(z["y2"]) * h)
        x1, x2 = sorted((max(0, min(w - 1, x1)), max(0, min(w - 1, x2))))
        y1, y2 = sorted((max(0, min(h - 1, y1)), max(0, min(h - 1, y2))))
        cv2.rectangle(overlay, (x1, y1), (x2, y2), (245, 180, 60), -1)
        cv2.rectangle(out, (x1, y1), (x2, y2), (245, 180, 60), 2)
        label = str(z.get("name", "zone"))[:24]
        cv2.putText(out, label, (x1 + 4, max(14, y1 + 14)), FONT, 0.45,
                    (245, 180, 60), 1, cv2.LINE_AA)
    return cv2.addWeighted(overlay, 0.18, out, 0.82, 0)


def draw_zone_models(frame_bgr: np.ndarray, zones: list) -> np.ndarray:
    """Overlay typed zone models (rect or polygon) from the database.

    Colours follow the zone type: restricted/sensitive red, staff-only amber,
    entry/exit blue, public/monitoring green. Geometry is relative, so the
    same zone draws correctly at every resolution.
    """
    if not zones:
        return frame_bgr
    colours = {
        "restricted": (60, 60, 245), "sensitive": (60, 60, 245),
        "staff_only": (40, 160, 255), "entry": (230, 160, 60),
        "exit": (230, 160, 60), "public": (80, 200, 90),
        "monitoring": (200, 200, 90), "custom": (200, 120, 220),
    }
    out = frame_bgr.copy()
    h, w = out.shape[:2]
    overlay = out.copy()
    for zone in zones:
        if not getattr(zone, "enabled", True):
            continue
        colour = colours.get(getattr(zone, "zone_type", "monitoring"),
                             (200, 200, 200))
        polygon = getattr(zone, "polygon", ())
        rect = getattr(zone, "rect", None)
        if polygon:
            pts = np.array([[int(x * w), int(y * h)] for x, y in polygon],
                           np.int32)
            cv2.fillPoly(overlay, [pts], colour)
            cv2.polylines(out, [pts], True, colour, 2)
            label_at = tuple(pts[0])
        elif rect:
            x1, y1, x2, y2 = rect
            p1 = (int(min(x1, x2) * w), int(min(y1, y2) * h))
            p2 = (int(max(x1, x2) * w), int(max(y1, y2) * h))
            cv2.rectangle(overlay, p1, p2, colour, -1)
            cv2.rectangle(out, p1, p2, colour, 2)
            label_at = p1
        else:
            continue
        label = f"{getattr(zone, 'name', 'zone')} [{getattr(zone, 'zone_type', '')}]"
        cv2.putText(out, label[:40], (label_at[0] + 4, max(14, label_at[1] + 16)),
                    FONT, 0.42, colour, 1, cv2.LINE_AA)
    return cv2.addWeighted(overlay, 0.15, out, 0.85, 0)


def draw_calibration_badge(frame_bgr: np.ndarray, ready: bool, n_samples: int) -> np.ndarray:
    chip = "CALIBRATED" if ready else f"CALIBRATING... n={n_samples}"
    color = LEVEL_COLORS["Normal"] if ready else LEVEL_COLORS["Suspicious"]
    out = frame_bgr.copy()
    h, w = out.shape[:2]
    chip_pos = (w - 12 - 11 * len(chip), h - 18)
    cv2.putText(out, chip, chip_pos, FONT, 0.45, color, 1, cv2.LINE_AA)
    return out
