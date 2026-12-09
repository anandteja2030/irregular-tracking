"""RTSP / IP-camera probe.

The analysis job path already accepts any source OpenCV can open, including an
`rtsp://` URL. This module validates the URL and reports what a real connection
returns (size, fps, frame count) instead of assuming a camera is reachable.
Credentials in the URL are never echoed back.
"""
from __future__ import annotations

from urllib.parse import urlsplit, urlunsplit

import cv2


def validate_rtsp_url(url: str) -> str:
    if not isinstance(url, str) or not url.strip():
        raise ValueError("an RTSP URL is required")
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in ("rtsp", "rtsps"):
        raise ValueError("only rtsp:// and rtsps:// URLs are accepted")
    if not parts.hostname:
        raise ValueError("the RTSP URL has no host")
    return url.strip()


def redact_url(url: str) -> str:
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    return urlunsplit((parts.scheme, host, parts.path, "", ""))


def probe_rtsp(url: str, timeout_s: float = 5.0) -> dict:
    """Open the stream once and report measured metadata, or the real error."""
    try:
        safe = validate_rtsp_url(url)
    except ValueError as exc:
        return {"valid": False, "url": redact_url(str(url)), "error": str(exc)}
    cap = cv2.VideoCapture(safe, cv2.CAP_FFMPEG)
    try:
        if not cap.isOpened():
            return {"valid": False, "url": redact_url(safe),
                    "error": "the stream could not be opened"}
        ok, frame = cap.read()
        if not ok or frame is None:
            return {"valid": False, "url": redact_url(safe),
                    "error": "the stream opened but returned no frame"}
        height, width = frame.shape[:2]
        return {
            "valid": True, "url": redact_url(safe),
            "width": int(width), "height": int(height),
            "fps": round(float(cap.get(cv2.CAP_PROP_FPS) or 0.0), 3),
            "frames": int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0),
        }
    finally:
        cap.release()
