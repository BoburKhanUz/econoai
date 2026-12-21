"""In-process throttles for the auth endpoints (no new service: ADR-004 keeps Redis out of the MVP).

- `UnknownEmailLockout`: the per-user lockout lives in the database (users.failed_logins/locked_until),
  so before this an unknown email was never "locked" and the 429 after N failures revealed which emails
  have an account. Unknown emails now go through the same lockout, in memory, with the same messages.
- `AttemptLimiter`: a sliding-window limit, used for wrong invitation codes (brute force).

State is per API process (the compose stack runs one uvicorn process) and is lost on restart, which
only shortens a lockout. It lives on `app.state`, so each app instance (and each test) starts clean.
"""

import threading
import time
from collections import deque


class UnknownEmailLockout:
    def __init__(self, max_keys: int = 10_000):
        self.max_keys = max_keys
        self._lock = threading.Lock()
        self._state: dict[str, tuple[int, float]] = {}  # email -> (failures, locked_until monotonic)

    def locked_for(self, email: str) -> float:
        """Seconds the email is still locked (0 = not locked)."""
        with self._lock:
            _, until = self._state.get(email, (0, 0.0))
        return max(0.0, until - time.monotonic())

    def record_failure(self, email: str, max_failed: int, lockout_seconds: float) -> None:
        """Same rule as the database lockout: after max_failed failures, lock and reset the count."""
        now = time.monotonic()
        with self._lock:
            failures, until = self._state.get(email, (0, 0.0))
            failures += 1
            if failures >= max_failed:
                failures, until = 0, now + lockout_seconds
            self._state[email] = (failures, until)
            if len(self._state) > self.max_keys:
                self._prune(now)

    def _prune(self, now: float) -> None:
        self._state = {k: v for k, v in self._state.items() if v[1] > now}
        if len(self._state) > self.max_keys:  # flooded with locked keys: forget the oldest locks
            keep = sorted(self._state.items(), key=lambda kv: kv[1][1])[-self.max_keys // 2 :]
            self._state = dict(keep)


class AttemptLimiter:
    """At most `limit` recorded attempts per key within `window_seconds`."""

    def __init__(self, limit: int, window_seconds: float):
        self.limit = limit
        self.window = window_seconds
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def _fresh(self, key: str, now: float) -> deque[float]:
        hits = self._hits.setdefault(key, deque())
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        return hits

    def retry_after(self, key: str) -> float:
        """Seconds until the next attempt is allowed (0 = allowed now)."""
        now = time.monotonic()
        with self._lock:
            hits = self._fresh(key, now)
            if len(hits) < self.limit:
                return 0.0
            return max(0.0, hits[0] + self.window - now)

    def record(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._fresh(key, now).append(now)
