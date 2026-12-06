from __future__ import annotations

from collections import defaultdict, deque
from threading import Lock
from time import time

from app.core.config import settings


class LoginRateLimiter:
    """In-memory rate limiter for login attempts.

    Tracks attempts keyed by ``ip:email`` and enforces a maximum number
    of attempts within a configurable time window.

    Limitations:
    - Data is lost on process restart (no persistence).
    - Not suitable for multi-instance deployments without a shared store
      (e.g. Redis).  This implementation is intended for a single‑process
      modular monolith where Redis is not configured.
    """

    def __init__(self, max_attempts: int | None = None, window_seconds: int | None = None) -> None:
        self.max_attempts = max_attempts or settings.login_rate_limit_attempts
        self.window_seconds = window_seconds or settings.login_rate_limit_window_minutes * 60

        self._attempts: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def _make_key(self, ip: str, email: str) -> str:
        """Build the rate‑limit key from IP and email."""
        return f"{ip}:{email}"

    def is_rate_limited(self, ip: str, email: str) -> bool:
        """Return ``True`` if ``email`` from ``ip`` has exceeded the limit.

        The attempt is recorded regardless of the result so that the counter
        reflects actual login traffic.
        """
        key = self._make_key(ip, email)
        now = time()

        with self._lock:
            d = self._attempts[key]
            # Drop timestamps outside the window
            while d and d[0] < now - self.window_seconds:
                d.popleft()
            if len(d) >= self.max_attempts:
                return True
            # Record this attempt
            d.append(now)
            return False

    def reset_key(self, ip: str, email: str) -> None:
        """Clear the attempt counter for a key (call on successful login)."""
        key = self._make_key(ip, email)
        with self._lock:
            self._attempts[key].clear()
