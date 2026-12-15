"""Redis runtime wiring: sync publisher, rate limiter, WS tickets, AND async Pub/Sub subscriber.

Critical Phase 19 design:
- Every backend instance starts an asynchronous Redis Pub/Sub subscriber task during
  FastAPI lifespan so cross-instance WS broadcasts and session revocations are processed
  automatically without manual handler calls.
- Subscriber automatically reconnects & resubscribes on interruption with visible health state.
- Redis Pub/Sub is a best-effort live UI transport; PostgreSQL remains the source of truth.
"""

from __future__ import annotations

import asyncio
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.rate_limit import RedisSlidingWindowBackend, rate_limiter
from app.incidents.ws_security import RedisWebSocketTicketStore, set_ws_ticket_store, ws_hub

logger = get_logger("redis")

WS_PUBSUB_CHANNEL = "aegis:ws:events"

_redis_client: Any = None
_subscriber_task: asyncio.Task[None] | None = None
_subscriber_connected: bool = False
_subscriber_errors: int = 0
_subscriber_last_error: str | None = None
_redis_configured: bool = False


def get_redis_client() -> Any:
    return _redis_client


def get_redis_health() -> dict[str, Any]:
    return {
        "redis_configured": _redis_configured,
        "redis_subscriber_connected": _subscriber_connected,
        "redis_subscriber_errors": _subscriber_errors,
        "redis_subscriber_last_error": _subscriber_last_error,
    }


def configure_redis_backends() -> dict[str, Any]:
    global _redis_client, _redis_configured
    settings = get_settings()
    if not settings.redis_url:
        _redis_configured = False
        return {"redis_configured": False, "mode": "in_memory"}

    try:
        import redis  # type: ignore[import-untyped]

        client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=2.0)
        client.ping()
        _redis_client = client
        _redis_configured = True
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
            extra={
                "structured_data": {
                    "environment": settings.environment,
                    "error": type(exc).__name__,
                }
            },
        )
        _redis_client = None
        _redis_configured = False
        return {"redis_configured": False, "mode": "in_memory_fallback"}


async def _run_subscriber_loop(redis_url: str) -> None:
    global _subscriber_connected, _subscriber_errors, _subscriber_last_error
    import redis.asyncio as aioredis  # type: ignore[import-untyped]

    retry_attempt = 0
    while True:
        client = None
        pubsub = None
        try:
            client = aioredis.from_url(redis_url, decode_responses=True, socket_timeout=5.0)
            pubsub = client.pubsub()
            await pubsub.subscribe(WS_PUBSUB_CHANNEL)
            _subscriber_connected = True
            _subscriber_last_error = None
            retry_attempt = 0
            logger.info(
                "Redis Pub/Sub subscriber active",
                extra={"structured_data": {"channel": WS_PUBSUB_CHANNEL, "instance_id": ws_hub.instance_id}},
            )
            while True:
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg and msg.get("type") == "message" and isinstance(msg.get("data"), str):
                    await ws_hub.handle_remote_envelope(msg["data"])
                await asyncio.sleep(0.01)
        except asyncio.CancelledError:
            _subscriber_connected = False
            raise
        except Exception as exc:
            _subscriber_connected = False
            _subscriber_errors += 1
            _subscriber_last_error = f"{type(exc).__name__}: {str(exc)[:180]}"
            retry_attempt += 1
            delay = min(10.0, float(2 ** min(retry_attempt, 3)))
            logger.warning(
                "Redis Pub/Sub subscriber disconnected; resubscribing",
                extra={"structured_data": {"error": type(exc).__name__, "retry_in_s": delay}},
            )
            await asyncio.sleep(delay)
        finally:
            if pubsub is not None:
                try:
                    await pubsub.unsubscribe(WS_PUBSUB_CHANNEL)
                    await pubsub.aclose()
                except Exception:
                    pass
            if client is not None:
                try:
                    await client.aclose()
                except Exception:
                    pass


async def start_redis_subscriber() -> None:
    global _subscriber_task
    settings = get_settings()
    if not _redis_configured or not settings.redis_url:
        return
    if _subscriber_task is not None and not _subscriber_task.done():
        return
    _subscriber_task = asyncio.create_task(_run_subscriber_loop(settings.redis_url))


async def stop_redis_subscriber() -> None:
    global _subscriber_task, _subscriber_connected
    if _subscriber_task is not None:
        _subscriber_task.cancel()
        try:
            await _subscriber_task
        except asyncio.CancelledError:
            pass
        _subscriber_task = None
    _subscriber_connected = False


def close_redis_client() -> None:
    global _redis_client, _redis_configured
    ws_hub.set_publisher(None)
    if _redis_client is not None:
        try:
            _redis_client.close()
        except Exception:
            pass
        _redis_client = None
    _redis_configured = False
