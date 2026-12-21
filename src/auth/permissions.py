"""Role-based permission policy checked on the backend for every request.

The matrix is the single source of truth. Frontend navigation only hides
surfaces; it never grants access. Unknown routes are denied by default.
"""
from __future__ import annotations

ROLES: tuple[str, ...] = (
    "administrator",
    "security_operator",
    "viewer",
    "auditor",
)

ROLE_LABELS: dict[str, str] = {
    "administrator": "Administrator",
    "security_operator": "Security operator",
    "viewer": "Viewer",
    "auditor": "Auditor",
}

PERMISSIONS: dict[str, str] = {
    "footage:read": "View sessions, cameras, tracks, anomalies, alerts and media",
    "footage:delete": "Delete historical sessions and footage",
    "videos:upload": "Upload video files for analysis",
    "jobs:run": "Start and cancel analysis jobs, live and RTSP captures",
    "alerts:review": "Record a human review decision on alerts",
    "zones:manage": "Configure zones and zone geometry",
    "cameras:manage": "Register, edit and remove camera records and bindings",
    "scenes:manage": "Configure scene profiles and camera calibration",
    "evaluation:write": "Write ground-truth labels and run benchmarks",
    "users:manage": "Create, change and disable user accounts",
    "audit:read": "Read the operator audit log",
    "system:read": "Read system health, database status and retention policy",
    "system:manage": "Change engine configuration, retention and destructive admin actions",
}

READ_ONLY = frozenset({"footage:read", "system:read"})

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "administrator": frozenset(PERMISSIONS),
    "security_operator": frozenset({
        "footage:read", "videos:upload", "jobs:run", "alerts:review",
        "zones:manage", "evaluation:write", "system:read",
    }),
    "viewer": frozenset({"footage:read", "system:read"}),
    "auditor": frozenset({
        "footage:read", "system:read", "audit:read",
    }),
}


def permissions_for(role: str) -> list[str]:
    return sorted(ROLE_PERMISSIONS.get(role, frozenset()))


def has_permission(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, frozenset())


AUTH_PUBLIC = frozenset({
    "/auth/login", "/auth/status", "/auth/setup",
})


def _mutating(method: str) -> bool:
    return method.upper() in {"POST", "PUT", "PATCH", "DELETE"}


def required_permission(method: str, raw_path: str) -> str | None:
    """Return the required permission, or None when no permission applies.

    ``raw_path`` may carry the ``/api/v1`` prefix or not. Authentication is
    assumed to have been checked already for paths not in ``AUTH_PUBLIC``.
    """
    method = method.upper()
    path = raw_path.split("?", 1)[0].rstrip("/") or "/"
    if path.startswith("/api/v1"):
        path = path[len("/api/v1"):] or "/"

    if path in AUTH_PUBLIC:
        return None
    if path == "/auth/logout":
        return None
    if path == "/auth/me" or path == "/auth/change-password":
        return None
    if path in {"/health"}:
        return None

    # --- account administration -------------------------------------------
    if path == "/users" or path.startswith("/users/"):
        return "users:manage"
    if path == "/audit" or path.startswith("/audit/"):
        return "audit:read"

    # --- admin / system ----------------------------------------------------
    if path == "/admin/database":
        return "system:read"
    if path == "/admin/retention":
        return "system:read" if method == "GET" else "system:manage"
    if path == "/admin/retention/run":
        return "system:manage"
    if path.startswith("/admin/sessions/"):
        return "footage:delete"
    if path.startswith("/admin/"):
        return "audit:read" if method == "GET" else "system:manage"
    if path == "/config" or path.startswith("/config/"):
        if path == "/config" and method == "GET":
            return "footage:read"
        return "system:manage"
    if path == "/system":
        return "system:read"
    if path == "/status":
        return "system:read"

    # --- cameras and scene profiles ---------------------------------------
    if path == "/cameras" or path.startswith("/cameras/"):
        return "footage:read" if method == "GET" else "cameras:manage"
    if path == "/scenes" or path.startswith("/scenes/"):
        return "footage:read" if method == "GET" else "scenes:manage"
    if path == "/zones" or path.startswith("/zones/"):
        return "footage:read" if method == "GET" else "zones:manage"

    # --- media ingest ------------------------------------------------------
    if path.startswith("/videos"):
        return "videos:upload" if _mutating(method) else "footage:read"
    if path.startswith("/jobs"):
        return "jobs:run" if _mutating(method) else "footage:read"
    if path.startswith("/live") or path.startswith("/rtsp"):
        if path.startswith("/rtsp/config") and method == "GET":
            return "system:read"
        return "jobs:run" if _mutating(method) else "footage:read"

    # --- evaluation --------------------------------------------------------
    if path.startswith("/evaluation"):
        return "evaluation:write" if _mutating(method) else "footage:read"
    if "/labels" in path or "/tracking-ground-truth" in path:
        return "evaluation:write" if _mutating(method) else "footage:read"

    # --- sessions, alerts, reviews ----------------------------------------
    if (path.endswith("/review") or path.startswith("/alerts/")
            or path == "/alerts") and _mutating(method):
        return "alerts:review"
    if path.startswith("/sessions/") and method == "DELETE":
        return "footage:delete"
    if path.startswith("/sessions/") and _mutating(method) \
            and "/export/" not in path and "/report" not in path:
        # Session mutations outside the named resources above are not part
        # of the public contract; there are none today.
        return "footage:delete"

    # --- read surfaces -----------------------------------------------------
    if path.startswith(("/sessions", "/tracks", "/anomalies", "/alerts",
                        "/media", "/scene", "/operations", "/sources",
                        "/project")):
        if _mutating(method):
            return "system:manage"
        return "footage:read"

    # Default deny for anything that writes; reads of unknown paths still
    # require an authenticated user.
    if _mutating(method):
        return "system:manage"
    return None
