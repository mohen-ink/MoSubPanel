"""Authentication and session management for MoSubPanel (stdlib only)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import defaultdict

PBKDF2_ITERATIONS = 200_000
SESSION_TTL_SECONDS = 7 * 24 * 3600
SESSION_COOKIE_NAME = "mosub_session"

# Rate limiter: max 8 failed login attempts per IP within 10 minutes
MAX_LOGIN_FAILURES = 8
RATE_LIMIT_WINDOW = 600


def hash_password(password: str, salt_hex: str | None = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iter_str, salt_hex, hash_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(dk, expected)
    except Exception:
        return False


def generate_secret(nbytes: int = 32) -> str:
    return secrets.token_hex(nbytes)


def create_session_token(secret: str, ttl: int = SESSION_TTL_SECONDS) -> str:
    payload = {
        "iat": int(time.time()),
        "exp": int(time.time()) + ttl,
        "nonce": secrets.token_hex(8),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_session_token(token: str, secret: str) -> bool:
    if not token or "." not in token or not secret:
        return False
    try:
        b64, sig = token.rsplit(".", 1)
        expected_sig = hmac.new(secret.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return False
        pad = "=" * (-len(b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(b64 + pad).decode("utf-8"))
        return int(payload.get("exp", 0)) > int(time.time())
    except Exception:
        return False


def parse_cookies(cookie_header: str | None) -> dict[str, str]:
    cookies: dict[str, str] = {}
    if not cookie_header:
        return cookies
    for part in cookie_header.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            cookies[k.strip()] = v.strip()
    return cookies


class LoginRateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._failures: dict[str, list[float]] = defaultdict(list)

    def _prune(self, ip: str, now: float) -> None:
        cutoff = now - RATE_LIMIT_WINDOW
        self._failures[ip] = [t for t in self._failures[ip] if t > cutoff]

    def is_blocked(self, ip: str) -> tuple[bool, int]:
        now = time.time()
        with self._lock:
            self._prune(ip, now)
            if len(self._failures[ip]) >= MAX_LOGIN_FAILURES:
                retry_after = int(RATE_LIMIT_WINDOW - (now - self._failures[ip][0])) + 1
                return True, max(retry_after, 1)
            return False, 0

    def record_failure(self, ip: str) -> None:
        now = time.time()
        with self._lock:
            self._prune(ip, now)
            self._failures[ip].append(now)

    def clear(self, ip: str) -> None:
        with self._lock:
            self._failures.pop(ip, None)
