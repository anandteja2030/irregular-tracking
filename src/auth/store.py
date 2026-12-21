"""SQLite storage for accounts, sessions, login attempts and audit rows.

Tables are created with ``CREATE TABLE IF NOT EXISTS`` and through the ordered
migration list, so an existing analysis database upgrades in place without
losing records. Password hashes are never returned by any read function used
by the API: ``public_user`` strips the hash.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

from config.config import load_config
from src.auth.passwords import (
    PasswordError,
    check_password_policy,
    hash_password,
    verify_password,
)
from src.auth.permissions import (
    ROLES,
    ROLE_LABELS,
    has_permission,
    permissions_for,
)

USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{1,63}$")
SESSION_COOKIE = "nc_session"
CSRF_COOKIE = "nc_csrf"
CSRF_HEADER = "x-csrf-token"

AUTH_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY,
    display_name TEXT,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    created_ts TEXT NOT NULL,
    updated_ts TEXT NOT NULL,
    last_login_ts TEXT,
    password_changed_ts TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_sessions (
    token_hash TEXT PRIMARY KEY,
    username TEXT NOT NULL,
    csrf_token TEXT NOT NULL,
    created_ts TEXT NOT NULL,
    expires_ts TEXT NOT NULL,
    last_seen_ts TEXT,
    revoked_ts TEXT,
    ip TEXT,
    user_agent TEXT
);
CREATE INDEX IF NOT EXISTS idx_auth_sessions_user
    ON auth_sessions(username);
CREATE INDEX IF NOT EXISTS idx_auth_sessions_expiry
    ON auth_sessions(expires_ts);
CREATE TABLE IF NOT EXISTS login_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    ip TEXT,
    username TEXT,
    success INTEGER NOT NULL,
    reason TEXT
);
CREATE INDEX IF NOT EXISTS idx_login_attempts_lookup
    ON login_attempts(ip, username, ts_utc);
"""

AUDIT_EXTRA_COLUMNS = (
    ("actor_user", "TEXT"),
    ("actor_role", "TEXT"),
    ("action", "TEXT"),
)

