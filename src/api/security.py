"""Optional API token gate and operator audit log.

The token is read from `NEURAL_API_TOKEN`. When it is unset the API stays open
(the historical behaviour) but every mutating request is still audited. When
it is set, POST/PUT/PATCH/DELETE requests need `Authorization: Bearer <token>`
or `X-API-Key: <token>`.

This is a deployment gate, not a user system: there are no accounts, roles or
sessions. The audit row records the method, path, status, client address and
the optional `X-Operator` label.
"""
from __future__ import annotations

import json
import os

from src.analysis.logger import ResultLogger
from config.config import load_config

_EXEMPT = {"/health", "/api/v1/health", "/docs", "/redoc", "/openapi.json"}
_MUTATING = {"POST", "PUT", "PATCH", "DELETE"}


class SecurityMiddleware:
    def __init__(self, app, token: str | None = None):
        self.app = app
        self.token = token if token is not None else os.environ.get(
            "NEURAL_API_TOKEN", "").strip()

    def _authorised(self, scope) -> bool:
        if not self.token:
            return True
        headers = {k.decode("latin-1").lower(): v.decode("latin-1")
                   for k, v in (scope.get("headers") or [])}
        bearer = headers.get("authorization", "")
        if bearer.lower().startswith("bearer "):
            return bearer[7:].strip() == self.token
        return headers.get("x-api-key", "").strip() == self.token

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        method = scope.get("method", "GET").upper()
        path = scope.get("path", "")
        if method not in _MUTATING or path in _EXEMPT:
            await self.app(scope, receive, send)
            return
        if not self._authorised(scope):
            body = json.dumps({"error": {
                "code": "unauthorized",
                "message": "A valid API token is required for this action."}
            }).encode("utf-8")
            await send({"type": "http.response.start", "status": 401,
                        "headers": [(b"content-type", b"application/json"),
                                    (b"content-length",
                                     str(len(body)).encode("ascii"))]})
            await send({"type": "http.response.body", "body": body})
            return

        status = {"code": None}

        async def tracked_send(message):
            if message.get("type") == "http.response.start":
                status["code"] = message.get("status")
            await send(message)

        await self.app(scope, receive, tracked_send)
        client = scope.get("client")
        headers = {k.decode("latin-1").lower(): v.decode("latin-1")
                   for k, v in (scope.get("headers") or [])}
        try:
            log = ResultLogger(load_config().paths.db, session="__audit__")
            try:
                log.log_audit(method, path, status["code"],
                              client[0] if client else None,
                              headers.get("x-operator"))
            finally:
                log.close()
        except Exception:                                  # noqa: BLE001
            pass
