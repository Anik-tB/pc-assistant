"""
Whoever can use the API controls the computer. So every request needs the token, and it must not be possible for
a web page the user visits to use the login of the browser.
"""

import hashlib
import hmac
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterable, Optional
from urllib.parse import urlsplit

COOKIE = "pc_assistant"
LOCAL = {"localhost", "127.0.0.1", "::1"}


def load_token(config: Dict[str, Any], directory: Path) -> str:
    token = str(config["web"]["token"] or "")
    if token:
        if len(token) < 16:
            raise ValueError("web.token needs at least 16 characters")
        return token
    file = directory / "web-token.txt"
    if file.exists():
        token = file.read_text(encoding="utf-8").strip()
        if len(token) >= 16:
            return token
    token = secrets.token_urlsafe(24)
    file.unlink(missing_ok=True)
    with os.fdopen(os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as handle:
        handle.write(token + "\n")
    return token


class Guard:
    TRIES, WINDOW = 10, 300

    def __init__(self, token: str, allowed_hosts: Iterable[str] = ()) -> None:
        self._token = token.encode()
        self._hosts = LOCAL | {h.lower() for h in allowed_hosts}
        self._wrong: list = []
        self._lock = threading.Lock()

    @property
    def cookie(self) -> str:
        """Not the token itself; changes with it, so a new token ends all logins."""
        return hmac.new(self._token, b"pc-assistant-login", hashlib.sha256).hexdigest()

    def host_ok(self, host: Optional[str]) -> bool:
        """Only known names, so that a foreign name that points to this computer (DNS rebinding) is refused."""
        try:
            return (urlsplit(f"//{host}").hostname or "") in self._hosts
        except ValueError:
            return False

    @staticmethod
    def origin_ok(origin: Optional[str], host: Optional[str]) -> bool:
        """Browsers always send the origin with changes and WebSockets. Other programs do not."""
        return origin is None or origin in (f"http://{host}", f"https://{host}")

    def login(self, token: str) -> Optional[bool]:
        """None: too many wrong tries."""
        with self._lock:
            now = time.monotonic()
            self._wrong = [t for t in self._wrong if now - t < self.WINDOW]
            if len(self._wrong) >= self.TRIES:
                return None
            right = hmac.compare_digest(token.encode(), self._token)
            if not right:
                self._wrong.append(now)
            return right

    def known(self, cookie: Optional[str], authorization: Optional[str]) -> bool:
        if cookie and hmac.compare_digest(cookie.encode(), self.cookie.encode()):
            return True
        kind, _, value = (authorization or "").partition(" ")
        return kind.lower() == "bearer" and hmac.compare_digest(value.encode(), self._token)
