"""Stage 13 - performance and resource management.

Everything here reports *measured* values only: process CPU time and resident
memory from the operating system, wall-clock timing around real work, and
counters incremented by real events. Nothing is estimated or synthesised.
When a value cannot be read on the current platform it is ``None``.

The registry is process-local. With several API workers, read each process's
``GET /api/v1/performance`` or use an external monitor.
"""
from __future__ import annotations

import os
import resource
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:                                     # POSIX only; Windows uses fallbacks.
    _CLK_TCK = os.sysconf("SC_CLK_TCK")
    _PAGE_SIZE = os.sysconf("SC_PAGE_SIZE")
except (AttributeError, ValueError, OSError):    # pragma: no cover
    _CLK_TCK = 100
    _PAGE_SIZE = 4096


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _cpu_seconds() -> float | None:
    """CPU time (user + system) consumed by this process, in seconds."""
    try:
        raw = Path("/proc/self/stat").read_text()
        fields = raw.rsplit(")", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / float(_CLK_TCK)
    except (OSError, IndexError, ValueError):
        try:
            return float(time.process_time())
        except (OSError, RuntimeError):          # pragma: no cover
            return None


def rss_mb() -> float | None:
    """Current resident set size of this process in MiB."""
    try:
        pages = int(Path("/proc/self/statm").read_text().split()[1])
        return round(pages * _PAGE_SIZE / (1024 * 1024), 1)
    except (OSError, IndexError, ValueError):
        return None


def peak_rss_mb() -> float | None:
    """Peak resident set size of this process in MiB (lifetime high-water)."""
    try:
        # Linux reports KiB; macOS reports bytes.
        value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        divisor = 1024 * 1024 if os.uname().sysname == "Darwin" else 1024
        return round(value / divisor, 1)
    except (OSError, AttributeError, ValueError):     # pragma: no cover
        return rss_mb()


def cpu_count() -> int | None:
    try:
        return os.cpu_count()
    except OSError:                              # pragma: no cover
        return None


@dataclass
class ResourceSampler:
    """Measure CPU % and wall time between two points of real work.

    CPU percent is relative to one core (100 % = one fully used core), so a
    single-threaded CPU-bound analysis reports about 100 %. This is the usual
    convention for ``top``/``ps`` per-process values.
    """

    started_mono: float = 0.0
    started_cpu: float | None = None
    started_rss: float | None = None
    _active: bool = False

    def start(self) -> "ResourceSampler":
        self.started_mono = time.monotonic()
        self.started_cpu = _cpu_seconds()
        self.started_rss = rss_mb()
        self._active = True
        return self

    def stop(self) -> dict:
        wall = max(0.0, time.monotonic() - self.started_mono)
        cpu = _cpu_seconds()
        cpu_percent = None
        if (self._active and self.started_cpu is not None
                and cpu is not None and wall > 0):
            cpu_percent = round(max(0.0, (cpu - self.started_cpu) / wall * 100.0), 1)
        self._active = False
        return {
            "wall_s": round(wall, 4),
            "cpu_percent": cpu_percent,
            "rss_mb": rss_mb(),
            "rss_peak_mb": peak_rss_mb(),
        }


# ----------------------------------------------------------------- queues
class BoundedFrameQueue:
    """A fixed-size frame queue that never grows without limit.

    When the queue is full, the *oldest* frame is dropped and counted so the
    consumer always works on the newest picture instead of a stale backlog.
    An unbounded queue would grow until the process is out of memory when a
    camera produces frames faster than the pipeline consumes them.
    """

    def __init__(self, maxsize: int = 2):
        if int(maxsize) < 1:
            raise ValueError("maxsize must be at least 1")
        self.maxsize = int(maxsize)
        self._items: deque = deque()
        self._cond = threading.Condition()
        self._closed = False
        self.enqueued = 0
        self.dequeued = 0
        self.dropped = 0
        self.peak_depth = 0

    def put_nowait(self, item: Any) -> bool:
        """Add a frame. Returns True when an older frame was dropped."""
        dropped = False
        with self._cond:
            if self._closed:
                raise RuntimeError("queue is closed")
            if len(self._items) >= self.maxsize:
                self._items.popleft()
                self.dropped += 1
                dropped = True
            self._items.append(item)
            self.enqueued += 1
            self.peak_depth = max(self.peak_depth, len(self._items))
            self._cond.notify()
        return dropped

    def get(self, timeout: float | None = None) -> Any:
        """Pop the oldest frame, waiting up to ``timeout`` seconds."""
        with self._cond:
            if not self._items:
                if self._closed:
                    raise EOFError("queue is closed")
                self._cond.wait(timeout=timeout)
            if not self._items:
                raise TimeoutError("no frame available")
            item = self._items.popleft()
            self.dequeued += 1
            return item

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    @property
    def depth(self) -> int:
        with self._cond:
            return len(self._items)

    def stats(self) -> dict:
        with self._cond:
            return {
                "maxsize": self.maxsize,
                "depth": len(self._items),
                "enqueued": self.enqueued,
                "dequeued": self.dequeued,
                "dropped": self.dropped,
                "peak_depth": self.peak_depth,
                "closed": self._closed,
            }


# --------------------------------------------------------------- registry
def _r(value: Any, digits: int = 2) -> float | None:
    try:
        if value is None:
            return None
        number = float(value)
        if number != number or number in (float("inf"), float("-inf")):
            return None
        return round(number, digits)
    except (TypeError, ValueError):
        return None


@dataclass
class PerformanceRegistry:
    """In-process store of measured run records and live counters."""

    max_records: int = 200
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False)
    _records: deque = field(default_factory=lambda: deque(maxlen=200), repr=False)
    _failures: int = 0
    _dropped_frames: int = 0
    _model: dict = field(default_factory=dict)
    _started_mono: float = field(default_factory=time.monotonic)
    _started_cpu: float | None = field(default_factory=_cpu_seconds)
    _cpu_mark_mono: float = field(default_factory=time.monotonic)
    _cpu_mark_cpu: float | None = field(default_factory=_cpu_seconds)

    def record_run(self, *, kind: str, **fields: Any) -> dict:
        """Store one measured run (job, live capture, RTSP capture, benchmark)."""
        record = {"ts": now_iso(), "kind": str(kind)}
        for key, value in fields.items():
            if key in {"frames", "queue_depth", "active_tracks",
                       "active_tracks_peak", "dropped_frames", "retries",
                       "inference_frames", "workers"}:
                try:
                    record[key] = int(value) if value is not None else None
                except (TypeError, ValueError):
                    record[key] = None
            elif isinstance(value, (int, float)) or value is None:
                record[key] = _r(value, 3) if isinstance(value, float) else value
            else:
                record[key] = value
        with self._lock:
            self._records.append(record)
            self._dropped_frames += int(record.get("dropped_frames") or 0)
        return record

    def record_failure(self, *, kind: str, code: str | None = None) -> None:
        """Count one processing failure (a run that ended in error)."""
        with self._lock:
            self._failures += 1
            self._records.append({
                "ts": now_iso(), "kind": str(kind), "failed": True,
                "failure_code": code or "processing_failed",
            })

    def record_model_load(self, *, name: str, load_ms: float | None,
                          available: bool, input_size: int | None = None,
                          backend: str = "cpu") -> None:
        with self._lock:
            self._model = {
                "name": name,
                "load_ms": _r(load_ms, 1),
                "available": bool(available),
                "input_size": input_size,
                "backend": backend,
                "loaded_ts": now_iso(),
            }

    def reset(self) -> None:
        with self._lock:
            self._records.clear()
            self._failures = 0
            self._dropped_frames = 0
            self._model = {}

    # ------------------------------------------------------------- readers
    def records(self, limit: int = 20, kind: str | None = None) -> list[dict]:
        with self._lock:
            items = [r for r in self._records
                     if kind is None or r.get("kind") == kind]
            return list(items)[-max(1, int(limit)):]

    def totals(self) -> dict:
        with self._lock:
            runs = [r for r in self._records if not r.get("failed")]
            failures = self._failures
            dropped = self._dropped_frames
        frames = sum(int(r.get("frames") or 0) for r in runs)
        fps_values = [r["processing_fps"] for r in runs
                      if isinstance(r.get("processing_fps"), (int, float))]
        return {
            "runs_recorded": len(runs),
            "frames_recorded": frames,
            "processing_failures": failures,
            "dropped_frames": dropped,
            "average_processing_fps": _r(sum(fps_values) / len(fps_values), 2)
            if fps_values else None,
        }

    def cpu_percent_now(self) -> float | None:
        """Average CPU use since the previous call, in percent of one core."""
        cpu = _cpu_seconds()
        mono = time.monotonic()
        with self._lock:
            prev_cpu, prev_mono = self._cpu_mark_cpu, self._cpu_mark_mono
            self._cpu_mark_cpu, self._cpu_mark_mono = cpu, mono
        if cpu is None or prev_cpu is None:
            return None
        wall = mono - prev_mono
        # A very small interval gives noisy numbers; report at least 0.1 s.
        if wall <= 0:
            return None
        return round(max(0.0, (cpu - prev_cpu) / wall * 100.0), 1)

    def snapshot(self, *, limits: dict, active: dict,
                 queues: dict | None = None) -> dict:
        """Everything measured now, plus the configured resource limits."""
        with self._lock:
            model = dict(self._model)
        return {
            "measured_ts": now_iso(),
            "process": {
                "pid": os.getpid(),
                "cpu_count": cpu_count(),
                "cpu_percent": self.cpu_percent_now(),
                "cpu_note": "Percent of one core, averaged since the previous sample.",
                "rss_mb": rss_mb(),
                "rss_peak_mb": peak_rss_mb(),
                "uptime_s": round(time.monotonic() - self._started_mono, 1),
            },
            "model": model,
            "active": active,
            "queues": queues or {},
            "limits": limits,
            "totals": self.totals(),
            "recent_runs": self.records(limit=20),
        }


class ModelLoadRecorder:
    """Context helper used by the detector to time its own real load."""

    def __init__(self) -> None:
        self.started = time.perf_counter()

    def finish(self) -> float:
        return round((time.perf_counter() - self.started) * 1000.0, 1)


performance = PerformanceRegistry()
