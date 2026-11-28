"""Slows down password guessing: too many wrong passwords for one username, and
that username must wait a few minutes before trying again.

Counted per username, not per computer: behind the dev proxy every request
seems to come from the same address, so counting by address would lock
everyone out at once.

The trade-off: someone could lock a real user out by typing wrong passwords
on purpose. So the wait is short (at most 5 minutes), and nothing is locked for
good. Counts are kept in memory, so they reset when the backend restarts.
"""

import math
import threading
import time
from collections import deque

MAX_FAILURES = 5
WINDOW_SECONDS = 5 * 60


class LoginThrottle:
    def __init__(self) -> None:
        self._failures: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def seconds_to_wait(self, username: str) -> int:
        """0 if this username may try now. Otherwise how long until it may."""
        with self._lock:
            if username not in self._failures:
                return 0
            now = time.monotonic()
            failures = self._recent(username, now)
            if len(failures) < MAX_FAILURES:
                return 0
            # Allowed again once the oldest counted failure is too old to count
            return max(1, math.ceil(failures[0] + WINDOW_SECONDS - now))

    def failed(self, username: str) -> None:
        with self._lock:
            now = time.monotonic()
            self._recent(username, now).append(now)
            if len(self._failures) > 10_000:
                # Someone is trying lots of usernames: forget the ones that have expired
                for name in list(self._failures):
                    if not self._recent(name, now):
                        del self._failures[name]

    def succeeded(self, username: str) -> None:
        with self._lock:
            self._failures.pop(username, None)

    def clear(self) -> None:
        """For tests."""
        with self._lock:
            self._failures.clear()

    def _recent(self, username: str, now: float) -> deque[float]:
        failures = self._failures.setdefault(username, deque())
        while failures and failures[0] <= now - WINDOW_SECONDS:
            failures.popleft()  # too old to count
        return failures


login_throttle = LoginThrottle()
