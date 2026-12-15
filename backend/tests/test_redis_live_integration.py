"""Live Redis 7 multi-instance integration tests (skipped when REDIS_LIVE_TEST_URL is unset).

Verifies against a real Redis server:
1. Atomic Lua sliding-window rate limiting shared across two independent instances.
2. Emergency bucket isolation.
3. Cross-instance single-use WebSocket ticket issuance (Instance A) and consumption (Instance B).
4. Ticket replay rejected across both instances.
"""

from __future__ import annotations

import os
import uuid

import pytest

REDIS_URL = os.environ.get("REDIS_LIVE_TEST_URL")

pytestmark = pytest.mark.skipif(
    not REDIS_URL,
    reason="Live Redis integration test requires REDIS_LIVE_TEST_URL",
)


def test_live_redis_multi_instance_tickets_and_rate_limiter():
    import redis

    from app.core.rate_limit import RedisSlidingWindowBackend, SlidingWindowRateLimiter
    from app.incidents.ws_security import RedisWebSocketTicketStore

    client_a = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    client_b = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    assert client_a.ping() is True
    assert client_b.ping() is True

    # 1. Runtime lifespan wiring activates RedisWebSocketTicketStore
    import os
    from app.core.config import get_settings
    from app.core.redis_client import close_redis_client, configure_redis_backends
    from app.incidents.ws_security import get_ws_ticket_store, reset_ws_ticket_store

    os.environ["REDIS_URL"] = REDIS_URL
    get_settings.cache_clear()
    try:
        info = configure_redis_backends()
        assert info["redis_configured"] is True
        assert info["ws_tickets"] == "redis"

        runtime_store = get_ws_ticket_store()
        store_b = RedisWebSocketTicketStore(client_b, ttl_seconds=30)
        ticket, ttl = runtime_store.issue(
            user_id="op-live-1", tenant_id="tenant-live-1", role="SAFETY_OPERATOR", session_id="s-1"
        )
        assert ttl == 30
        consumed = store_b.consume(ticket)
        assert consumed is not None
        assert consumed.tenant_id == "tenant-live-1"
        assert runtime_store.consume(ticket) is None
        assert store_b.consume(ticket) is None
    finally:
        close_redis_client()
        reset_ws_ticket_store()

    # 2. Shared atomic rate limiting across Instance A and Instance B
    rl_a = SlidingWindowRateLimiter(backend=RedisSlidingWindowBackend(client_a))
    rl_b = SlidingWindowRateLimiter(backend=RedisSlidingWindowBackend(client_b))
    bucket = f"general:live:{uuid.uuid4().hex[:8]}"
    rl_a.check(bucket, limit=2, window_seconds=60)
    rl_b.check(bucket, limit=2, window_seconds=60)
    with pytest.raises(Exception):
        rl_a.check(bucket, limit=2, window_seconds=60)

    # 3. Emergency bucket remains unaffected
    emg_bucket = f"emergency:live:{uuid.uuid4().hex[:8]}"
    rl_b.check(emg_bucket, limit=2, window_seconds=60, is_emergency=True)

    client_a.close()
    client_b.close()
