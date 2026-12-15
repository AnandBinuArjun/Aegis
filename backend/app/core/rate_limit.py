"""Distributed sliding-window rate limiter with atomic Redis Lua backend + emergency isolation.

Design:
- `RedisSlidingWindowBackend` executes an atomic Redis Lua sorted-set sliding window
  across multiple API instances (`ZREMRANGEBYSCORE`, `ZCARD`, `ZADD`, `EXPIRE`).
- Graceful fallback to isolated in-memory limiter if Redis is unreachable so a cache
  outage NEVER silently drops legitimate emergency SOS events.
- Separate `emergency:*` vs ordinary API budgets with abuse telemetry counters.
"""

from __future__ import annotations

import threading
import time
import uuid
from collections import defaultdict, deque
from typing import Any, Protocol

from fastapi import HTTPException, status

from app.core.logging import get_logger

logger = get_logger("rate_limit")

# Atomic server-side sliding-window algorithm in Redis Lua
_REDIS_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now_ms = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]

redis.call('ZREMRANGEBYSCORE', key, '-inf', now_ms - window_ms)
local count = redis.call('ZCARD', key)
if count >= limit then
  return {0, count}
end
redis.call('ZADD', key, now_ms, member)
redis.call('PEXPIRE', key, window_ms)
return {1, count + 1}
"""


class RateLimitBackend(Protocol):
    def hit(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        """Record one request. Returns (allowed, current_count)."""


class RedisSlidingWindowBackend:
    """Atomic multi-instance Redis sliding-window rate limiter."""

    def __init__(self, redis_client: Any) -> None:
        self._redis = redis_client
        self._script = redis_client.register_script(_REDIS_SLIDING_WINDOW_LUA)

    def hit(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        now_ms = int(time.time() * 1000)
        window_ms = window_seconds * 1000
        member = f"{now_ms}-{uuid.uuid4().hex[:8]}"
        allowed_int, count = self._script(
            keys=[f"aegis:rl:{key}"],
            args=[now_ms, window_ms, limit, member],
        )
        return bool(int(allowed_int)), int(count)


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
                extra={
                    "structured_data": {
                        "key_prefix": key.split(":")[0],
                        "is_emergency": is_emergency,
                        "error": type(exc).__name__,
                    }
                },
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
                extra={
                    "structured_data": {
                        "key_prefix": key.split(":")[0],
                        "count": count,
                        "limit": limit,
                    }
                },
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
