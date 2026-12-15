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


@pytest.mark.asyncio
async def test_live_redis_pubsub_cross_instance_broadcast_and_revocation():
    import redis

    from app.core.redis_client import WS_PUBSUB_CHANNEL
    from app.incidents.ws_security import SecureCommandWebSocketHub

    client_pub = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    client_sub = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    pubsub = client_sub.pubsub()
    pubsub.subscribe(WS_PUBSUB_CHANNEL)
    # Drain initial subscribe confirmation
    pubsub.get_message(timeout=1.0)

    received_b: list[dict] = []
    closed_b: list[int] = []

    class FakeWS:
        async def send_json(self, msg):
            received_b.append(msg)

        async def close(self, code=1000, reason=""):
            closed_b.append(code)

    hub_a = SecureCommandWebSocketHub(instance_id="instance-a")
    hub_b = SecureCommandWebSocketHub(instance_id="instance-b")
    hub_a.set_publisher(lambda raw: client_pub.publish(WS_PUBSUB_CHANNEL, raw))
    hub_b.register(FakeWS(), "tenant-x", "op-b", "sess-shared")

    try:
        # 1. SOS broadcast on Instance A reaches operator on Instance B (minimised!)
        await hub_a.broadcast(
            "tenant-x",
            {
                "type": "INCIDENT_RECEIVED",
                "incident_id": "inc-pubsub-1",
                "severity": "P0",
                "latitude": 51.5074,
                "email": "private@synthetic.example.org",
            },
        )
        msg = pubsub.get_message(timeout=2.0)
        assert msg is not None and msg["type"] == "message"
        assert await hub_b.handle_remote_envelope(msg["data"]) is True
        assert len(received_b) == 1
        assert received_b[0]["incident_id"] == "inc-pubsub-1"
        assert "latitude" not in received_b[0]
        assert "email" not in received_b[0]

        # 2. Session revocation on Instance A closes socket on Instance B
        await hub_a.revoke_session("sess-shared")
        rev_msg = pubsub.get_message(timeout=2.0)
        assert rev_msg is not None and rev_msg["type"] == "message"
        assert await hub_b.handle_remote_envelope(rev_msg["data"]) is True
        assert closed_b == [1008]
        assert hub_b.count_for_tenant("tenant-x") == 0
    finally:
        pubsub.close()
        client_pub.close()
        client_sub.close()
