"""Phase 14 reliability & security tests:
- Cross-instance RedisWebSocketTicketStore (issue on A, consume once on B, replay fails)
- Simultaneous SOS burst (zero lost events, measured persistence latency)
- Out-of-order / late partner callback does not downgrade RESPONDER_ACKNOWLEDGED
- AEGIS Command dashboard XSS escaping regression check
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

TEST_DB_PATH = Path("./test_aegis_phase14.db")

from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, get_engine, get_session_factory, reset_engine  # noqa: E402
from app.core.security import compute_hmac_sha256  # noqa: E402
from app.incidents.ws_security import RedisWebSocketTicketStore  # noqa: E402
from app.main import create_app  # noqa: E402
from app.seed import DEMO_PASSWORD, seed_synthetic_data  # noqa: E402


@pytest_asyncio.fixture(scope="function")
async def client_p14():
    os.environ["ENVIRONMENT"] = "test"
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB_PATH.as_posix()}"
    os.environ["LIVE_EMERGENCY_INTEGRATIONS_ENABLED"] = "false"
    os.environ["INDIA_ACTIVATION_ENABLED"] = "false"
    os.environ["AI_FEATURES_ENABLED"] = "false"
    os.environ["SIMULATION_MODE"] = "true"
    os.environ["PARTNER_CALLBACK_SECRET"] = "test-phase14-partner-secret-123456"
    get_settings.cache_clear()
    await reset_engine()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()

    eng = get_engine()
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = get_session_factory(eng)
    async with factory() as s:
        await seed_synthetic_data(s)

    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client

    await reset_engine()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


async def _login(client: AsyncClient, email: str) -> dict:
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()


def test_cross_instance_redis_ws_ticket_consume_once():
    """Instance A issues ticket; Instance B consumes it atomically; replay fails."""
    shared_redis_data: dict[str, str] = {}

    class FakeRedis:
        def set(self, key: str, value: str, ex: int | None = None):
            shared_redis_data[key] = value

        def getdel(self, key: str):
            return shared_redis_data.pop(key, None)

    redis = FakeRedis()
    instance_a = RedisWebSocketTicketStore(redis, ttl_seconds=30)
    instance_b = RedisWebSocketTicketStore(redis, ttl_seconds=30)

    ticket, ttl = instance_a.issue(
        user_id="op-1", tenant_id="tenant-a", role="SAFETY_OPERATOR", session_id="sess-1"
    )
    assert ttl == 30

    consumed = instance_b.consume(ticket)
    assert consumed is not None
    assert consumed.tenant_id == "tenant-a"
    assert consumed.user_id == "op-1"

    # Replay fails on BOTH Instance A and Instance B
    assert instance_a.consume(ticket) is None
    assert instance_b.consume(ticket) is None


@pytest.mark.asyncio
async def test_simultaneous_sos_burst_zero_loss_and_measured_latency(client_p14: AsyncClient):
    alice = await _login(client_p14, "alice.member@synthetic.example.org")
    headers = {"Authorization": f"Bearer {alice['access_token']}"}
    occurred = datetime.now(timezone.utc).isoformat()

    async def send_one(i: int):
        t0 = time.perf_counter()
        r = await client_p14.post(
            "/api/v1/events",
            headers={**headers, "Idempotency-Key": f"burst-{i}"},
            json={"event_type": "SOS_ACTIVATED", "occurred_at": occurred},
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert r.status_code == 202, r.text
        return r.json()["incident_id"], elapsed_ms

    results = await asyncio.gather(*(send_one(i) for i in range(10)))
    incident_ids = {inc_id for inc_id, _ in results}
    latencies = [ms for _, ms in results]
    assert len(incident_ids) == 10, "Zero lost or collided incidents allowed"
    avg_ms = sum(latencies) / len(latencies)
    print(f"MEASURED_SOS_BURST: 10/10 persisted, avg={avg_ms:.1f}ms, max={max(latencies):.1f}ms")


@pytest.mark.asyncio
async def test_out_of_order_callback_does_not_downgrade_human_ack(client_p14: AsyncClient):
    alice = await _login(client_p14, "alice.member@synthetic.example.org")
    op = await _login(client_p14, "sam.operator@synthetic.example.org")

    ev = (
        await client_p14.post(
            "/api/v1/events",
            headers={"Authorization": f"Bearer {alice['access_token']}", "Idempotency-Key": "ooo-1"},
            json={"event_type": "SOS_ACTIVATED", "occurred_at": datetime.now(timezone.utc).isoformat()},
        )
    ).json()
    inc_id = ev["incident_id"]

    # Human operator acknowledges FIRST
    ack = await client_p14.post(
        f"/api/v1/incidents/{inc_id}/acknowledgements?expected_version=1",
        headers={"Authorization": f"Bearer {op['access_token']}"},
    )
    assert ack.status_code == 200
    assert ack.json()["delivery_state"] == "RESPONDER_ACKNOWLEDGED"

    # Late/out-of-order DELIVERY_CONFIRMED callback arrives AFTER human ACK
    body = json.dumps(
        {
            "incident_id": inc_id,
            "tenant_id": alice["user"]["tenant_id"],
            "partner_reference": "late-ref-1",
            "status": "DELIVERY_CONFIRMED",
        }
    ).encode("utf-8")
    ts = str(int(time.time()))
    sig = compute_hmac_sha256(get_settings().partner_callback_secret, f"{ts}.".encode("utf-8") + body)
    cb = await client_p14.post(
        "/api/v1/integrations/partner/callbacks",
        content=body,
        headers={"Content-Type": "application/json", "X-AEGIS-Timestamp": ts, "X-AEGIS-Signature": sig},
    )
    assert cb.status_code == 200
    assert cb.json()["delivery_state"] == "RESPONDER_ACKNOWLEDGED", "Late callback must NOT downgrade human ACK"


def test_command_dashboard_uses_xss_escaping():
    repo_root = Path(__file__).resolve().parents[2]
    html = (repo_root / "apps" / "command-dashboard" / "index.html").read_text(encoding="utf-8")
    assert "function esc(" in html
    assert "${esc(inc.incident_type)}" in html
    assert "${esc(r.detail)}" in html
    assert "${esc(t.reason)}" in html
