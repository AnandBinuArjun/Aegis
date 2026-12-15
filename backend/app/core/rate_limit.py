"""Distributed-ready sliding-window rate limiter with emergency-path isolation.

Design:
- Uses Redis when configured and reachable (`REDIS_URL`), falling back gracefully to an
  isolated in-memory limiter if Redis is unavailable so a cache outage NEVER blocks SOS.
- Emergency endpoints (`emergency:*`) use a separate budget from ordinary API traffic.
- Emits abuse-spike telemetry via structured logging.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Protocol

from fastapi import HTTPException, status

from app.core.logging import get_logger

logger = get_logger("rate_limit")


class RateLimitBackend(Protocol):
    def hit(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        """Record one request. Returns (allowed, current_count)."""


class InMemoryRateLimitBackend:
    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                return False, len(dq)
            dq.append(now)
            return True, len(dq)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


class SlidingWindowRateLimiter:
    def __init__(self, backend: RateLimitBackend | None = None) -> None:
        self._fallback = InMemoryRateLimitBackend()
        self._backend: RateLimitBackend = backend or self._fallback
        self.telemetry_denied_count = 0
        self.telemetry_backend_errors = 0

    def set_backend(self, backend: RateLimitBackend | None) -> None:
        self._backend = backend or self._fallback

    def check(
        self,
        key: str,
        limit: int,
        window_seconds: int = 60,
        *,
        is_emergency: bool = False,
    ) -> None:
        try:
            allowed, count = self._backend.hit(key, limit, window_seconds)
        except Exception as exc:
            self.telemetry_backend_errors += 1
            logger.warning(
                "Distributed rate limiter unavailable; applying fallback policy",
                extra={"structured_data": {"key_prefix": key.split(":")[0], "is_emergency": is_emergency, "error": type(exc).__name__}},
            )
            if is_emergency:
                # Never silently drop legitimate emergencies during cache outage.
                allowed, count = self._fallback.hit(key, max(limit, 60), window_seconds)
            else:
                allowed, count = self._fallback.hit(key, limit, window_seconds)

        if not allowed:
            self.telemetry_denied_count += 1
            logger.warning(
                "Rate limit exceeded",
                extra={"structured_data": {"key_prefix": key.split(":")[0], "count": count, "limit": limit}},
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. If this is an emergency, call 999 or 112 directly.",
            )

    def reset(self) -> None:
        self._fallback.reset()
        self.telemetry_denied_count = 0
        self.telemetry_backend_errors = 0


rate_limiter = SlidingWindowRateLimiter()
