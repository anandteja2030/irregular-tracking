"""ASGI gate: authentication, permissions, CSRF, rate limits and audit.

Order of checks for an API request:

1. general rate limit (per client address);
2. session lookup from the HttpOnly cookie or a Bearer token;
3. authentication (public routes excepted);
4. backend permission check from the role matrix;
5. CSRF double-submit check for cookie-authenticated writes;
6. the route runs, then the mutation is written to the audit log.

When ``NEURAL_AUTH_MODE=off`` the historical optional ``NEURAL_API_TOKEN``
gate is used unchanged, so an explicitly open deployment keeps its old
contract. The default is ``on``.
"""
from __future__ import annotations

import json
import os
import time
from collections import deque
from http.cookies import SimpleCookie

from src.api.origins import origin_allowed
from src.auth import store
from src.auth.permissions import required_permission
from src.api.security import SecurityMiddleware

_PUBLIC_PATHS = {
    "/health", "/api/v1/health", "/ready", "/api/v1/ready",
    "/api/v1/auth/status", "/api/v1/auth/login", "/docs", "/redoc",
    "/openapi.json",
}
_LEGACY_API_PREFIXES = (
    "/system", "/status", "/config", "/project", "/sources", "/videos",
    "/jobs", "/live", "/rtsp", "/admin", "/cameras", "/operations",
    "/sessions", "/tracks", "/anomalies", "/alerts", "/media", "/scene",
    "/evaluation", "/zones", "/scenes", "/users", "/audit", "/auth",
)
_CONSOLE_ROUTES = {
    "", "login", "access", "video-studio", "tracks", "anomalies", "scene",
    "zones", "scenes", "cameras", "evaluation", "settings", "status",
}
_RATE: dict[str, deque[float]] = {}
_RATE_LOCK = None


def _rate_limit() -> int:
    try:
        return max(10, int(os.environ.get("NEURAL_RATE_LIMIT_PER_MIN", "300")))
    except ValueError:
        return 300


def _upload_rate_limit() -> int:
    try:
        return max(2, int(os.environ.get("NEURAL_UPLOAD_RATE_PER_MIN", "30")))
    except ValueError:
        return 30


def _headers(scope) -> dict[str, str]:
    return {key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in (scope.get("headers") or [])}


def _client_ip(scope) -> str | None:
    headers = _headers(scope)
    forwarded = headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    client = scope.get("client")
    return client[0] if client else None


def _cookie_token(scope) -> tuple[str | None, str | None]:
    raw = _headers(scope).get("cookie")
    if not raw:
        return None, None
    jar = SimpleCookie()
    try:
        jar.load(raw)
    except Exception:                                  # noqa: BLE001
        return None, None
    session = jar.get(store.SESSION_COOKIE)
    csrf = jar.get(store.CSRF_COOKIE)
    return (session.value if session else None,
            csrf.value if csrf else None)


def _bearer(scope) -> str | None:
    value = _headers(scope).get("authorization", "")
    if value.lower().startswith("bearer "):
        return value[7:].strip()
    return None


def _is_console_navigation(scope) -> bool:
    if scope.get("method", "GET").upper() != "GET":
        return False
    path = scope.get("path", "").strip("/")
    first = path.split("/", 1)[0]
    if first not in _CONSOLE_ROUTES:
        return False
    return "text/html" in _headers(scope).get("accept", "")


def _is_api(scope) -> bool:
    path = scope.get("path", "")
    # The built console shell and its assets are public static files; they
    # contain no data. Every API response behind them is authenticated.
    if path.startswith(("/assets/", "/favicon", "/robots.txt")):
        return False
    if path.startswith("/api/"):
        return True
    if path in {"/health", "/ready", "/docs", "/redoc", "/openapi.json"}:
        return True
    if _is_console_navigation(scope):
        return False
    first = "/" + path.strip("/").split("/", 1)[0]
    return first in _LEGACY_API_PREFIXES


def _json_response(status: int, payload: dict,
                   extra_headers: list[tuple[bytes, bytes]] | None = None):
    body = json.dumps(payload).encode("utf-8")
    headers = [(b"content-type", b"application/json"),
               (b"content-length", str(len(body)).encode("ascii")),
               (b"cache-control", b"no-store")]
    headers.extend(extra_headers or [])
    return status, headers, body


def _https_only() -> bool:
    return os.environ.get("NEURAL_HTTPS_ONLY", "").strip() == "1"


def _is_secure(scope) -> bool:
    return (scope.get("scheme") == "https"
            or _headers(scope).get("x-forwarded-proto", "").lower() == "https")


def _is_local_host(host: str) -> bool:
    name = host.split(":", 1)[0].strip("[]").lower()
    return name in {"localhost", "127.0.0.1", "::1"}


