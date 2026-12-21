"""Error monitoring and request correlation (Stage 16).

Every HTTP request gets a short request id. An unhandled exception is logged
server-side with its traceback and recorded in a bounded in-memory list that
the operator status page reads. The client receives only a generic message and
the request id: no traceback, no exception text, no file path.

The list is process-local and bounded, like the job registry. It is a live
operational signal, not a durable audit log; the audit log in SQLite records
mutations separately.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import uuid
from collections import Counter, deque
from datetime import datetime, timezone
from pathlib import Path

_MAX_EVENTS = 100
_EVENTS: deque[dict] = deque(maxlen=_MAX_EVENTS)
_COUNTS: Counter[str] = Counter()
_TOTAL = 0
_LOCK = threading.Lock()
_LOG = logging.getLogger("neural.errors")

_ROOT = Path(__file__).resolve().parents[2]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean(value: str | None, limit: int = 300) -> str:
    """Remove absolute paths and bound the length of a stored message."""
    text = (value or "").replace(str(_ROOT), "<project>")
    text = re.sub(r"(?i)(password|secret|token|authorization)\s*[=:]\s*\S+",
                  r"\1=<redacted>", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def record_error(*, request_id: str, method: str, path: str, status: int,
                 error_class: str | None = None,
                 message: str | None = None) -> dict:
    """Store one sanitized error event and update the counters."""
    global _TOTAL
    event = {
        "ts": _now(),
        "request_id": request_id,
        "method": method.upper(),
        "path": path.split("?", 1)[0][:200],
        "status": int(status),
        "error_class": error_class or "HTTPError",
        "message": _clean(message),
    }
    with _LOCK:
        _EVENTS.append(event)
        _COUNTS[event["error_class"]] += 1
        _TOTAL += 1
    return event


def recent_errors(limit: int = 20) -> list[dict]:
    with _LOCK:
        return list(reversed(list(_EVENTS)))[:max(1, int(limit))]


def error_summary() -> dict:
    with _LOCK:
        return {
            "total": _TOTAL,
            "stored": len(_EVENTS),
            "by_class": dict(_COUNTS.most_common(10)),
            "recent": list(reversed(list(_EVENTS)))[:10],
            "note": ("Process-local, bounded error events. A restart clears "
                     "them; the SQLite audit log keeps mutations."),
        }


def reset_errors() -> None:
    global _TOTAL
    with _LOCK:
        _EVENTS.clear()
        _COUNTS.clear()
        _TOTAL = 0


def _request_id(scope) -> str:
    state = scope.setdefault("state", {})
    existing = state.get("request_id")
    if existing:
        return existing
    value = uuid.uuid4().hex[:16]
    state["request_id"] = value
    return value


class ErrorMonitorMiddleware:
    """Catch unhandled errors, add ``X-Request-ID`` and hide internals."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        request_id = _request_id(scope)
        method = scope.get("method", "GET")
        path = scope.get("path", "")
        started = False
        recorded = False

        async def tracked_send(message):
            nonlocal started, recorded
            if message.get("type") == "http.response.start":
                started = True
                status = int(message.get("status", 0))
                message.setdefault("headers", [])
                message["headers"] = list(message["headers"]) + [
                    (b"x-request-id", request_id.encode("ascii")),
                ]
                if status >= 500 and not recorded:
                    recorded = True
                    record_error(request_id=request_id, method=method,
                                 path=path, status=status,
                                 error_class="ServerError",
                                 message="response status 5xx")
            await send(message)

        try:
            await self.app(scope, receive, tracked_send)
        except Exception as exc:                       # noqa: BLE001
            _LOG.exception("unhandled request error request_id=%s %s %s",
                           request_id, method, path)
            if not recorded:
                recorded = True
                record_error(request_id=request_id, method=method, path=path,
                             status=500, error_class=type(exc).__name__,
                             message=str(exc))
            if started:
                # Headers are already on the wire; the server must close the
                # connection instead of writing a second response.
                raise
            body = json.dumps({
                "error": {
                    "code": "internal_error",
                    "message": ("The server could not complete this request. "
                                "Give the request id to an administrator."),
                    "request_id": request_id,
                }
            }).encode("utf-8")
            await send({
                "type": "http.response.start",
                "status": 500,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                    (b"cache-control", b"no-store"),
                    (b"x-request-id", request_id.encode("ascii")),
                ],
            })
            await send({"type": "http.response.body", "body": body})


def log_format() -> str:
    return (os.environ.get("LOG_FORMAT", "").strip().lower() or "text")
