"""In-memory sliding-window rate limiter for API protection."""

import asyncio
import time
from collections import defaultdict, deque


class InMemoryRateLimiter:
    """Thread/async-safe per-client sliding window rate limiter."""

    def __init__(self, max_requests_per_minute: int = 600) -> None:
        self.max_requests = max_requests_per_minute
        self.window_seconds = 60.0
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def is_allowed(self, client_key: str) -> tuple[bool, int]:
        """Check whether a client request is within quota; return (allowed, remaining)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds

        async with self._lock:
            bucket = self._hits[client_key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()

            if len(bucket) >= self.max_requests:
                return False, 0

            bucket.append(now)
            remaining = max(0, self.max_requests - len(bucket))
            return True, remaining

    async def reset(self) -> None:
        """Clear all tracked rate-limit buckets."""
        async with self._lock:
            self._hits.clear()