def _csp() -> str | None:
    """Strict policy in production; development keeps Vite's inline preamble."""
    environment = (os.environ.get("ENVIRONMENT", "").strip()
                   or os.environ.get("NEURAL_ENV", "").strip()).lower()
    if environment not in {"production", "staging"}:
        return None
    from src.api.origins import allowed_origins
    connect = ["'self'"]
    for origin in allowed_origins():
        if origin == "*":
            continue
        connect.append(origin)
        if origin.startswith("https://"):
            connect.append("wss://" + origin[len("https://"):])
        elif origin.startswith("http://"):
            connect.append("ws://" + origin[len("http://"):])
    return (
        "default-src 'self'; script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
        "media-src 'self' blob:; font-src 'self' data:; "
        f"connect-src {' '.join(connect)}; frame-ancestors 'none'; "
        "base-uri 'self'; form-action 'self'; object-src 'none'")


def _security_headers(scope) -> list[tuple[bytes, bytes]]:
    headers = [
        (b"x-content-type-options", b"nosniff"),
        (b"referrer-policy", b"no-referrer"),
        (b"permissions-policy", b"camera=(self), microphone=(), geolocation=()"),
        (b"x-permitted-cross-domain-policies", b"none"),
        (b"x-frame-options", b"DENY"),
    ]
    csp = _csp()
    if csp:
        headers.append((b"content-security-policy", csp.encode("latin-1")))
    if _is_secure(scope) or _https_only():
        headers.append((b"strict-transport-security",
                        b"max-age=31536000; includeSubDomains"))
    return headers


def reset_rate_limits() -> None:
    """Clear the in-memory buckets (called at application start)."""
    _RATE.clear()


def _rate_limited(key: str, limit: int) -> tuple[bool, int]:
    now = time.monotonic()
    bucket = _RATE.setdefault(key, deque())
    while bucket and now - bucket[0] > 60.0:
        bucket.popleft()
    if len(bucket) >= limit:
        retry = max(1, int(60 - (now - bucket[0])))
        return True, retry
    bucket.append(now)
    if len(_RATE) > 5000:                     # bound memory under abuse
        for stale in [k for k, v in _RATE.items() if not v][:1000]:
            _RATE.pop(stale, None)
    return False, 0


