"""Detection coverage accounting for a session.

The record is built only from frames the pipeline really processed. It keeps
the processed count, the skipped count (gaps in the frame index), the missing
count (source frames that never arrived), detections, uncertain detections,
tracking losses, processing failures and the real frame timestamps.

A session is reported as complete only when no frame was skipped or missing.
The words "complete coverage" are never used otherwise.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class CoverageTracker:
    """Accumulates measured per-frame detection coverage."""

    first_frame: int | None = None
    last_frame: int | None = None
    frames_processed: int = 0
    frames_skipped: int = 0
    detections: int = 0
    uncertain_detections: int = 0
    tracking_losses: int = 0
    processing_failures: int = 0
    frames_with_detections: int = 0
    first_ts_s: float | None = None
    last_ts_s: float | None = None
    timestamp_source: str = "none"
    _gap_frames: int = 0
    _failure_notes: list[str] = field(default_factory=list)

    def record(self, frame_idx: int, ts_s: float | None, *,
               detections: int, uncertain: int = 0,
               tracking_losses: int = 0) -> None:
        """Record one processed frame. `ts_s` is its real presentation time."""
        frame_idx = int(frame_idx)
        if self.last_frame is not None and frame_idx > self.last_frame + 1:
            # A jump means the source did not deliver those frames.
            self._gap_frames += frame_idx - self.last_frame - 1
        self.frames_skipped = self._gap_frames
        if self.first_frame is None:
            self.first_frame = frame_idx
        self.last_frame = frame_idx
        self.frames_processed += 1
        self.detections += max(0, int(detections))
        self.uncertain_detections += max(0, int(uncertain))
        self.tracking_losses += max(0, int(tracking_losses))
        if detections > 0:
            self.frames_with_detections += 1
        if ts_s is not None:
            timestamp = float(ts_s)
            if self.first_ts_s is None:
                self.first_ts_s = timestamp
                self.timestamp_source = "capture_timestamp"
            self.last_ts_s = timestamp
        elif self.timestamp_source == "none":
            self.timestamp_source = "none"

    def record_failure(self, frame_idx: int | None, note: str) -> None:
        """A frame that could not be processed; never counted as processed."""
        self.processing_failures += 1
        if len(self._failure_notes) < 20:
            label = "unknown frame" if frame_idx is None else f"frame {frame_idx}"
            self._failure_notes.append(f"{label}: {note}")

    def payload(self, expected_frames: int | None = None) -> dict:
        """JSON-safe coverage report with an honest completion flag."""
        processed = self.frames_processed
        skipped = self.frames_skipped
        missing = None
        if expected_frames is not None:
            missing = max(0, int(expected_frames) - processed - skipped)
        complete = bool(processed > 0 and skipped == 0
                        and (missing is None or missing == 0)
                        and self.processing_failures == 0)
        if complete:
            statement = ("Every source frame in the processed range was "
                         "delivered and processed.")
        else:
            parts = []
            if skipped:
                parts.append(f"{skipped} skipped frame(s)")
            if missing:
                parts.append(f"{missing} frame(s) never arrived from the source")
            if self.processing_failures:
                parts.append(f"{self.processing_failures} processing failure(s)")
            statement = ("Coverage is not complete: " + ", ".join(parts)
                         + "." if parts else
                         "Coverage is not complete for this session.")
        return {
            "frames_processed": processed,
            "frames_skipped": skipped,
            "frames_missing": missing,
            "expected_frames": expected_frames,
            "coverage_complete": complete,
            "coverage_ratio": (round(processed / (processed + skipped), 4)
                               if processed + skipped else None),
            "detections": self.detections,
            "uncertain_detections": self.uncertain_detections,
            "frames_with_detections": self.frames_with_detections,
            "tracking_losses": self.tracking_losses,
            "processing_failures": self.processing_failures,
            "frame_range": {"first": self.first_frame, "last": self.last_frame},
            "timestamps": {
                "first_ts_s": (round(self.first_ts_s, 3)
                               if self.first_ts_s is not None else None),
                "last_ts_s": (round(self.last_ts_s, 3)
                              if self.last_ts_s is not None else None),
                "source": self.timestamp_source,
            },
            "failure_notes": list(self._failure_notes),
            "statement": statement,
        }
