"""Optional Redis runtime wiring for distributed rate limiting & WebSocket tickets.

In `pilot`/`production`, startup fails closed if Redis cannot be reached so instances
never silently fall back to process-local security state. In `local`/`test`, logs a
warning and retains the in-memory fallback.
"""

from __future__ import annotations

from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.rate_limit import RedisSlidingWindowBackend, rate_limiter
from app.incidents.ws_security import RedisWebSocketTicketStore, set_ws_ticket_store, ws_hub

WS_PUBSUB_CHANNEL = "aegis:ws:events"

logger = get_logger("redis")

_redis_client: Any = None


def get_redis_client() -> Any:
    return _redis_client


def configure_redis_backends() -> dict[str, Any]:
    global _redis_client
    settings = get_settings()
    if not settings.redis_url:
        return {"redis_configured": False, "mode": "in_memory"}

    try:
        import redis  # type: ignore[import-untyped]

        client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=2.0)
        client.ping()
        _redis_client = client
        rate_limiter.set_backend(RedisSlidingWindowBackend(client))
        set_ws_ticket_store(RedisWebSocketTicketStore(client))
        ws_hub.set_publisher(lambda raw: client.publish(WS_PUBSUB_CHANNEL, raw))
        logger.info("Redis runtime backends enabled (rate limiter + WS ticket store + Pub/Sub)")
        return {
            "redis_configured": True,
            "mode": "redis",
            "ws_tickets": "redis",
            "ws_pubsub_channel": WS_PUBSUB_CHANNEL,
        }
    except Exception as exc:
        if settings.environment in ("pilot", "production"):
            raise RuntimeError(
                f"FAIL-CLOSED: Redis is required in environment='{settings.environment}' "
                f"but failed health check: {type(exc).__name__}"
            ) from exc
        logger.warning(
            "Redis unavailable in non-production environment; using in-memory fallback",
            extra={"structured_data": {"environment": settings.environment, "error": type(exc).__name__}},
        )
        _redis_client = None
        return {"redis_configured": False, "mode": "in_memory_fallback"}


def close_redis_client() -> None:
    global _redis_client
    ws_hub.set_publisher(None)
    if _redis_client is not None:
        try:
            _redis_client.close()
        except Exception:
            pass
        _redis_client = None