class AuthMiddleware:
    def __init__(self, app):
        self.app = app
        self._legacy = SecurityMiddleware(app)

    async def _websocket(self, scope, receive, send) -> None:
        """Authenticate browser WebSockets (job progress) when auth is on.

        Cookies are sent on the WebSocket handshake. Because production uses
        SameSite=None for a cross-site console, the Origin header is checked
        against CORS_ALLOWED_ORIGINS to block cross-site WebSocket hijacking.
        Unauthenticated or disallowed handshakes are closed before accept.
        """
        if not store.auth_enabled():
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        if not _is_api(scope):
            await self.app(scope, receive, send)
            return
        origin = _headers(scope).get("origin")
        if origin and not origin_allowed(origin):
            await send({"type": "websocket.close", "code": 4403})
            return
        bearer = _bearer(scope)
        cookie_token, _csrf = _cookie_token(scope)
        token = bearer or cookie_token
        resolved = store.validate_session(token) if token else None
        if not resolved:
            await send({"type": "websocket.close", "code": 4401})
            return
        user = resolved["user"]
        permission = required_permission("GET", path)
        if permission and not store.user_can(user, permission):
            await send({"type": "websocket.close", "code": 4403})
            return
        state = scope.setdefault("state", {})
        state["user"] = user
        state["auth_session"] = resolved["session"]
        state["auth_via"] = "bearer" if bearer else "cookie"
        state["auth_token"] = token
        await self.app(scope, receive, send)

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") == "websocket":
            if (_https_only() and scope.get("scheme") == "ws"
                    and not _is_local_host(_headers(scope).get("host", ""))):
                await send({"type": "websocket.close", "code": 4403})
                return
            await self._websocket(scope, receive, send)
            return
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET").upper()
        path = scope.get("path", "")
        # HTTPS enforcement. Platform health probes stay reachable over the
        # internal network; they return no data. Everything else is redirected
        # (safe methods) or refused (writes) when the request is plain HTTP.
        if (_https_only() and not _is_secure(scope)
                and path not in {"/health", "/api/v1/health",
                                 "/ready", "/api/v1/ready"}):
            host = _headers(scope).get("host", "")
            if host and not _is_local_host(host):
                if method in {"GET", "HEAD"}:
                    query = scope.get("query_string", b"").decode("latin-1")
                    location = f"https://{host}{path}"
                    if query:
                        location += "?" + query
                    await send({
                        "type": "http.response.start",
                        "status": 308,
                        "headers": [
                            (b"location", location.encode("latin-1")),
                            (b"content-length", b"0"),
                            (b"cache-control", b"no-store"),
                        ] + _security_headers(scope),
                    })
                    await send({"type": "http.response.body", "body": b""})
                    return
                status, headers, body = _json_response(
                    403, {"error": {"code": "https_required",
                                    "message": "This API accepts HTTPS only."}})
                await self._send(scope, send, status, headers, body)
                return

        if not store.auth_enabled():
            await self._legacy(scope, receive, send)
            return
        if not _is_api(scope):
            await self._with_headers(scope, receive, send)
            return
        ip = _client_ip(scope)
        upload = path.startswith("/api/v1/videos")
        limit = _upload_rate_limit() if upload else _rate_limit()
        bucket = f"{ip or 'unknown'}:{'upload' if upload else 'api'}"
        limited, retry = _rate_limited(bucket, limit)
        if limited:
            status, headers, body = _json_response(
                429, {"error": {"code": "rate_limited",
                                "message": "Too many requests. Retry later.",
                                "retry_after_s": retry}},
                [(b"retry-after", str(retry).encode("ascii"))])
            await self._send(scope, send, status, headers, body)
            return

        bearer = _bearer(scope)
        cookie_token, cookie_csrf = _cookie_token(scope)
        token = bearer or cookie_token
        via = "bearer" if bearer else ("cookie" if cookie_token else None)
        resolved = store.validate_session(token) if token else None
        user = resolved["user"] if resolved else None
        session = resolved["session"] if resolved else None

        public = path in _PUBLIC_PATHS
        if not public and user is None:
            status, headers, body = _json_response(
                401, {"error": {"code": "authentication_required",
                                "message": "Sign in to use this API."}})
            await self._send(scope, send, status, headers, body)
            await self._audit(scope, method, path, 401, ip, None, None,
                              "auth.required")
            return

        permission = required_permission(method, path)
        if permission and not store.user_can(user, permission):
            status, headers, body = _json_response(
                403, {"error": {"code": "forbidden",
                                "message": f"This action needs the "
                                           f"{permission!r} permission.",
                                "permission": permission}})
            await self._send(scope, send, status, headers, body)
            await self._audit(scope, method, path, 403, ip, user, permission,
                              "denied")
            return

        if (method in {"POST", "PUT", "PATCH", "DELETE"} and via == "cookie"
                and path not in {"/api/v1/auth/login",
                                 "/api/v1/auth/status"}):
            header_csrf = _headers(scope).get(store.CSRF_HEADER, "")
            if not session or not header_csrf or not cookie_csrf \
                    or header_csrf != cookie_csrf \
                    or header_csrf != session["csrf_token"]:
                status, headers, body = _json_response(
                    403, {"error": {"code": "csrf_failed",
                                    "message": "The request is missing a valid "
                                               "CSRF token."}})
                await self._send(scope, send, status, headers, body)
                await self._audit(scope, method, path, 403, ip, user,
                                  permission, "csrf_failed")
                return

        state = scope.setdefault("state", {})
        state["user"] = user
        state["auth_session"] = session
        state["auth_via"] = via
        state["auth_token"] = token
        state["client_ip"] = ip

        status_box = {"code": None}

        async def tracked_send(message):
            if message.get("type") == "http.response.start":
                status_box["code"] = message.get("status")
                message.setdefault("headers", [])
                message["headers"] = list(message["headers"]) + \
                    _security_headers(scope)
            await send(message)

        await self.app(scope, receive, tracked_send)

        if method in {"POST", "PUT", "PATCH", "DELETE"} or path.endswith(
                "/auth/logout"):
            action = permission or (
                "auth.login" if path.endswith("/auth/login")
                else "auth.logout" if path.endswith("/auth/logout")
                else "auth.change_password"
                if path.endswith("/auth/change-password") else "write")
            await self._audit(scope, method, path, status_box["code"], ip,
                              user, permission, action)

    async def _with_headers(self, scope, receive, send) -> None:
        async def wrapped(message):
            if message.get("type") == "http.response.start":
                message.setdefault("headers", [])
                message["headers"] = list(message["headers"]) + \
                    _security_headers(scope)
            await send(message)

        await self.app(scope, receive, wrapped)

    async def _send(self, scope, send, status: int,
                    headers: list[tuple[bytes, bytes]], body: bytes) -> None:
        headers = list(headers) + _security_headers(scope)
        await send({"type": "http.response.start", "status": status,
                    "headers": headers})
        await send({"type": "http.response.body", "body": body})

    async def _audit(self, scope, method: str, path: str, status: int | None,
                     ip: str | None, user: dict | None,
                     permission: str | None, action: str) -> None:
        try:
            store.write_audit(
                method=method, path=path, status=status, client=ip,
                actor=(user or {}).get("username"),
                actor_role=(user or {}).get("role"),
                action=action)
        except Exception:                              # noqa: BLE001
            pass
