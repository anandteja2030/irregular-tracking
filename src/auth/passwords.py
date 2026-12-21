"""Password hashing with PBKDF2-HMAC-SHA256 from the standard library."""
from __future__ import annotations

import hashlib
import hmac
import secrets

ALGORITHM = "pbkdf2_sha256"
# OWASP 2023 guidance for PBKDF2-HMAC-SHA256. The value is stored in each
# hash, so a future increase still verifies old passwords and can be flagged
# for rehash on the next successful login.
ITERATIONS = 600_000
SALT_BYTES = 16
MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 256


class PasswordError(ValueError):
    """A password that does not meet the policy or a malformed hash."""


def check_password_policy(password: str) -> None:
    if not isinstance(password, str):
        raise PasswordError("Password must be text.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise PasswordError(
            f"Password must have at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise PasswordError(
            f"Password must have at most {MAX_PASSWORD_LENGTH} characters.")
    if password.strip() != password:
        raise PasswordError("Password must not start or end with spaces.")
    if password.lower() in {"password", "1234567890", "administrator"}:
        raise PasswordError("Password is too common.")


def hash_password(password: str, *, iterations: int = ITERATIONS) -> str:
    if not isinstance(password, str) or not password:
        raise PasswordError("Password must not be empty.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise PasswordError("Password is too long.")
    salt = secrets.token_bytes(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations)
    return (f"{ALGORITHM}${iterations}${salt.hex()}${digest.hex()}")


def verify_password(password: str, stored: str) -> bool:
    """Constant-time verification. A malformed hash never authenticates."""
    try:
        algorithm, iterations_text, salt_hex, digest_hex = stored.split("$")
        if algorithm != ALGORITHM:
            return False
        iterations = int(iterations_text)
        if iterations < 100_000 or iterations > 10_000_000:
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (AttributeError, ValueError):
        return False
    if not isinstance(password, str) or len(password) > MAX_PASSWORD_LENGTH:
        return False
    candidate = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(candidate, expected)


def needs_rehash(stored: str) -> bool:
    try:
        algorithm, iterations_text, _, _ = stored.split("$")
        return algorithm != ALGORITHM or int(iterations_text) < ITERATIONS
    except (AttributeError, ValueError):
        return True
