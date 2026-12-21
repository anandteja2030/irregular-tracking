"""Optional RTSP/IP camera ingestion.

This module is optional and deployment-dependent. It uses OpenCV's FFmpeg
backend, which must be present in the runtime that runs the analysis worker.
A Vercel serverless function cannot hold an RTSP connection: reliable RTSP
needs a long-lived worker process on a server, a container or an edge box.

Credentials never appear in a log line, an API response or a frontend value.
URLs are always rendered through `redact_url`, which masks the password.

Configuration (server side only):

* environment: ``RTSP_CAMERA_<ALIAS>`` = full URL, for example
  ``RTSP_CAMERA_LOBBY=rtsp://operator:secret@10.0.0.5:554/stream1``
* secrets file: ``data/rtsp_cameras.json`` (gitignored) with
  ``{"cameras": {"lobby": {"url": "rtsp://..."}}}``, or separate fields
  ``{"host": "...", "path": "/stream1", "username": "...", "password": "..."}``
* password override: ``RTSP_PASSWORD_<ALIAS>`` replaces any password in the
  configured URL or fields.

Aliases are the only camera ids the API accepts; a client never sends a URL.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

import cv2
import numpy as np

from config.config import PROJECT_ROOT

SECRETS_PATH = Path(PROJECT_ROOT) / "data" / "rtsp_cameras.json"
ALIAS_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
SECRET_KEYS = ("password", "pass", "token")
DEFAULT_PORTS = {"rtsp": 554, "rtsps": 322}


class RtspError(Exception):
    """Base class for RTSP problems the API and CLI translate."""


class RtspConfigError(RtspError):
    """The camera or its credentials are not configured correctly."""


class RtspConnectionError(RtspError):
    """The stream could not be opened or read within the timeout."""


# ------------------------------------------------------------------ URL tools
def parse_rtsp_url(url: str) -> dict:
    """Split and validate an RTSP URL without exposing its password."""
    if not isinstance(url, str) or not url.strip():
        raise RtspConfigError("The RTSP URL is empty.")
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in ("rtsp", "rtsps"):
        raise RtspConfigError("The stream URL must start with rtsp:// or "
                              "rtsps://.")
    if not parts.hostname:
        raise RtspConfigError("The RTSP URL has no host.")
    try:
        port = parts.port or DEFAULT_PORTS.get(parts.scheme.lower(), 554)
    except ValueError as exc:
        raise RtspConfigError(f"The RTSP URL has an invalid port: {exc}") from exc
    return {
        "scheme": parts.scheme.lower(),
        "host": parts.hostname,
        "port": port,
        "path": parts.path or "/",
        "username": parts.username,
        "has_password": bool(parts.password),
        "query": parts.query,
    }


def redact_url(url: str) -> str:
    """Render a URL with any password replaced by ``***``.

    Never raises: an unparsable value is returned as a placeholder so a
    malformed secret cannot leak into a response or a log.
    """
    try:
        parts = urlsplit(str(url))
    except (TypeError, ValueError):
        return "rtsp://<invalid>"
    if parts.scheme.lower() not in ("rtsp", "rtsps"):
        return "<hidden>"
    host = parts.hostname or "<invalid>"
    try:
        port = parts.port
    except ValueError:
        port = None
    netloc = host if not port else f"{host}:{port}"
    if parts.username:
        netloc = f"{parts.username}:***@{netloc}"
    return urlunsplit((parts.scheme.lower(), netloc, parts.path or "/",
                       parts.query, ""))


def build_url(*, scheme: str, host: str, port: int | None, path: str,
              username: str | None, password: str | None) -> str:
    auth = ""
    if username:
        auth = quote(username, safe="")
        if password:
            auth += ":" + quote(password, safe="")
        auth += "@"
    port_part = f":{port}" if port else ""
    if not path.startswith("/"):
        path = "/" + path
    return f"{scheme}://{auth}{host}{port_part}{path}"


# ------------------------------------------------------------------ secrets
def _secrets_file() -> Path:
    override = os.environ.get("NEURAL_RTSP_SECRETS")
    return Path(override) if override else SECRETS_PATH


def secrets_status() -> dict:
    path = _secrets_file()
    file_exists = path.is_file()
    mode = None
    group_readable = None
    if file_exists:
        try:
            mode = oct(path.stat().st_mode & 0o777)
            group_readable = bool(path.stat().st_mode & 0o044)
        except OSError:
            pass
    warnings = []
    if group_readable:
        warnings.append(
            "The RTSP secrets file is readable by other users; restrict it "
            "with chmod 600.")
    return {
        "file": path.name,
        "exists": file_exists,
        "mode": mode,
        "warnings": warnings,
    }


def _read_secrets() -> dict:
    path = _secrets_file()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RtspConfigError(
            f"The RTSP secrets file {path.name} is not valid JSON.") from exc
    cameras = data.get("cameras") if isinstance(data, dict) else None
    return cameras if isinstance(cameras, dict) else {}


def _alias_env(prefix: str, alias: str) -> str | None:
    return os.environ.get(f"{prefix}_{alias.upper().replace('-', '_')}")


def load_camera(camera_id: str) -> "CameraSource":
    """Resolve one configured camera alias to its secret URL."""
    if not ALIAS_RE.match(camera_id or ""):
        raise RtspConfigError(
            "Camera ids use letters, digits, '_' or '-' and are at most 32 "
            "characters.")
    env_url = _alias_env("RTSP_CAMERA", camera_id)
    entry = _read_secrets().get(camera_id)
    if isinstance(entry, str):
        entry = {"url": entry}
    if env_url:
        url = env_url
    elif isinstance(entry, dict):
        if entry.get("url"):
            url = str(entry["url"])
        elif entry.get("host"):
            url = build_url(
                scheme=str(entry.get("scheme") or "rtsp").lower(),
                host=str(entry["host"]),
                port=int(entry.get("port")) if entry.get("port") else None,
                path=str(entry.get("path") or "/"),
                username=entry.get("username"),
                password=entry.get("password"))
        else:
            raise RtspConfigError(
                f"Camera {camera_id!r} has no url or host configured.")
    else:
        raise RtspConfigError(
            f"Camera {camera_id!r} is not configured on the server. Add it to "
            "the server-side secrets file or an environment variable.")
    password = _alias_env("RTSP_PASSWORD", camera_id)
    if password:
        parts = urlsplit(url)
        if parts.username:
            netloc = f"{quote(parts.username, safe='')}:{quote(password, safe='')}@"
            netloc += parts.hostname or ""
            if parts.port:
                netloc += f":{parts.port}"
            url = urlunsplit((parts.scheme, netloc, parts.path or "/",
                              parts.query, ""))
    parse_rtsp_url(url)              # validate before it reaches OpenCV
    return CameraSource(camera_id=camera_id, url=url)


def list_cameras() -> list[dict]:
    aliases: set[str] = set()
    for key in os.environ:
        if key.startswith("RTSP_CAMERA_") and len(key) > len("RTSP_CAMERA_"):
            aliases.add(key[len("RTSP_CAMERA_"):].lower().replace("_", "-"))
    try:
        aliases.update(_read_secrets().keys())
    except RtspConfigError:
        pass
    out = []
    for alias in sorted(aliases):
        try:
            camera = load_camera(alias)
        except RtspConfigError as exc:
            out.append({"camera_id": alias, "configured": False,
                        "url": None, "problem": str(exc)})
            continue
        out.append({**camera.public(), "configured": True, "problem": None})
    return out


def has_rtsp_backend() -> bool:
    """Does this OpenCV build have a video backend that supports RTSP?"""
    try:
        backends = cv2.videoio_registry.getBackends()
    except AttributeError:
        return True                  # older builds: assume the default works
    names = {cv2.videoio_registry.getBackendName(b).upper() for b in backends}
    return any("FFMPEG" in name or "GSTREAMER" in name for name in names)


@dataclass(frozen=True)
class CameraSource:
    camera_id: str
    url: str

    def public(self, *, supports_rtsp: bool | None = None) -> dict:
        parsed = parse_rtsp_url(self.url)
        return {
            "camera_id": self.camera_id,
            "url": redact_url(self.url),
            "scheme": parsed["scheme"],
            "host": parsed["host"],
            "port": parsed["port"],
            "path": parsed["path"],
            "has_credentials": bool(parsed["username"]),
            "password_exposed": False,
            "supports_rtsp": supports_rtsp,
        }


# ------------------------------------------------------------------- capture
class RtspCamera:
    """One RTSP connection with timeouts, retries and health counters."""

    def __init__(self, source: CameraSource, *, open_timeout_ms: int = 10_000,
                 read_timeout_ms: int = 10_000, max_reconnects: int = 5,
                 reconnect_delay_s: float = 1.0, buffer_size: int = 1):
        self.source = source
        self.open_timeout_ms = int(open_timeout_ms)
        self.read_timeout_ms = int(read_timeout_ms)
        self.max_reconnects = int(max_reconnects)
        self.reconnect_delay_s = float(reconnect_delay_s)
        self.buffer_size = max(1, int(buffer_size))
        self._capture: cv2.VideoCapture | None = None
        self._lock = threading.RLock()
        self.connected = False
        self.frames_read = 0
        self.read_failures = 0
        self.reconnects = 0
        self.open_attempts = 0
        self.last_frame_ts: float | None = None
        self.last_error: str | None = None
        self.reconnect_budget_exhausted = False

    # ------------------------------------------------------------- lifecycle
    def open(self) -> None:
        with self._lock:
            self.open_attempts += 1
            capture = cv2.VideoCapture()
            # Timeouts are set before opening; unsupported properties are
            # ignored by backends that do not implement them.
            for prop, value in (
                    (cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, self.open_timeout_ms),
                    (cv2.CAP_PROP_READ_TIMEOUT_MSEC, self.read_timeout_ms),
                    (cv2.CAP_PROP_BUFFERSIZE, self.buffer_size)):
                try:
                    capture.set(prop, value)
                except cv2.error:
                    pass
            try:
                opened = capture.open(self.source.url,
                                      cv2.CAP_FFMPEG)
            except cv2.error as exc:
                capture.release()
                raise RtspConnectionError(
                    f"OpenCV could not open {redact_url(self.source.url)}: "
                    f"{exc}") from exc
            if not opened or not capture.isOpened():
                capture.release()
                raise RtspConnectionError(
                    f"Stream {redact_url(self.source.url)} did not open "
                    f"within {self.open_timeout_ms} ms.")
            self._capture = capture
            self.connected = True
            self.last_error = None

    def read(self) -> tuple[np.ndarray | None, float]:
        """Return one frame and the measured read latency, or (None, ms).

        A read failure closes the capture and reconnects after
        ``reconnect_delay_s`` while the reconnect budget lasts. Nothing is
        invented: when no frame arrived the caller receives None.
        """
        with self._lock:
            started = time.monotonic()
            if not self.connected or self._capture is None:
                return None, (time.monotonic() - started) * 1000.0
            try:
                ok, bgr = self._capture.read()
            except cv2.error as exc:
                ok, bgr = False, None
                self.last_error = str(exc)
            latency_ms = (time.monotonic() - started) * 1000.0
            if ok and bgr is not None and bgr.size:
                self.frames_read += 1
                self.last_frame_ts = time.time()
                return bgr, latency_ms
            self.read_failures += 1
            self.connected = False
            self._release_locked()
            if self.last_error is None:
                self.last_error = (
                    f"No frame was received within {self.read_timeout_ms} ms.")
            if self.reconnects < self.max_reconnects:
                time.sleep(self.reconnect_delay_s)
                self.reconnects += 1
                try:
                    self._reopen_locked()
                except RtspConnectionError as exc:
                    self.reconnect_budget_exhausted = (
                        self.reconnects >= self.max_reconnects)
                    self.last_error = str(exc)
            else:
                self.reconnect_budget_exhausted = True
            return None, latency_ms

    def _reopen_locked(self) -> None:
        capture = cv2.VideoCapture()
        for prop, value in (
                (cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, self.open_timeout_ms),
                (cv2.CAP_PROP_READ_TIMEOUT_MSEC, self.read_timeout_ms),
                (cv2.CAP_PROP_BUFFERSIZE, self.buffer_size)):
            try:
                capture.set(prop, value)
            except cv2.error:
                pass
        try:
            opened = capture.open(self.source.url, cv2.CAP_FFMPEG)
        except cv2.error:
            opened = False
        if not opened:
            capture.release()
            raise RtspConnectionError(
                f"Reconnect to {redact_url(self.source.url)} failed.")
        self._capture = capture
        self.connected = True
        self.last_error = None

    def _release_locked(self) -> None:
        if self._capture is not None:
            try:
                self._capture.release()
            except cv2.error:
                pass
        self._capture = None

    def close(self) -> None:
        with self._lock:
            self._release_locked()
            self.connected = False

    # ---------------------------------------------------------------- health
    def health(self) -> dict:
        with self._lock:
            age = (round(time.time() - self.last_frame_ts, 2)
                   if self.last_frame_ts else None)
            return {
                "camera_id": self.source.camera_id,
                "url": redact_url(self.source.url),
                "connected": self.connected,
                "frames_read": self.frames_read,
                "read_failures": self.read_failures,
                "reconnects": self.reconnects,
                "open_attempts": self.open_attempts,
                "reconnect_budget_exhausted":
                    self.reconnect_budget_exhausted,
                "last_frame_age_s": age,
                "last_error": self.last_error,
                "password_exposed": False,
            }
