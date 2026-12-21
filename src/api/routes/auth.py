"""Login, logout, session identity and password change (Stage 11)."""
from __future__ import annotations

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from src.api.errors import api_error
from src.auth import store
from src.auth.passwords import PasswordError, check_password_policy
from src.auth.permissions import ROLES, ROLE_LABELS, permissions_for

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)
    issue_token: bool = Field(
        default=False,
        description="Return a Bearer token instead of setting cookies. For "
                    "API clients only; the console uses HttpOnly cookies.")


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


def _identity(request: Request) -> dict | None:
    return getattr(request.state, "user", None)


def _session(request: Request) -> dict | None:
    return getattr(request.state, "auth_session", None)


def _set_cookies(response: Response, token: str, csrf: str,
                 expires_ts: str) -> None:
    from datetime import datetime, timezone
    try:
        expires = datetime.fromisoformat(expires_ts)
        max_age = max(60, int((expires - datetime.now(timezone.utc))
                              .total_seconds()))
    except (TypeError, ValueError):
        max_age = int(store.session_hours() * 3600)
    secure = store.cookie_secure()
    samesite = store.cookie_samesite()
    response.set_cookie(
        store.SESSION_COOKIE, token, max_age=max_age, httponly=True,
        samesite=samesite, secure=secure, path="/")
    response.set_cookie(
        store.CSRF_COOKIE, csrf, max_age=max_age, httponly=False,
        samesite=samesite, secure=secure, path="/")


def _clear_cookies(response: Response) -> None:
    secure = store.cookie_secure()
    samesite = store.cookie_samesite()
    response.delete_cookie(store.SESSION_COOKIE, path="/",
                           secure=secure, samesite=samesite)
    response.delete_cookie(store.CSRF_COOKIE, path="/",
                           secure=secure, samesite=samesite)


def _identity_payload(user: dict, session: dict | None) -> dict:
    return {
        "user": user,
        "role": user["role"],
        "role_label": ROLE_LABELS.get(user["role"], user["role"]),
        "permissions": permissions_for(user["role"]),
        "csrf_token": (session or {}).get("csrf_token"),
        "expires_ts": (session or {}).get("expires_ts"),
        "auth_enabled": store.auth_enabled(),
        "cookie_secure": store.cookie_secure(),
    }


@router.get("/status", summary="Authentication state for the console")
def auth_status(request: Request) -> dict:
    if not store.auth_enabled():
        # Explicit open deployment: the console keeps its historical surfaces.
        # The API is still protected by the optional token gate, not by roles.
        local = {
            "username": "local",
            "display_name": "Local operator",
            "role": "administrator",
            "role_label": "Administrator",
            "active": True,
            "created_ts": "",
            "updated_ts": "",
            "last_login_ts": None,
            "password_changed_ts": "",
        }
        return {
            "auth_enabled": False,
            "mode": "off",
            "needs_setup": False,
            "authenticated": True,
            "user": local,
            "role": "administrator",
            "role_label": "Administrator",
            "permissions": permissions_for("administrator"),
            "csrf_token": None,
            "expires_ts": None,
            "cookie_secure": False,
            "roles": [{"id": role, "label": ROLE_LABELS[role]}
                      for role in ROLES],
        }
    user = _identity(request)
    session = _session(request)
    needs_setup = store.count_users() == 0
    return {
        "auth_enabled": store.auth_enabled(),
        "mode": store.auth_mode(),
        "needs_setup": needs_setup,
        "authenticated": user is not None,
        "roles": [{"id": role, "label": ROLE_LABELS[role]}
                  for role in ROLES],
        **(_identity_payload(user, session) if user else {
            "user": None, "permissions": [], "csrf_token": None,
            "expires_ts": None, "cookie_secure": store.cookie_secure(),
        }),
    }


@router.post("/login", summary="Sign in with a username and password")
def login(body: LoginRequest, request: Request, response: Response) -> dict:
    ip = getattr(request.state, "client_ip", None)
    username = body.username.strip()
    limit = store.login_rate_limit(ip, username)
    if limit["limited"]:
        store.record_login_attempt(ip, username, False, "rate_limited")
        raise api_error(
            429, "login_rate_limited",
            "Too many failed sign-in attempts. Wait and try again.",
            retry_after_s=limit["retry_after_s"])
    user = store.verify_credentials(username, body.password)
    if user is None:
        store.record_login_attempt(ip, username, False, "invalid_credentials")
        raise api_error(401, "invalid_credentials",
                        "Invalid username or password.")
    store.record_login_attempt(ip, username, True, "ok")
    store.clear_login_failures(ip, username)
    store.set_login_success(username)
    session = store.create_session(
        username, ip=ip,
        user_agent=request.headers.get("user-agent"))
    if body.issue_token:
        return {
            "user": user,
            "role": user["role"],
            "permissions": permissions_for(user["role"]),
            "token": session["token"],
            "csrf_token": session["csrf_token"],
            "expires_ts": session["expires_ts"],
            "auth_enabled": True,
        }
    _set_cookies(response, session["token"], session["csrf_token"],
                 session["expires_ts"])
    return {
        "user": user,
        "role": user["role"],
        "role_label": ROLE_LABELS.get(user["role"], user["role"]),
        "permissions": permissions_for(user["role"]),
        "csrf_token": session["csrf_token"],
        "expires_ts": session["expires_ts"],
        "auth_enabled": True,
        "cookie_secure": store.cookie_secure(),
    }


@router.post("/logout", summary="Revoke the current session")
def logout(request: Request, response: Response) -> dict:
    token = getattr(request.state, "auth_token", None)
    revoked = store.revoke_session(token) if token else False
    _clear_cookies(response)
    return {"ok": True, "revoked": revoked}


@router.get("/me", summary="The signed-in operator and their permissions")
def me(request: Request) -> dict:
    user = _identity(request)
    if user is None:
        raise api_error(401, "authentication_required",
                        "Sign in to use this API.")
    return _identity_payload(user, _session(request))


@router.post("/change-password",
             summary="Change your own password and rotate the session")
def change_password(body: ChangePasswordRequest, request: Request,
                    response: Response) -> dict:
    user = _identity(request)
    if user is None:
        raise api_error(401, "authentication_required", "Sign in first.")
    current = store.verify_credentials(user["username"], body.current_password)
    if current is None:
        raise api_error(403, "invalid_password",
                        "The current password is not correct.")
    try:
        check_password_policy(body.new_password)
    except PasswordError as exc:
        raise api_error(422, "weak_password", str(exc)) from exc
    if body.new_password == body.current_password:
        raise api_error(422, "password_unchanged",
                        "Choose a password that differs from the current one.")
    store.update_user(user["username"], password=body.new_password)
    store.revoke_user_sessions(user["username"])
    session = store.create_session(
        user["username"], ip=getattr(request.state, "client_ip", None),
        user_agent=request.headers.get("user-agent"))
    _set_cookies(response, session["token"], session["csrf_token"],
                 session["expires_ts"])
    refreshed = store.get_user(user["username"]) or user
    return {
        "ok": True,
        "user": refreshed,
        "permissions": permissions_for(refreshed["role"]),
        "csrf_token": session["csrf_token"],
        "expires_ts": session["expires_ts"],
    }
