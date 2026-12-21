"""Browser origin policy for REST CORS, WebSocket handshakes and cookies.

One place decides which browser origins may call the API. The same list is
used by CORS middleware, the WebSocket handshake check and the cookie
SameSite decision, so a Vercel frontend and a Render API cannot disagree.

Environment variable: ``CORS_ALLOWED_ORIGINS`` (comma-separated), with the
historical ``NEURAL_ALLOWED_ORIGINS`` accepted as a fallback. Defaults are
the local development origins.
"""
from __future__ import annotations

import os

DEFAULT_ORIGINS = (
    "http://localhost:5173", "http://127.0.0.1:5173",
    "http://localhost:3000", "http://127.0.0.1:3000",
)


def allowed_origins_raw() -> str:
    return (os.environ.get("CORS_ALLOWED_ORIGINS", "").strip()
            or os.environ.get("NEURAL_ALLOWED_ORIGINS", "").strip())


def allowed_origins() -> list[str]:
    raw = allowed_origins_raw()
    source = raw if raw else ",".join(DEFAULT_ORIGINS)
    return [item.strip().rstrip("/") for item in source.split(",")
            if item.strip()]


def origin_allowed(origin: str | None) -> bool:
    """Exact origin match; ``*`` allows any origin."""
    if not origin:
        return False
    normalized = origin.strip().rstrip("/")
    origins = allowed_origins()
    return "*" in origins or normalized in origins
