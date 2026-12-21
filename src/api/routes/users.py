"""User administration and the operator audit log (Stage 11)."""
from __future__ import annotations

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field

from src.api.errors import api_error
from src.auth import store
from src.auth.passwords import PasswordError
from src.auth.permissions import PERMISSIONS, ROLES, ROLE_LABELS

router = APIRouter(tags=["users"])


class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=10, max_length=256)
    role: str = Field(default="viewer")
    display_name: str | None = Field(default=None, max_length=120)


class UserUpdate(BaseModel):
    role: str | None = None
    display_name: str | None = Field(default=None, max_length=120)
    active: bool | None = None
    password: str | None = Field(default=None, min_length=10, max_length=256)


def _actor(request: Request) -> str | None:
    user = getattr(request.state, "user", None)
    return (user or {}).get("username")


def _guard_last_admin(username: str, changes: dict) -> None:
    """The store enforces this too; this gives the API a clear message."""
    target = store.get_user(username)
    if target is None or target["role"] != "administrator" \
            or not target["active"]:
        return
    new_role = changes.get("role", target["role"])
    new_active = changes.get("active", target["active"])
    if new_role == "administrator" and new_active:
        return
    if store.count_users(role="administrator", active_only=True) <= 1:
        raise api_error(409, "last_administrator",
                        "The last active administrator cannot be demoted or "
                        "disabled.")


@router.get("/users", summary="List accounts (never password hashes)")
def list_users() -> dict:
    users = store.list_users()
    return {"count": len(users), "users": users,
            "roles": [{"id": role, "label": ROLE_LABELS[role]}
                      for role in ROLES],
            "permissions": [{"id": key, "description": value}
                            for key, value in sorted(PERMISSIONS.items())]}


@router.post("/users", status_code=201, summary="Create an account")
def create_user(body: UserCreate, request: Request) -> dict:
    try:
        user = store.create_user(
            body.username, body.password, body.role,
            display_name=body.display_name)
    except PasswordError as exc:
        raise api_error(422, "weak_password", str(exc)) from exc
    except ValueError as exc:
        raise api_error(409 if "already exists" in str(exc) else 422,
                        "invalid_user", str(exc)) from exc
    store.write_audit(method="POST", path="/api/v1/users", status=201,
                      client=getattr(request.state, "client_ip", None),
                      actor=_actor(request),
                      actor_role=(getattr(request.state, "user", None) or {})
                      .get("role"),
                      action="users:create")
    return {"user": user}


@router.get("/users/{username}", summary="One account")
def get_user(username: str) -> dict:
    user = store.get_user(username)
    if user is None:
        raise api_error(404, "user_not_found", f"No user {username!r}.")
    return {"user": user}


@router.put("/users/{username}", summary="Change role, name, state or password")
def update_user(username: str, body: UserUpdate, request: Request) -> dict:
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise api_error(422, "no_changes", "No change was supplied.")
    if changes.get("role") is not None and changes["role"] not in ROLES:
        raise api_error(422, "invalid_role",
                        "role must be one of " + ", ".join(ROLES))
    _guard_last_admin(username, changes)
    try:
        user = store.update_user(
            username, role=changes.get("role"),
            display_name=changes.get("display_name"),
            active=changes.get("active"),
            password=changes.get("password"))
    except LookupError as exc:
        raise api_error(404, "user_not_found", str(exc)) from exc
    except PasswordError as exc:
        raise api_error(422, "weak_password", str(exc)) from exc
    except ValueError as exc:
        raise api_error(409, "invalid_user", str(exc)) from exc
    store.write_audit(method="PUT", path=f"/api/v1/users/{username}",
                      status=200,
                      client=getattr(request.state, "client_ip", None),
                      actor=_actor(request),
                      actor_role=(getattr(request.state, "user", None) or {})
                      .get("role"),
                      action="users:update")
    return {"user": user}


@router.delete("/users/{username}", summary="Delete an account")
def delete_user(username: str, request: Request) -> dict:
    actor = _actor(request)
    if actor == username:
        raise api_error(409, "self_delete",
                        "You cannot delete your own account.")
    try:
        deleted = store.delete_user(username)
    except ValueError as exc:
        raise api_error(409, "last_administrator", str(exc)) from exc
    if not deleted:
        raise api_error(404, "user_not_found", f"No user {username!r}.")
    store.write_audit(method="DELETE", path=f"/api/v1/users/{username}",
                      status=200,
                      client=getattr(request.state, "client_ip", None),
                      actor=actor,
                      actor_role=(getattr(request.state, "user", None) or {})
                      .get("role"),
                      action="users:delete")
    return {"ok": True, "deleted": username}


@router.post("/users/{username}/revoke-sessions",
             summary="Sign an account out everywhere")
def revoke_sessions(username: str, request: Request) -> dict:
    if store.get_user(username) is None:
        raise api_error(404, "user_not_found", f"No user {username!r}.")
    count = store.revoke_user_sessions(username)
    store.write_audit(method="POST",
                      path=f"/api/v1/users/{username}/revoke-sessions",
                      status=200,
                      client=getattr(request.state, "client_ip", None),
                      actor=_actor(request),
                      actor_role=(getattr(request.state, "user", None) or {})
                      .get("role"),
                      action="users:revoke_sessions")
    return {"ok": True, "revoked": count}


@router.get("/audit", summary="Operator audit log")
def audit(limit: int = Query(default=100, ge=1, le=1000),
          offset: int = Query(default=0, ge=0)) -> dict:
    entries = store.list_audit(limit=limit, offset=offset)
    return {"count": len(entries), "limit": limit, "offset": offset,
            "entries": entries,
            "note": ("Audit rows record the operator, role, action, method, "
                     "path, status and client address. Request bodies and "
                     "passwords are never stored.")}
