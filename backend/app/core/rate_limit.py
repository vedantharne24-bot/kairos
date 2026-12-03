"""Small in-process sliding-window rate limiter.

Adequate for a single API instance. For horizontally scaled deployments move the counters to
Redis (same interface) so limits are shared across instances.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from app.core.errors import RateLimitedError


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int, message: str):
        self.limit = limit
        self.window = window_seconds
        self.message = message
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            bucket = self._hits[key]
            while bucket and now - bucket[0] > self.window:
                bucket.popleft()
            if len(bucket) >= self.limit:
                retry = int(self.window - (now - bucket[0])) + 1
                raise RateLimitedError(self.message, details={"retry_after_seconds": retry})
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


login_limiter = RateLimiter(10, 300, "Too many sign-in attempts. Please wait a few minutes.")
register_limiter = RateLimiter(10, 3600, "Too many accounts created from this network. Try again later.")
demo_limiter = RateLimiter(60, 60, "The live demo is busy. Please slow down a little.")
college_link_limiter = RateLimiter(6, 900, "Too many verification attempts. Please wait a few minutes.")
college_sync_limiter = RateLimiter(4, 60, "You just synced. Your records also update automatically.")
