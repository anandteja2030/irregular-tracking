"""Optional camera ingestion. RTSP is deployment-dependent, not built in."""
from src.ingest.rtsp import (CameraSource, RtspCamera, RtspConfigError,
                             RtspConnectionError, RtspError, has_rtsp_backend,
                             list_cameras, load_camera, parse_rtsp_url,
                             redact_url, secrets_status)

__all__ = [
    "CameraSource", "RtspCamera", "RtspConfigError", "RtspConnectionError",
    "RtspError", "has_rtsp_backend", "list_cameras", "load_camera",
    "parse_rtsp_url", "redact_url", "secrets_status",
]
