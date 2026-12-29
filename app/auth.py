"""One user, one password, and a signed cookie that lasts a year."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from pathlib import Path

COOKIE = "session"
LIFETIME = 365 * 24 * 3600
MAX_TRIES, TRY_WINDOW = 8, 15 * 60


class Auth:
    def __init__(self, vault: Path, password: str):
        if len(password) < 10:
            raise SystemExit("Set APP_PASSWORD to at least 10 characters (see .env.example).")
        self._password = password.encode()
        # Changing the password signs every device out.
        self._key = hmac.digest(_secret(vault / ".app" / "secret"), self._password, "sha256")
        self._failures: dict[str, list[float]] = {}

    def blocked(self, address: str) -> bool:
        since = time.time() - TRY_WINDOW
        recent = [t for t in self._failures.get(address, []) if t > since]
        self._failures[address] = recent
        return len(recent) >= MAX_TRIES

    def check_password(self, address: str, password: str) -> bool:
        if hmac.compare_digest(password.encode(), self._password):
            self._failures.pop(address, None)
            return True
        self._failures.setdefault(address, []).append(time.time())
        return False

    def _sign(self, expires: str) -> str:
        return hmac.new(self._key, expires.encode(), hashlib.sha256).hexdigest()

    def new_cookie(self) -> str:
        expires = str(int(time.time()) + LIFETIME)
        return f"{expires}.{self._sign(expires)}"

    def valid(self, cookie: str | None) -> bool:
        expires, _, signature = (cookie or "").partition(".")
        return (hmac.compare_digest(signature.encode(), self._sign(expires).encode())
                and expires.isdigit() and int(expires) > time.time())


def _secret(path: Path) -> bytes:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(handle, "wb") as file:
            file.write(secrets.token_bytes(32))
    return path.read_bytes()