AUDIT_TABLE = """
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    method TEXT NOT NULL,
    path TEXT NOT NULL,
    status INTEGER,
    client TEXT,
    actor TEXT
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def auth_mode() -> str:
    """'on' (default) or 'off' for an explicitly open legacy deployment."""
    return (os.environ.get("NEURAL_AUTH_MODE", "on").strip().lower() or "on")


def auth_enabled() -> bool:
    return auth_mode() != "off"


def is_production() -> bool:
    """True when ENVIRONMENT (or the legacy NEURAL_ENV) is production."""
    return (os.environ.get("ENVIRONMENT", "").strip().lower() == "production"
            or os.environ.get("NEURAL_ENV", "").strip().lower() == "production")


def cookie_secure() -> bool:
    raw = os.environ.get("NEURAL_COOKIE_SECURE", "").strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    return is_production()


def cookie_samesite() -> str:
    """Cookie SameSite policy for the session and CSRF cookies.

    Same-origin deployments keep ``lax``. When production serves the console
    from another site (Vercel console + Render API) the cookies must be
    ``none`` + Secure, or the browser never sends them on API requests.
    Set ``NEURAL_COOKIE_SAMESITE=none`` explicitly, or let it follow a
    production build with configured cross-site origins.
    """
    raw = os.environ.get("NEURAL_COOKIE_SAMESITE", "").strip().lower()
    if raw in {"lax", "strict", "none"}:
        # Browsers reject SameSite=None without Secure; never emit that pair.
        return "none" if raw == "none" and cookie_secure() else "lax" if raw == "none" else raw
    if cookie_secure():
        try:
            from src.api.origins import allowed_origins_raw
            if allowed_origins_raw():
                return "none"
        except Exception:                              # noqa: BLE001
            pass
    return "lax"


def session_hours() -> float:
    try:
        value = float(os.environ.get("NEURAL_SESSION_HOURS", "12"))
    except ValueError:
        return 12.0
    return min(168.0, max(0.25, value))


def _db_path() -> Path:
    return Path(load_config().paths.db)


@contextmanager
def connect(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    path = Path(db_path or _db_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def ensure_schema(conn: sqlite3.Connection) -> None:
    """Create auth tables and add audit columns on an existing database."""
    conn.executescript(AUTH_SCHEMA)
    conn.execute(AUDIT_TABLE)
    columns = {row[1] for row in conn.execute("PRAGMA table_info(audit_log)")}
    for name, kind in AUDIT_EXTRA_COLUMNS:
        if name not in columns:
            conn.execute(f"ALTER TABLE audit_log ADD COLUMN {name} {kind}")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts_utc)")


def ensure_auth_schema(db_path: Path | str | None = None) -> None:
    with connect(db_path) as conn:
        ensure_schema(conn)


# ----------------------------------------------------------------- accounts
def _validate_username(username: str) -> str:
    if not isinstance(username, str):
        raise ValueError("username must be text")
    name = username.strip()
    if not USERNAME_RE.match(name):
        raise ValueError(
            "username must be 2-64 characters of letters, digits, '_', '.' or "
            "'-' and start with a letter or digit")
    return name


def _user_public(row: sqlite3.Row) -> dict:
    return {
        "username": row["username"],
        "display_name": row["display_name"],
        "role": row["role"],
        "role_label": ROLE_LABELS.get(row["role"], row["role"]),
        "active": bool(row["active"]),
        "created_ts": row["created_ts"],
        "updated_ts": row["updated_ts"],
        "last_login_ts": row["last_login_ts"],
        "password_changed_ts": row["password_changed_ts"],
    }


def list_users(db_path: Path | str | None = None) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM users ORDER BY username").fetchall()
    return [_user_public(row) for row in rows]


def get_user(username: str, db_path: Path | str | None = None) -> dict | None:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    return _user_public(row) if row is not None else None


def count_users(role: str | None = None, active_only: bool = False,
                db_path: Path | str | None = None) -> int:
    query = "SELECT COUNT(*) FROM users WHERE 1=1"
    params: list = []
    if role is not None:
        query += " AND role = ?"
        params.append(role)
    if active_only:
        query += " AND active = 1"
    with connect(db_path) as conn:
        return int(conn.execute(query, params).fetchone()[0])


def create_user(username: str, password: str, role: str, *,
                display_name: str | None = None,
                db_path: Path | str | None = None) -> dict:
    name = _validate_username(username)
    if role not in ROLES:
        raise ValueError("role must be one of " + ", ".join(ROLES))
    check_password_policy(password)
    now = _now()
    password_hash = hash_password(password)
    with connect(db_path) as conn:
        exists = conn.execute(
            "SELECT 1 FROM users WHERE username = ?", (name,)).fetchone()
        if exists is not None:
            raise ValueError(f"user {name!r} already exists")
        conn.execute(
            "INSERT INTO users (username, display_name, password_hash, role,"
            " active, created_ts, updated_ts, last_login_ts,"
            " password_changed_ts) VALUES (?,?,?,?,?,?,?,?,?)",
            (name, (display_name or "").strip() or None, password_hash, role,
             1, now, now, None, now))
    return get_user(name, db_path) or {}


def update_user(username: str, *, role: str | None = None,
                display_name: str | None = None,
                active: bool | None = None,
                password: str | None = None,
                db_path: Path | str | None = None) -> dict:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if row is None:
            raise LookupError(f"no user {username!r}")
        new_role = row["role"] if role is None else role
        if new_role not in ROLES:
            raise ValueError("role must be one of " + ", ".join(ROLES))
        new_active = int(bool(row["active"])) if active is None else int(active)
        # Never leave the deployment without an active administrator.
        if row["role"] == "administrator" and row["active"]:
            admins = conn.execute(
                "SELECT COUNT(*) FROM users WHERE role = 'administrator'"
                " AND active = 1").fetchone()[0]
            losing = new_role != "administrator" or not new_active
            if losing and admins <= 1:
                raise ValueError(
                    "The last active administrator cannot be demoted or "
                    "disabled.")
        now = _now()
        password_hash = row["password_hash"]
        changed_ts = row["password_changed_ts"]
        if password is not None:
            check_password_policy(password)
            password_hash = hash_password(password)
            changed_ts = now
        new_display = (row["display_name"] if display_name is None
                       else ((display_name or "").strip() or None))
        conn.execute(
            "UPDATE users SET display_name = ?, password_hash = ?, role = ?,"
            " active = ?, updated_ts = ?, password_changed_ts = ?"
            " WHERE username = ?",
            (new_display, password_hash, new_role, new_active, now,
             changed_ts, username))
        if password is not None or not new_active:
            conn.execute(
                "UPDATE auth_sessions SET revoked_ts = ?"
                " WHERE username = ? AND revoked_ts IS NULL",
                (now, username))
    return get_user(username, db_path) or {}


def delete_user(username: str,
                db_path: Path | str | None = None) -> bool:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if row is None:
            return False
        if row["role"] == "administrator":
            admins = conn.execute(
                "SELECT COUNT(*) FROM users WHERE role = 'administrator'"
                " AND active = 1").fetchone()[0]
            if admins <= 1:
                raise ValueError("The last active administrator cannot be "
                                 "deleted.")
        conn.execute("DELETE FROM auth_sessions WHERE username = ?",
                     (username,))
        conn.execute("DELETE FROM users WHERE username = ?", (username,))
    return True


def verify_credentials(username: str, password: str,
                       db_path: Path | str | None = None) -> dict | None:
    """Return the public user on a matching active account, else None."""
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if row is None or not row["active"]:
        # Run a hash anyway to keep the timing close for unknown usernames.
        verify_password(password or "", hash_password("invalid-timing-fill"))
        return None
    if not verify_password(password, row["password_hash"]):
        return None
    return _user_public(row)


def set_login_success(username: str) -> None:
    now = _now()
    with connect() as conn:
        conn.execute("UPDATE users SET last_login_ts = ? WHERE username = ?",
                     (now, username))


# ----------------------------------------------------------------- sessions
def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(username: str, *, ip: str | None = None,
                   user_agent: str | None = None) -> dict:
    """Create a session and return the raw token (shown once, never stored)."""
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    now_dt = datetime.now(timezone.utc)
    expires = (now_dt + timedelta(hours=session_hours())).isoformat(
        timespec="seconds")
    with connect() as conn:
        conn.execute(
            "INSERT INTO auth_sessions (token_hash, username, csrf_token,"
            " created_ts, expires_ts, last_seen_ts, revoked_ts, ip,"
            " user_agent) VALUES (?,?,?,?,?,?,?,?,?)",
            (_token_hash(token), username, csrf,
             now_dt.isoformat(timespec="seconds"), expires,
             now_dt.isoformat(timespec="seconds"), None, ip,
             (user_agent or "")[:200] or None))
    return {"token": token, "csrf_token": csrf, "expires_ts": expires}


def validate_session(token: str) -> dict | None:
    """Return {user, session} when the token maps to a live session."""
    if not token or len(token) > 256:
        return None
    digest = _token_hash(token)
    now = _now()
    with connect() as conn:
        row = conn.execute(
            "SELECT s.*, u.display_name, u.role, u.active, u.created_ts,"
            " u.updated_ts, u.last_login_ts, u.password_changed_ts,"
            " u.password_hash FROM auth_sessions s"
            " JOIN users u ON u.username = s.username"
            " WHERE s.token_hash = ?", (digest,)).fetchone()
        if row is None:
            return None
        if row["revoked_ts"] is not None or row["expires_ts"] <= now:
            return None
        if not row["active"]:
            return None
        # A password change invalidates every session issued before it.
        if row["password_changed_ts"] and row["created_ts"] < \
                row["password_changed_ts"]:
            return None
        user = {
            "username": row["username"],
            "display_name": row["display_name"],
            "role": row["role"],
            "role_label": ROLE_LABELS.get(row["role"], row["role"]),
            "active": True,
            "created_ts": row["created_ts"],
            "updated_ts": row["updated_ts"],
            "last_login_ts": row["last_login_ts"],
            "password_changed_ts": row["password_changed_ts"],
        }
        session = {
            "csrf_token": row["csrf_token"],
            "created_ts": row["created_ts"],
            "expires_ts": row["expires_ts"],
        }
        conn.execute(
            "UPDATE auth_sessions SET last_seen_ts = ? WHERE token_hash = ?",
            (now, digest))
    return {"user": user, "session": session}


def revoke_session(token: str) -> bool:
    if not token:
        return False
    with connect() as conn:
        cursor = conn.execute(
            "UPDATE auth_sessions SET revoked_ts = ?"
            " WHERE token_hash = ? AND revoked_ts IS NULL",
            (_now(), _token_hash(token)))
        return cursor.rowcount > 0


def revoke_user_sessions(username: str, *, keep_token: str | None = None) -> int:
    with connect() as conn:
        if keep_token:
            cursor = conn.execute(
                "UPDATE auth_sessions SET revoked_ts = ?"
                " WHERE username = ? AND revoked_ts IS NULL"
                " AND token_hash != ?",
                (_now(), username, _token_hash(keep_token)))
        else:
            cursor = conn.execute(
                "UPDATE auth_sessions SET revoked_ts = ?"
                " WHERE username = ? AND revoked_ts IS NULL",
                (_now(), username))
        return cursor.rowcount


def purge_expired_sessions_before(cutoff_iso: str) -> int:
    """Delete old revoked/expired session rows during retention."""
    with connect() as conn:
        cursor = conn.execute(
            "DELETE FROM auth_sessions WHERE expires_ts < ?", (cutoff_iso,))
        return cursor.rowcount


# ----------------------------------------------------------- login attempts
def _login_window_seconds() -> int:
    try:
        return max(10, int(os.environ.get("NEURAL_LOGIN_WINDOW_SECONDS", "300")))
    except ValueError:
        return 300


def _login_max_failures() -> int:
    try:
        return max(1, int(os.environ.get("NEURAL_LOGIN_MAX_FAILURES", "5")))
    except ValueError:
        return 5


def record_login_attempt(ip: str | None, username: str | None,
                         success: bool, reason: str | None = None) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO login_attempts (ts_utc, ip, username, success,"
            " reason) VALUES (?,?,?,?,?)",
            (_now(), ip, (username or "")[:80] or None, int(success),
             reason))


def login_rate_limit(ip: str | None, username: str | None) -> dict:
    """Return {limited, retry_after_s, failures} using stored attempts."""
    window = _login_window_seconds()
    cutoff = (datetime.now(timezone.utc) - timedelta(seconds=window)).isoformat(
        timespec="seconds")
    max_failures = _login_max_failures()
    with connect() as conn:
        pair = conn.execute(
            "SELECT COUNT(*) AS n, MAX(ts_utc) AS last FROM login_attempts"
            " WHERE success = 0 AND ts_utc > ? AND COALESCE(ip, '') = ?"
            " AND COALESCE(username, '') = ?", (cutoff, ip or "",
                                               username or "")).fetchone()
        by_ip = conn.execute(
            "SELECT COUNT(*) AS n FROM login_attempts"
            " WHERE success = 0 AND ts_utc > ? AND COALESCE(ip, '') = ?",
            (cutoff, ip or "")).fetchone()
    failures = int(pair["n"] or 0)
    ip_failures = int(by_ip["n"] or 0)
    limited = failures >= max_failures or ip_failures >= max_failures * 4
    retry = 0
    if limited:
        try:
            last = datetime.fromisoformat(pair["last"])
        except (TypeError, ValueError):
            last = datetime.now(timezone.utc)
        retry = max(1, int(window - (datetime.now(timezone.utc)
                                     - last).total_seconds()))
    return {"limited": limited, "retry_after_s": retry,
            "failures": failures, "ip_failures": ip_failures}


def clear_login_failures(ip: str | None, username: str | None) -> None:
    cutoff = (datetime.now(timezone.utc) - timedelta(
        seconds=_login_window_seconds())).isoformat(timespec="seconds")
    with connect() as conn:
        conn.execute(
            "DELETE FROM login_attempts WHERE success = 0 AND ts_utc > ?"
            " AND COALESCE(ip, '') = ? AND COALESCE(username, '') = ?",
            (cutoff, ip or "", username or ""))


# -------------------------------------------------------------------- audit
def write_audit(*, method: str, path: str, status: int | None,
                client: str | None, actor: str | None,
                actor_role: str | None = None, action: str | None = None,
                db_path: Path | str | None = None) -> None:
    clean_path = path.split("?", 1)[0][:400]
    with connect(db_path) as conn:
        ensure_schema(conn)
        conn.execute(
            "INSERT INTO audit_log (ts_utc, method, path, status, client,"
            " actor, actor_user, actor_role, action) VALUES (?,?,?,?,?,?,?,?,?)",
            (_now(), method, clean_path, status, client, actor, actor,
             actor_role, action))


def list_audit(limit: int = 200, offset: int = 0,
               db_path: Path | str | None = None) -> list[dict]:
    with connect(db_path) as conn:
        ensure_schema(conn)
        rows = conn.execute(
            "SELECT id, ts_utc, method, path, status, client, actor,"
            " actor_user, actor_role, action FROM audit_log"
            " ORDER BY id DESC LIMIT ? OFFSET ?",
            (max(1, min(1000, limit)), max(0, offset))).fetchall()
    return [dict(row) for row in rows]


def purge_audit_before(cutoff_iso: str) -> int:
    with connect() as conn:
        ensure_schema(conn)
        cursor = conn.execute(
            "DELETE FROM audit_log WHERE ts_utc < ?", (cutoff_iso,))
        return cursor.rowcount


# ---------------------------------------------------------------- bootstrap
def ensure_bootstrap_admin(db_path: Path | str | None = None) -> dict:
    """Create the first administrator once; never overwrite an account.

    The password comes from ``NEURAL_ADMIN_PASSWORD``. If it is not set, a
    random password is generated and written to ``data/admin_bootstrap.txt``
    with owner-only permissions; neither the password nor the hash is logged.
    """
    with connect(db_path) as conn:
        ensure_schema(conn)
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if count > 0:
        return {"created": False, "reason": "accounts already exist"}
    username = os.environ.get("NEURAL_ADMIN_USERNAME", "admin").strip() or "admin"
    if not USERNAME_RE.match(username):
        raise RuntimeError("NEURAL_ADMIN_USERNAME is not a valid username.")
    password = os.environ.get("NEURAL_ADMIN_PASSWORD", "")
    generated = False
    if not password:
        password = secrets.token_urlsafe(18)
        generated = True
    try:
        check_password_policy(password)
    except PasswordError as exc:
        raise RuntimeError(
            f"NEURAL_ADMIN_PASSWORD does not meet the policy: {exc}") from exc
    create_user(username, password, "administrator", display_name="Administrator",
                db_path=db_path)
    note: dict = {"created": True, "username": username, "generated": generated}
    if generated:
        target = Path(db_path).parent if db_path else Path(
            load_config().paths.db).parent
        target.mkdir(parents=True, exist_ok=True)
        bootstrap_file = target / "admin_bootstrap.txt"
        bootstrap_file.write_text(
            "NEURAL COMMAND first-start administrator\n"
            f"username: {username}\npassword: {password}\n\n"
            "Sign in, change this password, then delete this file.\n",
            encoding="utf-8")
        try:
            bootstrap_file.chmod(0o600)
        except OSError:
            pass
        note["bootstrap_file"] = str(bootstrap_file)
        print(
            "NEURAL COMMAND: created the first administrator. Read the "
            f"one-time password from {bootstrap_file} (owner-only), sign in, "
            "change it and delete the file.",
            file=sys.stderr)
    return note


def user_permissions(user: dict) -> list[str]:
    return permissions_for(user["role"])


def user_can(user: dict | None, permission: str) -> bool:
    return bool(user) and has_permission(user["role"], permission)
