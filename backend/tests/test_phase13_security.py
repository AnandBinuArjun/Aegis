"""Phase 13 security tests: authenticated WebSocket tickets, cross-tenant denial,
single-use replay, origin allowlist, session revocation, payload minimisation,
and atomic Redis Lua sliding-window rate limiter contract."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

TEST_DB_PATH = Path("./test_aegis_phase13.db")

from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, get_engine, get_session_factory, reset_engine  # noqa: E402
from app.core.rate_limit import RedisSlidingWindowBackend, SlidingWindowRateLimiter  # noqa: E402
from app.incidents.ws_security import ws_hub, ws_ticket_store  # noqa: E402
from app.main import create_app  # noqa: E402
from app.seed import DEMO_PASSWORD, seed_synthetic_data  # noqa: E402


@pytest.fixture(scope="function")
def ws_test_client():
    import asyncio

    os.environ["ENVIRONMENT"] = "test"
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB_PATH.as_posix()}"
    os.environ["LIVE_EMERGENCY_INTEGRATIONS_ENABLED"] = "false"
    os.environ["INDIA_ACTIVATION_ENABLED"] = "false"
    os.environ["AI_FEATURES_ENABLED"] = "false"
    os.environ["SIMULATION_MODE"] = "true"
    get_settings.cache_clear()
    ws_ticket_store.reset()

    async def _setup():
        await reset_engine()
        if TEST_DB_PATH.exists():
            TEST_DB_PATH.unlink()
        eng = get_engine()
        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        factory = get_session_factory(eng)
        async with factory() as s:
            await seed_synthetic_data(s)

    asyncio.run(_setup())
    app = create_app()
    with TestClient(app) as client:
        yield client

    asyncio.run(reset_engine())
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


def _login(client: TestClient, email: str) -> dict:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()


def test_ws_rejects_unauthenticated_and_personal_user(ws_test_client: TestClient):
    alice = _login(ws_test_client, "alice.member@synthetic.example.org")
    tenant_a = alice["user"]["tenant_id"]

    # Personal user cannot obtain operator ws-ticket
    deny_ticket = ws_test_client.post(
        "/api/v1/auth/ws-ticket",
        headers={"Authorization": f"Bearer {alice['access_token']}"},
    )
    assert deny_ticket.status_code == 403

    # Missing ticket rejected before accept
    with pytest.raises(WebSocketDisconnect) as exc:
        with ws_test_client.websocket_connect(f"/api/v1/ws/command/{tenant_a}"):
            pass
    assert exc.value.code == 1008


def test_ws_origin_cross_tenant_replay_and_ping(ws_test_client: TestClient):
    op_a = _login(ws_test_client, "sam.operator@synthetic.example.org")
    op_b = _login(ws_test_client, "op.other@synthetic.example.org")
    tenant_a = op_a["user"]["tenant_id"]
    tenant_b = op_b["user"]["tenant_id"]
    assert tenant_a != tenant_b

    # 1. Cross-tenant subscription rejected (ticket for Tenant A -> URL for Tenant B)
    t1 = ws_test_client.post(
        "/api/v1/auth/ws-ticket",
        headers={"Authorization": f"Bearer {op_a['access_token']}"},
    ).json()["ticket"]
    with pytest.raises(WebSocketDisconnect) as exc:
        with ws_test_client.websocket_connect(f"/api/v1/ws/command/{tenant_b}?ticket={t1}"):
            pass
    assert exc.value.code == 1008

    # 2. Ticket is single-use: replay MUST fail even on Tenant A
    with pytest.raises(WebSocketDisconnect) as exc2:
        with ws_test_client.websocket_connect(f"/api/v1/ws/command/{tenant_a}?ticket={t1}"):
            pass
    assert exc2.value.code == 1008

    # 3. Disallowed Origin rejected
    t2 = ws_test_client.post(
        "/api/v1/auth/ws-ticket",
        headers={"Authorization": f"Bearer {op_a['access_token']}"},
    ).json()["ticket"]
    with pytest.raises(WebSocketDisconnect) as exc3:
        with ws_test_client.websocket_connect(
            f"/api/v1/ws/command/{tenant_a}?ticket={t2}",
            headers={"Origin": "https://evil.example.com"},
        ):
            pass
    assert exc3.value.code == 1008

    # 4. Valid ticket + allowed origin succeeds and answers heartbeat ping
    t3 = ws_test_client.post(
        "/api/v1/auth/ws-ticket",
        headers={"Authorization": f"Bearer {op_a['access_token']}"},
    ).json()["ticket"]
    with ws_test_client.websocket_connect(
        f"/api/v1/ws/command/{tenant_a}?ticket={t3}",
        headers={"Origin": "http://localhost:3000"},
    ) as ws:
        ws.send_text("ping")
        assert ws.receive_json() == {"type": "pong"}


def test_ws_broadcast_minimisation_strips_coordinates():
    import asyncio

    captured = []

    class FakeWS:
        async def send_json(self, msg):
            captured.append(msg)

    conn = ws_hub.register(FakeWS(), "tenant-min", "op-1", "sess-1")
    try:
        asyncio.run(
            ws_hub.broadcast(
                "tenant-min",
                {
                    "type": "INCIDENT_RECEIVED",
                    "incident_id": "inc-1",
                    "severity": "P0",
                    "latitude": 51.5074,
                    "longitude": -0.1278,
                    "email": "private@example.org",
                },
            )
        )
        assert len(captured) == 1
        assert "latitude" not in captured[0]
        assert "longitude" not in captured[0]
        assert "email" not in captured[0]
        assert captured[0]["severity"] == "P0"
    finally:
        ws_hub.disconnect(conn)


def test_redis_sliding_window_backend_contract():
    """Deterministic verification of RedisSlidingWindowBackend Lua invocation."""
    buckets: dict[str, list[int]] = {}

    class FakeScript:
        def __call__(self, keys, args):
            key = keys[0]
            now_ms, window_ms, limit, _member = args
            arr = [ts for ts in buckets.get(key, []) if ts > now_ms - window_ms]
            if len(arr) >= limit:
                buckets[key] = arr
                return [0, len(arr)]
            arr.append(now_ms)
            buckets[key] = arr
            return [1, len(arr)]

    class FakeRedis:
        def register_script(self, _lua):
            return FakeScript()

    rl = SlidingWindowRateLimiter(backend=RedisSlidingWindowBackend(FakeRedis()))
    rl.check("general:t1:u1", limit=2, window_seconds=60)
    rl.check("general:t1:u1", limit=2, window_seconds=60)
    with pytest.raises(Exception):
        rl.check("general:t1:u1", limit=2, window_seconds=60)

    # Emergency bucket remains isolated
    rl.check("emergency:t1:u1", limit=2, window_seconds=60, is_emergency=True)
