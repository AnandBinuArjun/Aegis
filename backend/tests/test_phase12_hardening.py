"""Phase 12 hardening tests: delivery receipts, multi-worker outbox leases,
DLQ requeue, fail-closed production secrets, rate-limit outage fallback, audit concurrency."""

from __future__ import annotations

import asyncio
import base64
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

TEST_DB_PATH = Path("./test_aegis_phase12.db")
TEST_EV_DIR = Path("./test_evidence_store_p12")

from app.audit import record_audit_atomic  # noqa: E402
from app.core.config import Settings, get_settings  # noqa: E402
from app.core.database import (  # noqa: E402
    Base,
    get_engine,
    get_session_factory,
    reset_engine,
    set_tenant_context,
)
from app.core.rate_limit import SlidingWindowRateLimiter  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import OutboxEvent  # noqa: E402
from app.seed import DEMO_PASSWORD, seed_synthetic_data  # noqa: E402
from workers.outbox_worker import claim_pending_outbox_events, process_pending_outbox  # noqa: E402


@pytest_asyncio.fixture(scope="function")
async def env_p12():
    os.environ["ENVIRONMENT"] = "test"
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB_PATH.as_posix()}"
    os.environ["EVIDENCE_LOCAL_DIR"] = str(TEST_EV_DIR)
    os.environ["LIVE_EMERGENCY_INTEGRATIONS_ENABLED"] = "false"
    os.environ["INDIA_ACTIVATION_ENABLED"] = "false"
    os.environ["AI_FEATURES_ENABLED"] = "false"
    os.environ["SIMULATION_MODE"] = "true"
    get_settings.cache_clear()
    await reset_engine()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = get_session_factory(engine)
    async with factory() as session:
        await seed_synthetic_data(session)

    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, factory

    await reset_engine()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


async def _login(client: AsyncClient, email: str) -> dict:
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()


def _hdr(token: str, **extra) -> dict:
    return {"Authorization": f"Bearer {token}", **extra}


@pytest.mark.asyncio
async def test_p0_delivery_receipts_and_stuck_reconciliation(env_p12):
    client, factory = env_p12
    alice = await _login(client, "alice.member@synthetic.example.org")
    op = await _login(client, "sam.operator@synthetic.example.org")

    ev = (
        await client.post(
            "/api/v1/events",
            headers=_hdr(alice["access_token"], **{"Idempotency-Key": "p12-sos-1"}),
            json={"event_type": "SOS_ACTIVATED", "occurred_at": datetime.now(timezone.utc).isoformat()},
        )
    ).json()
    inc_id = ev["incident_id"]
    assert ev["delivery_state"] == "EVENT_PERSISTED"

    # Worker moves incident to TRANSPORT_ACCEPTED (NEVER RESPONDER_ACKNOWLEDGED!)
    async with factory() as s:
        res = await process_pending_outbox(s, worker_id="worker-a")
        assert res["processed"] == 1

    det = (await client.get(f"/api/v1/incidents/{inc_id}", headers=_hdr(op["access_token"]))).json()
    assert det["delivery_state"] == "TRANSPORT_ACCEPTED"
    stages = [r["stage"] for r in det["delivery_receipts"]]
    assert "EVENT_PERSISTED" in stages
    assert "EVENT_QUEUED" in stages
    assert "DISPATCH_ATTEMPTED" in stages
    assert "TRANSPORT_ACCEPTED" in stages
    assert "RESPONDER_ACKNOWLEDGED" not in stages

    # Reconciliation flags unacknowledged P0 in intermediate delivery state
    stuck = (
        await client.post(
            "/api/v1/system/reconcile-stuck?stale_after_seconds=0",
            headers=_hdr(op["access_token"]),
        )
    ).json()
    assert stuck["stuck_count"] >= 1
    assert any(i["incident_id"] == inc_id for i in stuck["items"])

    # Human ack adds RESPONDER_ACKNOWLEDGED receipt
    ack = await client.post(
        f"/api/v1/incidents/{inc_id}/acknowledgements?expected_version={det['version']}",
        headers=_hdr(op["access_token"]),
    )
    assert ack.status_code == 200
    assert ack.json()["delivery_state"] == "RESPONDER_ACKNOWLEDGED"


@pytest.mark.asyncio
async def test_p2_outbox_concurrent_claim_lease_recovery_and_dlq_requeue(env_p12):
    client, factory = env_p12
    alice = await _login(client, "alice.member@synthetic.example.org")
    op = await _login(client, "sam.operator@synthetic.example.org")

    await client.post(
        "/api/v1/events",
        headers=_hdr(alice["access_token"], **{"Idempotency-Key": "p12-outbox-claim"}),
        json={"event_type": "SOS_ACTIVATED", "occurred_at": datetime.now(timezone.utc).isoformat()},
    )

    # Worker 1 claims event; Worker 2 MUST get 0 rows (no duplicate claiming)
    async with factory() as s1, factory() as s2:
        c1 = await claim_pending_outbox_events(s1, worker_id="w1", lease_seconds=60)
        c2 = await claim_pending_outbox_events(s2, worker_id="w2", lease_seconds=60)
        assert len(c1) == 1
        assert len(c2) == 0
        outbox_id = c1[0].id

    # Simulate crashed worker by expiring lease in DB -> Worker 3 recovers & claims
    async with factory() as s:
        row = (await s.execute(select(OutboxEvent).where(OutboxEvent.id == outbox_id))).scalar_one()
        row.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        await s.commit()

    async with factory() as s3:
        recovered = await claim_pending_outbox_events(s3, worker_id="w3", lease_seconds=60)
        assert len(recovered) == 1
        assert recovered[0].lease_owner == "w3"

    # Simulate DEAD_LETTER and administrative requeue
    async with factory() as s:
        row = (await s.execute(select(OutboxEvent).where(OutboxEvent.id == outbox_id))).scalar_one()
        row.status = "DEAD_LETTER"
        await s.commit()

    req = await client.post(
        f"/api/v1/system/outbox/{outbox_id}/requeue",
        headers=_hdr(op["access_token"]),
    )
    assert req.status_code == 200
    assert req.json()["status"] == "PENDING"


def test_p4_production_secret_guards_fail_closed():
    valid_key_b64 = base64.b64encode(b"k" * 32).decode("ascii")

    # Missing secrets fail closed in production
    with pytest.raises(ValueError, match="SECRET GUARD"):
        Settings(environment="production")

    # Reused signing/encryption secrets rejected (key separation)
    dup = "a" * 40
    with pytest.raises(ValueError, match="distinct"):
        Settings(
            environment="production",
            jwt_secret_key=dup,
            evidence_master_key_b64=valid_key_b64,
            webhook_signing_secret=dup,
            partner_callback_secret="c" * 40,
        )

    # AUTO_CREATE_SCHEMA rejected in production
    with pytest.raises(ValueError, match="SCHEMA GUARD"):
        Settings(
            environment="production",
            jwt_secret_key="j" * 40,
            evidence_master_key_b64=valid_key_b64,
            webhook_signing_secret="w" * 40,
            partner_callback_secret="p" * 40,
            auto_create_schema=True,
        )


def test_p5_rate_limiter_emergency_survives_backend_outage():
    class FailingBackend:
        def hit(self, key: str, limit: int, window_seconds: int):
            raise ConnectionError("Redis unreachable")

    rl = SlidingWindowRateLimiter(backend=FailingBackend())
    rl.check("emergency:t1:u1", limit=5, window_seconds=60, is_emergency=True)
    assert rl.telemetry_backend_errors == 1


@pytest.mark.asyncio
async def test_p6_concurrent_audit_chain_has_no_forks(env_p12):
    client, factory = env_p12
    auditor = await _login(client, "auditor@synthetic.example.org")
    tenant_id = auditor["user"]["tenant_id"]

    async def append_one(i: int):
        await record_audit_atomic(
            factory,
            tenant_id=tenant_id,
            actor_id=f"worker-{i}",
            actor_role="SYSTEM",
            action="CONCURRENT_TEST",
            resource_type="TEST",
            resource_id=f"r-{i}",
        )

    await asyncio.gather(*(append_one(i) for i in range(10)))

    chain = await client.get("/api/v1/audit/verify-chain", headers=_hdr(auditor["access_token"]))
    assert chain.status_code == 200
    assert chain.json()["verified"] is True
    assert chain.json()["entries_checked"] >= 10


@pytest.mark.asyncio
async def test_p1_set_tenant_context_rejects_empty(env_p12):
    _, factory = env_p12
    async with factory() as s:
        with pytest.raises(ValueError, match="non-empty"):
            await set_tenant_context(s, "")
